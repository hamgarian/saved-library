"""Optional batch GPU analyzer pipeline on Modal (open-weights Whisper + Qwen3-Omni + VLM).

Configure via environment variables before running:
  MODAL_APP_NAME        Modal app name (default: saved-library-analyzer)
  MODAL_HF_CACHE_VOLUME Hugging Face weights volume (default: saved-library-hf-cache)
  MODAL_MEDIA_VOLUME    Uploaded media volume (default: saved-library-media)
  MODAL_GPUS            Max concurrent GPU containers per stage (default: 1)

Run:
  MODAL_PROFILE=<your-profile> python -m modal run src/saved_library/modal_qwen.py --store --model Qwen/Qwen3.8-27B
"""
import json, os, re, time

import modal

APP_NAME = os.environ.get("MODAL_APP_NAME", "saved-library-analyzer")
HF_VOLUME = os.environ.get("MODAL_HF_CACHE_VOLUME", "saved-library-hf-cache")
MEDIA_VOLUME = os.environ.get("MODAL_MEDIA_VOLUME", "saved-library-media")

app = modal.App(APP_NAME)
MODEL = os.environ.get("MODAL_OMNI_MODEL", "Qwen/Qwen3-Omni-30B-A3B-Instruct")
cache = modal.Volume.from_name(HF_VOLUME, create_if_missing=True)
media = modal.Volume.from_name(MEDIA_VOLUME, create_if_missing=True)
GPUS = max(1, int(os.environ.get("MODAL_GPUS", "1")))


def media_bytes(x):
    """Pilot jobs carry raw bytes; batch jobs carry the filename on the Modal media volume."""
    return open("/media/" + x, "rb").read() if isinstance(x, str) else x
# vLLM's own image provides nvcc for runtime kernel compilation.
image = (modal.Image.from_registry("vllm/vllm-openai:v0.33.0").entrypoint([])
         .run_commands("ln -sf $(which python3) /usr/local/bin/python")
         .apt_install("ffmpeg").pip_install("qwen-omni-utils==0.0.9", "audioread")
         .env({"HF_HOME": "/cache"}))


@app.function(image=image, volumes={"/cache": cache}, timeout=3600, cpu=4)
def download(model=MODEL):
    # weights (~65 GB) download on a cheap CPU container once, not on GPU time
    from huggingface_hub import snapshot_download
    snapshot_download(model)
    cache.commit()


def wav16k(path):
    """Mono 16 kHz float audio of a video, or None for a clip without an audio stream."""
    import subprocess, soundfile
    wav = path + ".wav"
    if subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", wav]).returncode:
        return None
    a = soundfile.read(wav, dtype="float32")[0]
    return a if len(a) else None


# Qwen summarised speech ("a man speaks") even when handed the transcript (pilot 2), so speech now comes from Whisper
# with timestamps and is placed into the beats in code (polish), not left to Qwen.
# Accept multiple GPU types to avoid long single-type queue waits.
@app.function(image=image, gpu=["L4", "A10G", "L40S"], volumes={"/cache": cache, "/media": media}, timeout=3600,
              max_containers=GPUS)
def transcribe(items):
    """items: [(code, mp4 bytes or volume file name)] -> {code: [[start_s, end_s, text], ...]}"""
    import torch
    from transformers import pipeline
    asr = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3-turbo", dtype=torch.float16, device="cuda:0")
    out = {}
    for code, data in items:
        path = "/tmp/%s.mp4" % code
        with open(path, "wb") as f:
            f.write(media_bytes(data))
        a = wav16k(path)
        if a is None:
            out[code] = []
            continue
        r = asr({"raw": a, "sampling_rate": 16000}, return_timestamps=True, chunk_length_s=30, batch_size=8)
        dur = len(a) / 16000
        out[code] = [[c["timestamp"][0] or 0.0, c["timestamp"][1] or dur, c["text"].strip()]
                     for c in r.get("chunks") or [] if c["text"].strip()]
    return out


# every string has a length cap: in round 9 two replies looped inside one field until the token limit
_s = {"type": "string", "maxLength": 700}
_tag = {"type": "object", "properties": {"tag": {"type": "string", "maxLength": 60}, "confidence": {"enum": ["high", "medium", "low"]},
                                         "basis": {"enum": ["seen", "heard", "read", "inferred"]}},
        "required": ["tag", "confidence", "basis"], "additionalProperties": False}
# caps near Gemini's own range: with the house vocabulary Qwen padded to 53 tags a post against Gemini's 31 (round 4)
# (round 9 tried looser caps: Qwen filled every type to the cap, up to 70 tags a post, with no gain in recall)
TAG_CAPS = {"subject": 18, "technique": 8, "tool": 10, "format": 4, "editing": 5, "audio": 5, "tone": 4, "intent": 4, "meta": 4}
TAG_MIN = {"subject": {"minItems": 8}}  # pilot 2 gave a 94 s guide 6 subject tags against Gemini's 15
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["timeline", "point", "summary", "steps", "insights", "tools", "tags"],
          # point and summary before steps: the Instruct model left a route guide's steps empty when it wrote them first (round 1)
          "properties": {
              "timeline": {"type": "array", "maxItems": 40, "items": {
                  "type": "object", "additionalProperties": False, "required": ["t", "visual", "audio", "text", "edit"],
                  "properties": {k: _s for k in ("t", "visual", "audio", "text", "edit")}}},
              "point": _s, "summary": _s,
              "steps": {"type": "array", "maxItems": 30, "items": _s},
              "insights": {"type": "array", "maxItems": 12, "items": {
                  "type": "object", "additionalProperties": False, "required": ["claim", "basis"],
                  "properties": {"claim": _s, "basis": {"enum": ["shown", "said", "implied"]}}}},
              "tools": {"type": "array", "maxItems": 20, "items": _s},
              "tags": {"type": "object", "additionalProperties": False, "required": list(TAG_CAPS),
                       "properties": {t: dict({"type": "array", "maxItems": n, "items": _tag}, **TAG_MIN.get(t, {}))
                                      for t, n in TAG_CAPS.items()}}}}

# "kind" first: asked inside a long rule, the model turned a drum cover's cuts into 17 steps (round 11); a category
# is an easier call, and code empties steps for the kinds with nothing to follow
NO_STEPS_KINDS = {"showcase_or_performance", "skit_or_joke"}
STEPS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["kind", "steps", "insights"],
                "properties": {"kind": {"enum": ["tutorial_or_guide", "explainer", "showcase_or_performance", "skit_or_joke", "other"]},
                               "steps": SCHEMA["properties"]["steps"], "insights": SCHEMA["properties"]["insights"]}}
STEPS_SYSTEM = (
    "You turn notes on a saved Instagram video into the reusable parts of an archive entry. Reply with JSON only: "
    '{"kind": "...", "steps": ["..."], "insights": [{"claim": "...", "basis": "shown | said | implied"}]}. '
    "kind: tutorial_or_guide (teaches how to do or make something, or gives directions), explainer (explains how "
    "something works or a trend, may include a method), showcase_or_performance (shows off work, a skill, music, "
    "art or a product without teaching it), skit_or_joke (comedy, memes, relatable humour), other. "
    # round 10's stricter wording dropped steps that were only explained in speech; round 7's let narration through
    "Steps rule: if the post shows or describes a procedure, method, route, recipe, workflow, list of tools or "
    "tips, or how something was made, including when it is only explained in speech, 'steps' lists every step in "
    "order as an instruction a viewer could follow, concretely, with the exact values, names, settings, hotkeys and "
    "tools from the notes and transcript. Expand terse on-screen steps with the details shown and said around them. "
    "Use [] only when there is nothing a viewer could follow: skits, jokes, music performances, vibes, art "
    "showcases. Narrating what the person in the video does (plays drums, raises arms) is not a step. "
    "Insights rule: at least one for any post that informs or argues; [] only for pure entertainment. "
    "Write in English; keep quoted speech and on-screen text in their original language. Use only what the notes say.")


HEAR_PROMPT = (
    "Listen to this audio track from an Instagram video and describe it for an archive, one line per change: "
    "[m:ss-m:ss] then the music (genre, mood, tempo, instruments; vocals with language and gender; lyrics you can "
    "clearly hear, quoted), sound effects and ambient sound, and who is speaking in which language (no transcript "
    "needed). Name a song or artist only if you are sure. End with a line 'Overall:' giving genre and mood, or "
    "'Overall: no music' when there is none. Plain text, no preamble.")


def schema_for(beats):
    """SCHEMA with a floor and a ceiling on timeline entries, from the video's length. Without a floor Qwen wrote 6
    beats where Gemini wrote 10 (round 4); with only a floor an 82 s video ran to the 40-entry cap (round 6).
    Gemini averages one entry per 3-4.5 s, as the prompt's 5 s rule asks."""
    lo, hi = beats
    s = json.loads(json.dumps(SCHEMA))
    s["properties"]["timeline"]["minItems"], s["properties"]["timeline"]["maxItems"] = lo, hi
    return s


def beat_range(duration):
    d = duration or 0
    lo = max(1, min(round(d / 4.5), 40))
    return lo, max(lo + 1, min(round(d / 2.5) + 2, 45))


# Guardrails against vague speech summaries, room objects tagged as tools, and schema loops.
# used the banned format tags and gave a meme contradictory meta tags.
QWEN_RULES = (
    "\n\nRules for this archive. "
    "(1) Speech: every 'audio' field quotes the spoken words verbatim, in the original language, at the time they are "
    "said. When a reference transcript is given, take the wording from it. Never write only 'a man speaks'. "
    "(2) Music: name a song and artist only when you are sure; otherwise describe genre, mood and vocals. "
    "(3) tool tags are software, apps, products, brands, games, named people or equipment that matter to the post. "
    "Never furniture or background objects (wall, floor, ceiling, door, curtain, window); visible objects that matter "
    "go in subject. "
    "(4) Never use the tags short_form_video, vertical_video, reel, cut or scene_change. "
    "(5) meta tags must agree with each other and with the post: has_tutorial_steps only when steps is not empty; "
    "never low_information together with depth_walkthrough or depth_spark; ad only for paid promotion; repost only "
    "when the video shows it is reposted. "
    "(6) Each tag once. End a type's list when nothing more truly applies.")


# max_containers=GPUS: a few GPUs at once, never a burst (bursts got the Vertex trial restricted)
@app.cls(image=image, gpu="H100", volumes={"/cache": cache, "/media": media}, timeout=3600, max_containers=GPUS,
         scaledown_window=60)
class Omni:
    model_name: str = modal.parameter(default=MODEL)

    @modal.enter()
    def load(self):
        # a start-up crash must not raise: Modal would restart the GPU container in a loop while the input waits
        self.broken = None
        self.thinking = "Thinking" in self.model_name
        self.omni = "Omni" in self.model_name
        try:
            import qwen_omni_utils  # noqa: F401  fail here, before the model load, if a media dependency is missing
            from transformers import Qwen3OmniMoeProcessor
            from vllm import LLM
            if not self.omni:
                # vision-language model (Qwen3.8-27B): no audio; vLLM reads the video file itself through its chat API.
                # A 163 s reel decodes to 900 MB of raw frames, over vLLM's 716 MB default per request.
                os.environ["VLLM_MAX_MEDIA_REQUEST_DECODE_BYTES"] = str(3 * 1024 ** 3)
                self.llm = LLM(model=self.model_name, gpu_memory_utilization=0.88, max_model_len=65536, max_num_seqs=8,
                               limit_mm_per_prompt={"video": 1, "image": 1}, allowed_local_media_path="/tmp",
                               mm_processor_kwargs={"fps": 2.0}, seed=1234)
                return
            # Thinking model: the reasoning parser holds the JSON schema back until the model has finished thinking
            # 0.88, not 0.92: the video encoder ran out of memory with 20 posts queued at 2 fps (round 7); at 0.85 the
            # KV cache could not hold even one 65k request. Long videos get fewer frames instead (job["fps"]).
            self.llm = LLM(model=self.model_name, gpu_memory_utilization=0.88, max_model_len=40960, max_num_seqs=8,
                           limit_mm_per_prompt={"video": 1, "audio": 1, "image": 1}, seed=1234,
                           **({"reasoning_parser": "qwen3"} if self.thinking else {}))
            self.proc = Qwen3OmniMoeProcessor.from_pretrained(self.model_name)
        except Exception as e:
            import traceback
            self.broken = traceback.format_exc()[-1500:]

    @modal.method()
    def hear(self, items):
        """Audio only, on the Omni model: timestamped description of music and sounds, for a model that cannot hear.
        items: [(code, mp4 bytes)] -> {code: text}. Qwen3.8-27B wrote 'audio not available' on every music post."""
        if self.broken:
            raise RuntimeError("model failed to load:\n" + self.broken)
        from vllm import SamplingParams
        prompts, codes = [], []
        for code, data in items:
            path = "/tmp/%s.mp4" % code
            with open(path, "wb") as f:
                f.write(media_bytes(data))
            a = wav16k(path)
            if a is None:
                continue
            msgs = [{"role": "user", "content": [{"type": "audio", "audio": path + ".wav"}, {"type": "text", "text": HEAR_PROMPT}]}]
            prompts.append({"prompt": self.proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False),
                            "multi_modal_data": {"audio": [a]}})
            codes.append(code)
        outs = self.llm.generate(prompts, SamplingParams(temperature=0.3, top_p=0.95, max_tokens=1500)) if prompts else []
        return {c: o.outputs[0].text.strip() for c, o in zip(codes, outs)}

    @modal.method()
    def watch(self, jobs):
        """jobs: [{code, ext, data, system, text}] -> [{code, text, n_in, n_out}] in the same order."""
        if self.broken:
            raise RuntimeError("model failed to load:\n" + self.broken)
        from qwen_omni_utils import process_mm_info
        from vllm import SamplingParams
        prompts = []
        for j in jobs:
            path = "/tmp/%s.%s" % (j["code"], j["ext"])
            with open(path, "wb") as f:
                f.write(media_bytes(j["data"]))
            if not self.omni:
                kind = "video_url" if j["ext"] == "mp4" else "image_url"
                prompts.append([{"role": "system", "content": j["system"]},
                                {"role": "user", "content": [{"type": kind, kind: {"url": "file://" + path}},
                                                             {"type": "text", "text": j["text"]}]}])
                continue
            # 2 frames a second at about 640x360: at 1 fps Qwen merged cuts (8.2 beats against Gemini's 10, pilot 2)
            media = ({"type": "video", "video": path, "fps": j.get("fps", 2.0), "max_pixels": 640 * 360} if j["ext"] == "mp4"
                     else {"type": "image", "image": path})
            msgs = [{"role": "system", "content": [{"type": "text", "text": j["system"]}]},
                    {"role": "user", "content": [media, {"type": "text", "text": j["text"]}]}]
            # qwen-omni-utils 0.0.9 hands librosa 1.0 an audioread object it rejects: cut the track with ffmpeg instead
            audio = wav16k(path) if j["ext"] == "mp4" else None
            with_audio = audio is not None
            _, images, videos = process_mm_info(msgs, use_audio_in_video=False)
            mm = {k: v for k, v in (("audio", [audio] if with_audio else None), ("image", images), ("video", videos)) if v}
            prompts.append({"prompt": self.proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False),
                            "multi_modal_data": mm, "mm_processor_kwargs": {"use_audio_in_video": with_audio}})
        from vllm.sampling_params import StructuredOutputsParams
        # schema caps every list so replies cannot loop on tags until max_tokens
        # temperature 0.3, not 0.6: at 0.6 the same video gave 21 beats one run and 40 the next (rounds 5 and 6)
        sps = [SamplingParams(temperature=0.3, top_p=0.95, top_k=20, repetition_penalty=1.03,
                              # a 163 s video needed 45 beats and ran out at a flat 8000 (round 7)
                              # floor 8000: 6 of 1,062 replies (an image among them) were cut off mid-JSON at 4000+ (full run)
                              max_tokens=20000 if self.thinking else min(16000, max(8000, 4000 + 50 * int(j.get("duration") or 0))),
                              structured_outputs=StructuredOutputsParams(json=schema_for(j.get("beats", (1, 40)))))
               for j in jobs]
        gen = self.llm.generate if self.omni else (
            lambda convs, sp: self.llm.chat(convs, sp, chat_template_kwargs={"enable_thinking": False}))
        outs = gen(prompts, sps)
        texts = [o.outputs[0].text.split("</think>")[-1] for o in outs]  # the reasoning comes back in the text too
        # Pass 2, text only: steps and insights from Qwen's own timeline. In one pass a route guide got 7 steps in
        # round 4 and 0 in round 5 with the same prompt: after 30 timeline entries it skipped them at random.
        second, idx = [], []
        for i, t in enumerate(texts):
            try:
                d = json.loads(t)
            except ValueError:
                continue
            notes = "\n".join("[%s] %s | said: %s | on screen: %s" % (b.get("t"), b.get("visual"), b.get("audio"), b.get("text"))
                              for b in d.get("timeline") or [])
            msgs = [{"role": "system", "content": [{"type": "text", "text": STEPS_SYSTEM}]},
                    {"role": "user", "content": [{"type": "text", "text": "Post summary: %s\nPoint: %s\n\nTimeline:\n%s%s"
                                                  % (d.get("summary"), d.get("point"), notes,
                                                     "\n\nFull speech transcript:\n" + jobs[i]["speech"] if jobs[i].get("speech") else "")}]}]
            second.append({"prompt": self.proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)}
                          if self.omni else msgs)
            idx.append(i)
        steps = {}
        if second:
            sp2 = SamplingParams(temperature=0.3, max_tokens=4000, structured_outputs=StructuredOutputsParams(json=STEPS_SCHEMA))
            for i, o in zip(idx, gen(second, sp2)):
                steps[i] = o.outputs[0].text.split("</think>")[-1]
        return [{"code": j["code"], "text": texts[i], "steps_text": steps.get(i), "n_in": len(o.prompt_token_ids),
                 "n_out": len(o.outputs[0].token_ids)} for i, (j, o) in enumerate(zip(jobs, outs))]


BANNED = {"short_form_video", "vertical_video", "reel", "cut", "scene_change", "instagram_reel"}
META_KEEP = {"ai_generated", "has_subtitles"}  # the only meta tags Qwen judges; the rest it copied from the prompt


def mmss(x):
    return "%d:%02d" % (int(x) // 60, int(x) % 60)


def secs(s):
    p = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    return sum(v * 60 ** i for i, v in enumerate(reversed(p))) if p else None


def span(t):
    parts = re.split(r"\s*[-–—]\s*", t or "", maxsplit=1)
    a, b = secs(parts[0]), (secs(parts[1]) if len(parts) > 1 else None)
    return None if a is None else (a, b if b is not None else a)


def polish(j, segs):
    """Code-side fixes Qwen will not make itself: Whisper speech into the beats, banned tags out, meta recomputed."""
    tl = j.get("timeline") or []
    spans = [span(b.get("t")) for b in tl]
    if segs and tl and any(spans):
        said = [[] for _ in tl]
        for s, e, text in segs:
            mid = (s + e) / 2
            i = min(range(len(tl)), key=lambda k: 1e9 if not spans[k] else
                    (0 if spans[k][0] <= mid <= spans[k][1] + 0.99 else min(abs(spans[k][0] - mid), abs(spans[k][1] - mid))))
            said[i].append(text)
        for b, ss in zip(tl, said):
            q = " ".join(ss)
            have = set(re.findall(r"\w+", (b.get("audio") or "").lower()))
            qw = re.findall(r"\w+", q.lower())
            if qw and sum(w in have for w in qw) / len(qw) < 0.6:  # Qwen did not already quote it
                b["audio"] = 'Speech: "%s"' % q + ("; " + b["audio"] if b.get("audio") else "")
    tg = j.get("tags") or {}
    for t, v in tg.items():
        tg[t] = [x for x in v if (x.get("tag") if isinstance(x, dict) else x) not in BANNED]
    meta = [x for x in tg.get("meta") or [] if x.get("tag") in META_KEEP]
    add = (["has_tutorial_steps"] if j.get("steps") else []) + (
        ["depth_walkthrough"] if len(j.get("steps") or []) >= 3 else ["depth_spark"] if j.get("insights") else ["low_information"])
    tg["meta"] = meta + [{"tag": t, "confidence": "high", "basis": "inferred"} for t in add]
    return j


def house_vocab(db, skip=(), per_type=40, min_count=3):
    """The most used tag names per type in the posts already done, so the second half names things like the first.
    skip: post codes to leave out (the pilot posts, so the test does not see its own answers)."""
    freq = {}
    for code, res in db.execute("select p.code, w.result from watch w join posts p on p.pk=w.pk where w.state='done'"):
        if code in skip:
            continue
        for t, v in (json.loads(res).get("tags") or {}).items():
            for x in v if isinstance(v, list) else []:
                name = x.get("tag") if isinstance(x, dict) else x
                if isinstance(name, str):
                    freq.setdefault(t, {}).setdefault(name.lower(), 0)
                    freq[t][name.lower()] += 1
    lines = []
    for t in TAG_CAPS:
        top = [n for n, c in sorted((freq.get(t) or {}).items(), key=lambda kv: -kv[1]) if c >= min_count and n not in BANNED]
        if top:
            lines.append("%s: %s" % (t, ", ".join(top[:per_type])))
    return ("\n\nHouse tag vocabulary: the names this archive already uses most, per type. When one of these fits, use "
            "exactly that name; when none fits, add a new specific tag. Never add a tag only because it is listed.\n"
            + "\n".join(lines))


def count(j):
    tags_ = j.get("tags") or {}
    return {"beats": len(j.get("timeline") or []), "steps": len(j.get("steps") or []),
            "tags": sum(len(v) for v in tags_.values() if isinstance(v, list))}


def finish(q, segs, parse):
    """A watch() reply into an archive entry: pass 2's steps and kind merged in, then the code-side fixes."""
    qj = parse(q["text"])
    if q.get("steps_text"):
        try:
            p2 = json.loads(q["steps_text"])
            qj.update({k: v for k, v in p2.items() if k in ("steps", "insights")})
            if p2.get("kind") in NO_STEPS_KINDS:
                qj["steps"] = []
            qj["_kind"] = p2.get("kind")
        except ValueError:
            pass  # keep pass 1's steps
    return polish(qj, segs)


def chunks(lst, n):
    return [lst[i:i + n] for i in range(0, len(lst), n)]


def cached_stages(stages):
    """Per-post stages (Whisper, listening), all chunks spawned at once so the stages run side by side on Modal,
    each cache saved after every chunk. stages: [(label, cache path, [(code, data)], spawn, chunk size)].
    Spawned, not threaded: with .map called from two threads, Modal's client never started the second stage."""
    got, calls = {}, []
    for label, path, items, spawn, size in stages:
        g = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        need = [it for it in items if it[0] not in g]
        got[label] = (path, g, len(items))
        if need:
            print("%s on %d posts ..." % (label, len(need)), flush=True)
            calls += [(label, spawn(part)) for part in chunks(need, size)]
    for label, fc in calls:
        path, g, total = got[label]
        try:
            g.update(fc.get())
        except Exception as e:  # its posts get no transcript or audio description; a rerun retries them
            print("  %s chunk failed: %s" % (label, str(e)[:200]), flush=True)
            continue
        json.dump(g, open(path, "w", encoding="utf-8"), ensure_ascii=False)
        print("  %s %d/%d" % (label, len(g), total), flush=True)
    return {label: g for label, (_, g, _) in got.items()}


@app.local_entrypoint()
def main(n: int = 10, out: str = "qwen_pilot.json", seed: int = 20261115, model: str = MODEL,
         store: bool = False, chunk: int = 60, limit: int = 0):
    """Pilot (default): re-watch n posts Gemini already did and write both to `out`.
    --store: watch the pending posts (fetched or watch_failed) and save each finished chunk to the DB."""
    import random
    from saved_library import config, lib, tags  # local only: remote container never imports the package
    db = tags.db_connect()
    data_dir = str(config.data_dir())
    os.makedirs(data_dir, exist_ok=True)
    if store:
        rows = db.execute("""select w.pk, w.pass, w.media, p.code, p.user, p.caption, p.duration, p.has_speech
                             from watch w join posts p on p.pk=w.pk
                             where w.state in ('fetched','watch_failed') and w.pass='open' order by p.feed_pos""").fetchall()
        rows = [r for r in rows if r["media"] and os.path.exists(r["media"])][: limit or None]
        have = {e.path.strip("/") for e in media.listdir("/")}
        up = [r for r in rows if os.path.basename(r["media"]) not in have]
        if up:
            print("uploading %d files to volume %s ..." % (len(up), MEDIA_VOLUME), flush=True)
            with media.batch_upload(force=True) as b:
                for r in up:
                    b.put_file(r["media"], "/" + os.path.basename(r["media"]))
        data = {r["code"]: os.path.basename(r["media"]) for r in rows}
    else:
        rows = db.execute("""select w.media, w.result, p.code, p.user, p.caption, p.duration, p.transcript, p.has_speech
                             from watch w join posts p on p.pk=w.pk
                             where w.state='done' and w.media like '%.mp4'""").fetchall()
        rows = [r for r in rows if os.path.exists(r["media"])]
        rows = random.Random(seed).sample(rows, min(n, len(rows)))
        data = {r["code"]: open(r["media"], "rb").read() for r in rows}
    print("posts:", len(rows), flush=True)
    vids = [r for r in rows if r["media"].endswith(".mp4")]
    omni = "Omni" in model
    stages = [("whisper", os.path.join(data_dir, "qwen_asr_cache.json"),
               [(r["code"], data[r["code"]]) for r in vids if r["has_speech"] == 1], transcribe.spawn, 50)]
    if not omni:
        stages.append(("listening", os.path.join(data_dir, "qwen_hear_cache.json"), [(r["code"], data[r["code"]]) for r in vids],
                       Omni(model_name=MODEL).hear.spawn, 100))
    got = cached_stages(stages)
    asr, hears = got["whisper"], got.get("listening", {})
    system = tags.VERTEX_SYSTEM + QWEN_RULES + house_vocab(db, skip=set() if store else {r["code"] for r in rows})
    jobs = []
    for r in rows:
        ext = "mp4" if r["media"].endswith(".mp4") else "jpg"
        length = "Duration: %d seconds\n" % r["duration"] if r["duration"] else ""
        segs = asr.get(r["code"]) or []
        said = ("\nSpeech, transcribed with timestamps (quote it verbatim in the matching timeline entries):\n" +
                "\n".join("[%s-%s] %s" % (mmss(s), mmss(e), t) for s, e, t in segs)) if segs else ""
        if not omni and ext == "mp4":  # a vision-language model gets frames only; the Omni model listened for it
            heard = hears.get(r["code"])
            said += ("\nYou receive the video frames without the audio track. Speech comes from the transcript above "
                     "(none if there is none). " + (
                         "A separate listening model described the audio; use it for music, sounds and the audio tags, "
                         "and put the matching part in each timeline entry's 'audio':\n" + heard if heard else
                         "The audio track is silent or missing; write 'no audio' in 'audio' and do not guess music."))
        elif ext == "jpg":
            said += "\nThis post is a still image (the first one if it was a carousel): there is no audio."
        jobs.append({"code": r["code"], "ext": ext, "data": data[r["code"]], "system": system,
                     "beats": beat_range(r["duration"]),
                     "speech": " ".join(t for _, _, t in segs)[:6000],
                     # about 225 tokens a second at 2 fps: past 100 s, thin the frames so input plus a reply that grows
                     # with length (max_tokens) fits in 40k tokens
                     "fps": min(2.0, max(0.5, 200.0 / (r["duration"] or 1))), "duration": r["duration"],
                     "text": "%s\n\n%sCreator: @%s\nCaption: %s%s" % (tags.OPEN_PROMPT, length, r["user"],
                                                                     (r["caption"] or "")[:800], said)})
    print("weights ...", flush=True)
    download.remote(model)
    t = time.time()
    if store:
        name = "modal/" + model.split("/")[-1].lower() + ("" if omni else "+omni-audio")
        by = {r["code"]: r for r in rows}
        done = failed = bad = 0
        for res in Omni(model_name=model).watch.map(chunks(jobs, chunk), order_outputs=False, return_exceptions=True):
            if isinstance(res, Exception):  # a whole chunk lost (model load, GPU): its posts stay pending for a rerun
                bad += 1
                print("  CHUNK FAILED: %s" % str(res)[:300], flush=True)
                if bad >= 2:
                    print("STOPPED: two chunks failed. Finished posts are saved; rerun to continue.")
                    break
                continue
            for q in res:
                r = by[q["code"]]
                try:
                    qj = finish(q, asr.get(r["code"]) or [], tags.parse_reply)
                    qj["_usage"] = {"in": q["n_in"], "out": q["n_out"]}
                    db.execute("update watch set state='done', result=?, model=?, at=?, error=null where pk=? and pass=?",
                               (json.dumps(qj, ensure_ascii=False), name, lib.now(), r["pk"], r["pass"]))
                    done += 1
                except Exception as e:
                    db.execute("update watch set state='watch_failed', error=? where pk=? and pass=?",
                               (("modal: " + str(e))[:300], r["pk"], r["pass"]))
                    failed += 1
            db.commit()
            print("  saved: %d done, %d failed of %d  (%.0f min)" % (done, failed, len(jobs), (time.time() - t) / 60), flush=True)
        print("FINISHED: %d done, %d failed, %d chunks lost" % (done, failed, bad))
        return
    res = Omni(model_name=model).watch.remote(jobs)
    print("GPU call took %.0f s for %d posts" % (time.time() - t, len(jobs)))
    report = []
    print("%-13s %5s %5s | %-22s | %-22s" % ("post", "secs", "out", "gemini beats/steps/tags", "qwen beats/steps/tags"))
    for r, q in zip(rows, res):
        g = json.loads(r["result"])
        try:
            qj, err = finish(q, asr.get(r["code"]) or [], tags.parse_reply), None
        except Exception as e:  # keep the raw text so a bad reply can be inspected
            qj, err = {}, str(e)[:200]
        gc, qc = count(g), count(qj)
        print("%-13s %5s %5d | %-22s | %-22s %s" % (r["code"], r["duration"], q["n_out"],
              "%d/%d/%d" % (gc["beats"], gc["steps"], gc["tags"]),
              "%d/%d/%d" % (qc["beats"], qc["steps"], qc["tags"]), err or ""))
        report.append({"code": r["code"], "gemini": g, "qwen": qj, "qwen_raw": q["text"], "asr": asr.get(r["code"]),
                       "qwen_error": err, "qwen_tokens": {"in": q["n_in"], "out": q["n_out"]}})
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("wrote", out)

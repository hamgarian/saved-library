"""Blind judge packs (spec section 6): the attempt and the references under random letters, with frame sheets,
transition filmstrips and measured numbers, and a prompt for a fresh subagent. The key stays outside the pack.

py -3.13 -m sense.judge pack PACK_DIR ATTEMPT_SPEC REF_SPEC [REF_SPEC...] [--marker] [--style style.json] [--task TEXT]
py -3.13 -m sense.judge score PACK_DIR VERDICT.json      -> pass or fail, and the fix list in plain terms

A SPEC is CLIP[@START:END[@W:H:X:Y]] (see sense.style). The judge subagent reads only PACK_DIR and writes VERDICT.json.
"""
import argparse, json, os, random, string, subprocess, sys

import numpy as np

from sense import measure, motion, style

DIMENSIONS = ("colour", "typography", "motion", "sound")
# Calibrated on the user's 20 ratings (2026-11-17): the 1-5 match scores failed everything, even one favourite reel
# against another, because good work does not have to look like other good work. What separated the user's good from
# bad was whether the judge could confidently single the clip out: every bad clip was spotted at 0.85 or more.
PASS_SCORE = 4          # dimensions under this are reported as what to fix; they no longer decide the pass
EASY_TELL = 0.6         # the judge picked the attempt with at least this confidence: it does not blend in
# 0.8 passed the redone Persona menu (spotted at 0.7), which the user rejected on 2026-11-18. Over all 21 verdicts
# 0.6-0.7 agree on 17 and pass no bad clip; 0.6 is the strict end, since a pass skips the user's eye.

PROMPT = """You are a strict visual and audio design judge. You did not make any of these clips.

Task the work is for: {task}

In this folder: {labels} are short clips of interface or game-feel work. Exactly one of them is a new attempt; the
others are references the user saved because they like them. You are not told which is which.

Files:
- sheet_<L>.png: six evenly spaced frames of clip L, time printed on each.
- strips_<L>.png: filmstrips of clip L's main transitions at full frame rate (one row per transition).
- motion_<L>.png: where and when clip L moves: a heat map of everything that changed over the clip, over one of
  its frames, and a timeline of how much of the picture is changing. A clip that feels alive keeps moving; a dead
  one is mostly flat. measures.json "motion" has the numbers (moving, alive, peak, sweep, events per second).
- detail_<L>.png: one frame of clip L at full size. Check edges and text here for pixelation, blur and
  jagged or soft shapes; the other images are too small to show them.
- measures.json: per clip, measured numbers: palette (hex, share of screen), transitions (duration ms, peak_at
  0-1 where under 0.4 snaps in then eases out and over 0.6 eases in, overshoot share, stagger ms between elements),
  audio (sounds with brightness Hz, length ms, attack ms; loudness), sound-to-motion sync (lag ms per sound), and
  basic QA problems found by OCR. Text is read by OCR, which misses stylised and tilted lettering.
{style_line}
Ignore cues that are not design: aspect ratio, resolution, video compression, engine overlay buttons (for example
Roblox's round icons in the top-left corner), a small black or white test square in a corner, tutorial captions.
Look at every image, including the detail images, before you answer. Judge against the references, not your own taste:
1. Which clip is the attempt? Give its letter and your confidence 0-1. If it plainly stands out from the
   references, that is a finding, not a failure on your part.
2. Score how well the attempt matches the references, 1 (nothing like them) to 5 (indistinguishable), on:
   colour (palette, saturation, contrast), typography (weight, case, tilt, outline, size, mixing),
   motion (speed, easing, overshoot, stagger, punch), sound (timing to motion, character, mix; 3 if no sound
   in any clip).
3. List concrete problems, worst first. Each must name the element, the property, the attempt's current value and
   the target value from the references, e.g. "button text: tilt 0 deg, refs about -8 deg" or "selection pop:
   900 ms even, refs 200-300 ms snap with overshoot". No vague advice.

Write ONLY this JSON to {verdict_path} (no other files):
{{"attempt_guess": "<letter>", "confidence": 0.0, "scores": {{"colour": 0, "typography": 0, "motion": 0, "sound": 0}},
  "problems": [{{"element": "", "property": "", "current": "", "target": "", "evidence": "<file and time>"}}],
  "notes": "<one or two sentences>"}}
"""


def _tile(path, times, crop, out_png, cols, width=360):
    """Frames at the given times, tiled cols wide, each with its time printed."""
    from PIL import Image, ImageDraw, ImageFont
    frames = []
    for t in times:
        vf = ([("crop=" + crop)] if crop else []) + ["scale=%d:-2" % width]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", path, "-frames:v", "1", "-vf",
                              ",".join(vf), "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
        if raw:
            import io
            frames.append((t, Image.open(io.BytesIO(raw)).convert("RGB")))
    if not frames:
        return False
    w, h = frames[0][1].size
    rows = (len(frames) + cols - 1) // cols
    img = Image.new("RGB", (cols * w, rows * h), (0, 0, 0))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 16)
    except OSError:
        font = ImageFont.load_default()
    for k, (t, im) in enumerate(frames):
        x, y = (k % cols) * w, (k // cols) * h
        img.paste(im.resize((w, h)), (x, y))
        d.rectangle([x, y, x + 76, y + 20], fill=(0, 0, 0))
        d.text((x + 4, y + 2), "%.2fs" % t, fill=(255, 220, 0), font=font)
    img.save(out_png)
    return True


def _strips(path, rep, crop, out_png, n_trans=3, n=8):
    from PIL import Image
    trans = sorted(rep["transitions"], key=lambda t: -t["area"])[:n_trans]
    trans.sort(key=lambda t: t["start_s"])
    fps = rep["fps"]
    rows = []
    for k, t in enumerate(trans):
        times = [t["start_s"] - 1 / fps + i * max(1, int(round(t["frames"] / (n - 2)))) / fps for i in range(n)]
        tmp = out_png + ".%d.png" % k
        if _tile(path, [max(0, x) for x in times], crop, tmp, cols=n, width=200):
            rows.append(tmp)
    if not rows:
        return False
    ims = [Image.open(r) for r in rows]
    img = Image.new("RGB", (max(i.width for i in ims), sum(i.height + 6 for i in ims)), (40, 40, 40))
    y = 0
    for im in ims:
        img.paste(im, (0, y))
        y += im.height + 6
    img.save(out_png)
    for r in rows:
        os.remove(r)
    return True


def pack(pack_dir, attempt, refs, marker=False, style_path=None, task="", seed=None):
    os.makedirs(pack_dir, exist_ok=True)
    specs = [attempt] + list(refs)
    labels = list(string.ascii_uppercase[:len(specs)])
    random.Random(seed).shuffle(labels)
    key = {"attempt": labels[0], "clips": dict(zip(labels, specs))}
    measures = {}
    for lab, spec in sorted(zip(labels, specs)):
        path, span, crop = style._spec(spec)
        if span:
            path = measure.cut(path, *span)
        rep = measure.measure(path, crop, marker=(marker and spec == attempt))
        frames, _ = style.sample_frames(path, None, crop)
        dur = rep["duration_s"]
        _tile(path, list(np.linspace(0.05 * dur, 0.95 * dur, 6)), crop, os.path.join(pack_dir, "sheet_%s.png" % lab), cols=3)
        _strips(path, rep, crop, os.path.join(pack_dir, "strips_%s.png" % lab))
        # one frame at full size: the sheets and strips are downscaled, which hides pixelation and blur
        _tile(path, [0.6 * dur], crop, os.path.join(pack_dir, "detail_%s.png" % lab), cols=1, width=1280)
        maps, mfps, keep, mframes = motion.flows(path, crop)
        motion.picture(maps, mfps, keep, mframes, os.path.join(pack_dir, "motion_%s.png" % lab), "clip " + lab)
        measures[lab] = {"duration_s": dur, "palette": style.palette(frames), "motion": motion.stats(maps, mfps, keep),
                         "transitions": [{k: t[k] for k in ("start_s", "ms", "peak_at", "overshoot", "stagger_ms")}
                                         for t in rep["transitions"]][:30],
                         "audio": {k: rep["audio"].get(k) for k in ("present", "lufs", "true_peak_dbfs", "clipping",
                                                                       "effects_above_bed_db")} |
                                  {"sounds": rep["audio"].get("sounds", [])[:20]},
                         "sound_sync": rep["av_sync"], "qa": rep.get("qa", [])}
    json.dump(measures, open(os.path.join(pack_dir, "measures.json"), "w", encoding="utf-8"), indent=1)
    style_line = ""
    if style_path:
        st = json.load(open(style_path, encoding="utf-8"))
        json.dump({k: st[k] for k in ("palette", "type") if k in st},
                  open(os.path.join(pack_dir, "style.json"), "w", encoding="utf-8"), indent=1)
        style_line = "- style.json: the style sheet drawn from the references (palette, typography).\n"
    verdict = os.path.abspath(os.path.join(pack_dir, "verdict.json"))  # the judge runs from another folder
    open(os.path.join(pack_dir, "prompt.md"), "w", encoding="utf-8").write(PROMPT.format(
        task=task or "match the references", labels=", ".join(sorted(labels)), style_line=style_line,
        verdict_path=verdict))
    json.dump(key, open(pack_dir.rstrip("/\\") + ".key.json", "w", encoding="utf-8"), indent=1)  # outside the pack
    return pack_dir, verdict


def motion_gate(att, refs):
    """Too frantic (decides a fail) or too still (a warning) for this task's references.
    Checked 2026-11-18 on the user's 21 verdicts: "too frantic" (things happen over 3x as often as the busiest
    reference) fired only on clips the user rated bad, so it decides. "Too still" (big moments under half the
    references' smallest) caught the rejected menu redo but also three clips the user liked, calm ones, so it is
    only a warning for the builder and the judge.
    shortcut: a handful of verdicts set these bounds; revisit them with every new verdict."""
    if not refs:
        return None
    fail, warn = [], []
    busiest = max(max(r["events"] for r in refs), 1.0)
    if att["events"] > 3 * busiest:
        fail.append("too frantic: %.1f things happen per second, the busiest reference %.1f" % (att["events"], busiest))
    low = min(r["peak"] for r in refs)
    if att["peak"] < 0.5 * low:
        warn.append("may feel static: its big moments cover %.0f%% of the picture, the references' smallest cover %.0f%%"
                    % (att["peak"] * 100, low * 100))
    return {"fail": bool(fail), "reasons": fail, "warnings": warn}


def score(pack_dir, verdict_path=None):
    key = json.load(open(pack_dir.rstrip("/\\") + ".key.json", encoding="utf-8"))
    v = json.load(open(verdict_path or os.path.join(pack_dir, "verdict.json"), encoding="utf-8"))
    spotted = v.get("attempt_guess") == key["attempt"] and float(v.get("confidence") or 0) >= EASY_TELL
    low = {d: s for d, s in (v.get("scores") or {}).items() if d in DIMENSIONS and (s or 0) < PASS_SCORE}
    gate = None
    mpath = os.path.join(pack_dir, "measures.json")
    if os.path.exists(mpath):
        m = json.load(open(mpath, encoding="utf-8"))
        if "motion" in m.get(key["attempt"], {}):
            gate = motion_gate(m[key["attempt"]]["motion"], [m[L]["motion"] for L in m if L != key["attempt"]])
    ok = not spotted and not (gate and gate["fail"])
    return {"pass": ok, "motion": gate, "attempt": key["attempt"], "judge_guess": v.get("attempt_guess"),
            "confidence": v.get("confidence"), "spotted_easily": spotted, "low_dimensions": low,
            "scores": v.get("scores"), "fix": [
                "%s: %s is %s, target %s" % (p.get("element"), p.get("property"), p.get("current"), p.get("target"))
                for p in v.get("problems", [])]}


def selftest():
    import tempfile
    d = tempfile.mkdtemp()
    a, b = os.path.join(d, "a.mp4"), os.path.join(d, "b.mp4")
    measure._synthetic(a, "linear", 0.6)
    measure._synthetic(b, "back", 0.25)
    p, vpath = pack(os.path.join(d, "pack"), a, [b], seed=1)
    key = json.load(open(p + ".key.json"))
    files = sorted(os.listdir(p))
    assert "prompt.md" in files and "measures.json" in files and not any("key" in f for f in files), files
    assert all(("sheet_%s.png" % L) in files for L in key["clips"]), files
    json.dump({"attempt_guess": key["attempt"], "confidence": 0.9, "scores": {d_: 2 for d_ in DIMENSIONS},
               "problems": [{"element": "box", "property": "duration", "current": "600 ms", "target": "250 ms"}]},
              open(vpath, "w"))
    s = score(p)
    assert not s["pass"] and s["spotted_easily"] and s["fix"] == ["box: duration is 600 ms, target 250 ms"], s
    other = [L for L in key["clips"] if L != key["attempt"]][0]
    json.dump({"attempt_guess": other, "confidence": 0.5, "scores": {d_: 4 for d_ in DIMENSIONS}}, open(vpath, "w"))
    assert score(p)["pass"]
    print("selftest ok")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("pack", "score", "selftest"))
    ap.add_argument("args", nargs="*")
    ap.add_argument("--marker", action="store_true")
    ap.add_argument("--style")
    ap.add_argument("--task", default="")
    a = ap.parse_args()
    if a.cmd == "selftest":
        selftest()
    elif a.cmd == "pack":
        p, v = pack(a.args[0], a.args[1], a.args[2:], a.marker, a.style, a.task)
        print("pack:", p, "\nverdict goes to:", v, "\nkey (do not show the judge):", p.rstrip("/\\") + ".key.json")
    else:
        print(json.dumps(score(a.args[0], a.args[1] if len(a.args) > 1 else None), indent=1, ensure_ascii=False))

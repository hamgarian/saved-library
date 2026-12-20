"""TASTEBOOK: measure reference reels from your library and compare new clips against their editing ranges.

python -m sense.tastebook build            measure showcase reels from the library, write TASTEBOOK.md
python -m sense.tastebook check CLIP.mp4   compare one clip against the learned ranges

Inspired by reference-driven taste profiling: measure reference examples, express typical ranges numerically,
and flag measures outside the range as intentional choices vs accidental faults.
"""
import json, os, subprocess, sys

import numpy as np

from saved_library import config
from saved_library import library_core as core
from sense import measure  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CLIPS = os.path.join(str(config.data_dir()), "rating_set")
BOOK = os.path.join(str(config.data_dir()), "TASTEBOOK.md")
CACHE = os.path.join(HERE, "tastebook_features.json")
REELS = os.path.join(HERE, "tastebook_reels.json")
REEL_DIR = os.path.join(str(config.cache_dir()), "tastebook-reels")

# feature -> (plain name, what a larger value means, unit)
FEATURES = {
    "duration_s": ("length", "longer clip", "s"),
    "motion_mean": ("average motion", "more of the frame changes each step", "% of pixels per step"),
    "still_share": ("stillness", "more of the clip is standing still", "% of time"),
    "transitions_per_s": ("event rate", "more separate bursts of change per second", "per s"),
    "transition_len_s": ("event length", "each burst lasts longer (slow motion or slow easing)", "s"),
    "sharpness": ("sharpness", "crisper edges (low = blurry)", "Laplacian variance"),
    "saturation": ("colour saturation", "more vivid colour", "0-1"),
    "contrast": ("contrast", "wider light-dark spread", "grey std"),
    "hard_cuts_per_s": ("hard cuts", "more instant scene changes per second", "per s"),
}


def features(path):
    import cv2
    g, fps, _ = measure.read(path, width=480)
    raw = measure.change_curve(g)
    trans, _ = measure.transitions(raw, fps)
    dur = len(g) / fps
    rgb, _, _ = measure.read(path, width=240, gray=False)
    pick = rgb[:: max(1, len(rgb) // 12)]
    hsv = np.stack([cv2.cvtColor(f, cv2.COLOR_RGB2HSV) for f in pick])
    lap = np.mean([cv2.Laplacian(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var() for f in pick])
    return {
        "duration_s": float(dur),
        "motion_mean": float(raw.mean() * 100) if len(raw) else 0.0,
        "still_share": float((raw < 0.0005).mean() * 100) if len(raw) else 100.0,
        "transitions_per_s": float(len(trans) / dur) if dur else 0.0,
        "transition_len_s": float(np.mean([(e - s) / fps for s, e in trans])) if trans else 0.0,
        "sharpness": float(lap),
        "saturation": float(hsv[..., 1].mean() / 255),
        "contrast": float(np.mean([cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).std() for f in pick])),
        "hard_cuts_per_s": float((raw > 0.3).sum() / dur) if dur else 0.0,  # over 30% of the frame changing in one step
    }



FORMATS = ("showcase", "montage", "split_screen_breakdown", "kinetic_typography")
EDITING = ("kinetic_typography", "fast_cuts", "hard_cut", "jump_cut", "whip_pan", "speed_ramp", "match_cut")
NOT_THESE = ("meme", "talking_head", "skit", "screen_recording", "image_post")  # content-led, not editing-led


def tagged(db, names):
    return {r[0][5:] for r in db.execute("select distinct item_id from item_tags where tag in (%s)" % ",".join("?" * len(names)), names)}


# Words a breakdown's 'edit' line uses when a shot is a built effect, not a plain cut. Generic words (overlay, graphic,
# slide, text) are left out on purpose: they describe explainer slideshows too.
CRAFT = ("match cut", "whip", "speed ramp", "ramp", "morph", "parallax", "3d camera", "impact frame", "glitch", "rotoscop",
         "stagger", "bounce", "kinetic", "synchron", "on the beat", "beat-synced", "beat sync", "rhythmic", "freeze",
         "slow motion", "slow-motion", "speed up", "time-lapse", "timelapse", "orbit", "crane", "dolly", "punch-in",
         "punch in", "shake", "rapid", "fast cut", "flash", "wipe", "mask", "cutout", "cut-out", "spin", "zoom", "transition")


def edit_score(db, code):
    """(score, beats, kinds) from the timed breakdown: the share of shots whose edit line names a built effect, times the
    square root of how many different effects appear. Read from the breakdown the model wrote, never from the topic."""
    r = db.execute("select w.result, p.duration from watch w join posts p on p.pk=w.pk where p.code=? and w.state='done' "
                   "and w.pass='open'", (code,)).fetchone()
    if not r:
        return None
    ed = [(b.get("edit") or "").lower() for b in (json.loads(r["result"]).get("timeline") or [])]
    if len(ed) < 6 or not (r["duration"] and 8 <= r["duration"] <= 90):
        return None
    kinds = len({k for e in ed for k in CRAFT if k in e})
    return sum(any(k in e for k in CRAFT) for e in ed) / len(ed) * kinds ** 0.5, len(ed), kinds


def pick_reels(n, seed=1):
    """The reels whose own breakdown describes the most built editing, best first. The user's rule: every saved reel
    is good; the choice is by how it is edited (read from the timeline), never by what it is about."""
    db = core.connect()
    db.row_factory = __import__("sqlite3").Row
    scored = []
    for (code,) in db.execute("select code from posts where status='done' and type in ('reel','video')").fetchall():
        sc = edit_score(db, code)
        if sc:
            scored.append((sc[0], code))
    scored.sort(reverse=True)
    codes = [c for _, c in scored]
    return codes, codes[:n]


def build_reels(n, workers=3):
    import concurrent.futures as cf, shutil, time
    all_codes, codes = pick_reels(n)
    done = json.load(open(REELS)) if os.path.exists(REELS) else {}
    todo = [c for c in codes if c not in done]
    os.makedirs(REEL_DIR, exist_ok=True)
    print("%d reels fit the filter; measuring %d (%d already done)" % (len(all_codes), len(codes), len(codes) - len(todo)), flush=True)

    def one(code):
        dst = os.path.join(REEL_DIR, code + ".mp4")
        try:
            p = subprocess.run(["yt-dlp", "--no-warnings", "--no-playlist", "-q", "--socket-timeout", "20", "-f", "b[ext=mp4]/b",
                                "-o", dst, "https://www.instagram.com/reel/%s/" % code], capture_output=True, text=True, timeout=180)
            if not os.path.exists(dst):
                return code, None, (p.stderr or "no file").strip().splitlines()[-1][:100]
            return code, features(dst), None
        except Exception as e:
            return code, None, str(e)[:100]
        finally:
            try:
                os.remove(dst)
            except OSError:
                pass

    t0, fails = time.time(), 0
    with cf.ThreadPoolExecutor(workers) as ex:
        for i, (code, feat, err) in enumerate(ex.map(one, todo), 1):
            if feat:
                done[code] = feat
                json.dump(done, open(REELS, "w"))
            else:
                fails += 1
            if i % 10 == 0:
                print("  %d/%d  measured %d  failed %d  %.0fs" % (i, len(todo), len(done), fails, time.time() - t0), flush=True)
    shutil.rmtree(REEL_DIR, ignore_errors=True)
    print("done: %d reels measured" % len(done))
    write_book(done)


def write_book(reels):
    xs = {f: np.array([r[f] for r in reels.values()]) for f in FEATURES}
    rules = {f: [float(np.percentile(v, 10)), float(np.percentile(v, 50)), float(np.percentile(v, 90))] for f, v in xs.items()}
    json.dump(rules, open(os.path.join(HERE, "tastebook_rules.json"), "w"))
    out = ["# TASTEBOOK", "",
           "What the user's saved reels look like, measured. Reference set: %d reels from their library that have a "
           "showcase-type format and a clear editing style (hard cuts, fast cuts, kinetic type, jump cuts, whip pans, "
           "speed ramps, match cuts), memes, talking heads, skits and screen recordings left out. The user's rule: every "
           "video in their saved library is one they consider good, so these are the positives; the choice is by how a "
           "reel is edited, not by its subject." % len(reels), "",
           "## Typical range (the middle 80% of the reference reels)", "",
           "| measure | low (10th) | typical (median) | high (90th) | what it means |", "|---|---|---|---|---|"]
    for f, (name, meaning, unit) in FEATURES.items():
        lo, md, hi = rules[f]
        out.append("| %s (%s) | %.3g | %.3g | %.3g | %s |" % (name, unit, lo, md, hi, meaning))
    out += ["", "## How to apply", "",
            "Run `py -3.13 -m sense.tastebook check CLIP.mp4`. It lists each measure where the clip falls outside the "
            "typical range. Outside is a question, not a fault: ask whether it was chosen. Report every measure outside "
            "the range that you did not choose on purpose. Passing means \"edited like the reels they save\", never "
            "\"good\": the measures cannot see taste in subject, timing feel, sound or typography.", "",
            "Limit: these reels are portrait phone video; a landscape game capture will sit differently on sharpness and "
            "stillness. Compare like with like when you can.", ""]
    text = chr(10).join(out)
    open(BOOK, "w", encoding="utf-8").write(text)
    print(text)


def check(path):
    rules = json.load(open(os.path.join(HERE, "tastebook_rules.json")))
    feat = features(path)
    outside = 0
    for f, (name, meaning, unit) in FEATURES.items():
        lo, md, hi = rules[f]
        v = feat[f]
        flag = "ok     " if lo <= v <= hi else ("LOW    " if v < lo else "HIGH   ")
        outside += flag.strip() != "ok"
        print("%s %-18s %.3g %s   (reels: %.3g to %.3g, median %.3g)" % (flag, name, v, unit, lo, hi, md))
    print("%d of %d measures outside the reels' typical range" % (outside, len(FEATURES)))


def validate():
    """Not training: how do the user's own good and bad ratings sit against the reel ranges?"""
    rules = json.load(open(os.path.join(HERE, "tastebook_rules.json")))
    cache = json.load(open(CACHE))
    db = core.connect()
    rated = {r["clip"]: r["rating"] for r in db.execute("select * from ratings")}
    rows = {"good": [], "bad": []}
    for c, f in cache.items():
        if "hard_cuts_per_s" not in f:
            f.update(features(os.path.join(CLIPS, c)))
        rows[rated[c]].append(sum(not (rules[k][0] <= f[k] <= rules[k][2]) for k in FEATURES))
    for k, v in rows.items():
        print("%s clips: %d, measures outside range on average %.1f of %d" % (k, len(v), np.mean(v), len(FEATURES)))
    json.dump(cache, open(CACHE, "w"))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["build"]:
        build_reels(int(a[1]) if len(a) > 1 else 200)
    elif a[:1] == ["book"]:
        write_book(json.load(open(REELS)))
    elif a[:1] == ["validate"]:
        validate()
    elif a[:1] == ["check"] and len(a) > 1:
        check(a[1])
    else:
        print(__doc__)

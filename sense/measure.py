"""Measure a clip of visual work (or a reference reel): motion timing and easing, sound, and basic QA.

python -m sense.measure CLIP.mp4 [--out DIR] [--marker] [--crop W:H:X:Y]
python -m sense.measure --selftest

Everything is measured from the pixels and audio samples a viewer gets, so the same report works for a screen
capture, web recording, video edit, or saved reel.

Motion: per frame, the share of pixels that changed (above the local median, so drifting backgrounds do not count).
A transition is a burst of change. Because a moving solid shape changes area in proportion to its speed, the burst's
curve is its speed curve: where the peak sits says ease-in / ease-out, a second opposite push says overshoot.
Comparing each frame with the settled frame finds overshoot; per-cell onsets give the stagger between elements.
"""
import argparse, json, os, re, subprocess, sys, tempfile

import numpy as np


def _probe(path):
    """Return (width, height, fps) using ffprobe (standalone fallback when no external sensor module is present)."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate",
         "-of", "json", path],
        text=True,
    )
    st = json.loads(out)["streams"][0]
    num, _, den = (st.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1)
    return int(st["width"]), int(st["height"]), fps


try:
    import sensor  # type: ignore  # optional external sensor helper
except ImportError:
    class _SensorFallback:
        probe = staticmethod(_probe)
    sensor = _SensorFallback()

W = 480          # analysis width
NOISE = 4        # grey-level change treated as noise at analysis size
CURVE_POINTS = 32


# ---------------------------------------------------------------- frames

def read(path, crop=None, width=W, gray=True):
    """(frames as uint8 [n,h,w] or [n,h,w,3], fps, (full w, full h)). width is the LONGER side after scaling, so a
    portrait reel and a landscape capture cost the same memory."""
    w, h, fps = sensor.probe(path)
    vf = []
    if crop:
        cw, ch, cx, cy = (int(x) for x in crop.split(":"))
        vf.append("crop=%d:%d:%d:%d" % (cw, ch, cx, cy))
        w, h = cw, ch
    sw, sh = (width, int(round(h * width / w / 2)) * 2) if w >= h else (int(round(w * width / h / 2)) * 2, width)
    vf.append("scale=%d:%d" % (sw, sh))
    vf.append("format=gray" if gray else "format=rgb24")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", ",".join(vf), "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    shape = (-1, sh, sw) if gray else (-1, sh, sw, 3)
    px = sh * sw * (1 if gray else 3)
    return np.frombuffer(raw[:len(raw) // px * px], np.uint8).reshape(shape), fps, (w, h)


def frame_at(path, t, crop=None, long_edge=1280):
    """One RGB frame at t seconds, its longer side scaled to long_edge."""
    import cv2
    vf = (["crop=" + crop] if crop else []) + \
         ["scale='if(gt(iw,ih),%d,-2)':'if(gt(iw,ih),-2,%d)'" % (long_edge, long_edge)]
    for back in (0, 0.1, 0.3, 1.0):  # a seek near the very end can land past the last frame
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % max(0.0, t - back), "-i", path, "-frames:v", "1",
                              "-vf", ",".join(vf), "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
        if raw:
            return cv2.cvtColor(cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    raise RuntimeError("no frame at %.2fs in %s" % (t, path))


# ---------------------------------------------------------------- motion

def marker_times(f, w, fps):
    """Input times from the harness's corner marker (pilot/PilotInput.client.lua), at this module's frame size."""
    s = f.shape[2] / w
    mx, my, mw, mh = sensor.MARKER
    x0, y0 = int((w + mx) * s), int(my * s)
    x1, y1 = max(x0 + 2, int((w + mx + mw) * s)), max(y0 + 2, int((my + mh) * s))
    state = f[:, y0:y1, x0:x1].mean(axis=(1, 2)) > 128
    flips = np.nonzero(state[1:] != state[:-1])[0] + 1
    return [round(i / fps, 3) for i in flips], (x0, y0, x1, y1)


def change_curve(f, mask=None):
    """Share of pixels changing per frame step, minus the median of the surrounding second (drift)."""
    out = []
    for i in range(0, len(f) - 1, 256):  # in chunks: a whole reel's frame differences would not fit in memory
        d = np.abs(np.diff(f[i:i + 257].astype(np.int16), axis=0)) > NOISE
        if mask is not None:
            d[:, mask] = False
        out.append(d.mean(axis=(1, 2)))
    return np.concatenate(out) if out else np.zeros(0)


def transitions(raw, fps, on=0.002, quiet=3):
    """Bursts of change: [(start_step, end_step)], end exclusive. A step i is the change from frame i to i+1."""
    k = max(3, int(fps * 0.5))
    pad = np.pad(raw, k, mode="edge")
    level = np.array([np.median(pad[i:i + 2 * k + 1]) for i in range(len(raw))])
    share = np.clip(raw - level, 0, None)
    out, start, calm = [], None, 0
    for i, v in enumerate(share):
        if v >= on:
            start = i if start is None else start
            calm = 0
        elif start is not None:
            calm += 1
            if calm >= quiet:
                out.append((start, i - calm + 1))
                start = None
    if start is not None:
        out.append((start, len(share)))
    # the slow tail of an ease-out sits under the start threshold: extend each end while any change remains
    ext = []
    for s, e in out:
        while e < len(raw) and raw[e] > max(level[e] * 1.5, 1e-4):
            e += 1
        ext.append((s, e))
    return ext, share


def _resample(y, n=CURVE_POINTS):
    if len(y) < 2:
        return np.zeros(n)
    x = np.linspace(0, 1, len(y))
    r = np.interp(np.linspace(0, 1, n), x, y)
    return r / (r.sum() or 1)


def dtw(a, b):
    """Dynamic time warping distance between two normalised curves (0 = same shape)."""
    n, m = len(a), len(b)
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i, j] = abs(a[i - 1] - b[j - 1]) + min(D[i - 1, j], D[i, j - 1], D[i - 1, j - 1])
    return float(D[n, m])


def _overshoot(f, s, e):
    """How far the picture moves away from its settled state again after first getting close to it, as a share of
    where it started (0 = settles straight in). Flow-free: an overshoot passes the end state and comes back."""
    end = f[min(e, len(f) - 1)].astype(np.int16)
    g = np.array([np.abs(f[i].astype(np.int16) - end).mean() for i in range(s, min(e, len(f) - 1) + 1)])
    if len(g) < 3 or g[0] <= 0:
        return 0.0
    low = np.minimum.accumulate(g)
    return float((g - low).max() / g[0])


def motion(f, fps, mask=None, grid=4):
    raw = change_curve(f, mask)
    spans, share = transitions(raw, fps)
    out = []
    h, w = f.shape[1:3]
    for s, e in spans:
        seg = raw[s:e]
        if e - s < 2:
            continue
        # stagger: when each grid cell starts moving inside the burst
        onsets = []
        d = np.abs(np.diff(f[s:e + 1].astype(np.int16), axis=0)) > NOISE
        for gy in range(grid):
            for gx in range(grid):
                cell = d[:, gy * h // grid:(gy + 1) * h // grid, gx * w // grid:(gx + 1) * w // grid].mean(axis=(1, 2))
                hit = np.nonzero(cell > 0.01)[0]
                if len(hit):
                    onsets.append(int(hit[0]))
        out.append({
            "start_s": round((s + 1) / fps, 3), "ms": round((e - s) / fps * 1000), "frames": e - s,
            # where the motion's weight sits in time: under 0.4 snaps in then eases out, over 0.6 eases in, ~0.5 even
            "peak_at": round(float((seg * np.linspace(0, 1, len(seg))).sum() / (seg.sum() or 1)), 2),
            "overshoot": round(_overshoot(f, s, e), 2),                        # > 0.15: it goes past and comes back
            "stagger_ms": round((max(onsets) - min(onsets)) / fps * 1000) if len(onsets) > 1 else 0,
            "area": round(float(seg.max()), 4),                                # share of the frame that moves
            "curve": [round(x, 4) for x in _resample(seg)],
        })
    return out, raw


def ease_words(t):
    p, o = t["peak_at"], t["overshoot"]
    shape = "snaps in and eases out" if p < 0.4 else ("eases in" if p > 0.6 else "even or ease-in-out")
    return "%d ms, %s%s" % (t["ms"], shape, ", overshoots" if o > 0.15 else "")


# ---------------------------------------------------------------- audio

def audio(path, rate=22050):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.float32)
    if not len(a) or np.abs(a).max() < 1e-4:
        return {"present": False}
    onsets, floor = sensor.audio_onsets(path)
    hop = rate // 100
    n = len(a) // hop
    env = 20 * np.log10(np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-7)
    sounds = []
    for k, o in enumerate(onsets):
        i0 = int(o * 100)
        i1 = min(n, int((onsets[k + 1] if k + 1 < len(onsets) else o + 0.6) * 100), i0 + 60)
        if i1 <= i0 + 1:
            continue
        seg = env[i0:i1]
        pk = int(np.argmax(seg))
        tail = np.nonzero(seg[pk:] < seg[pk] - 20)[0]
        clip = a[i0 * hop:i1 * hop]
        spec = np.abs(np.fft.rfft(clip * np.hanning(len(clip))))
        freqs = np.fft.rfftfreq(len(clip), 1 / rate)
        sounds.append({"at_s": o, "peak_dbfs": round(float(20 * np.log10(np.abs(clip).max() + 1e-7)), 1),
                       "attack_ms": pk * 10, "length_ms": int((pk + (tail[0] if len(tail) else len(seg) - pk)) * 10),
                       "centroid_hz": int((spec * freqs).sum() / (spec.sum() or 1))})
    loud = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                          capture_output=True, text=True, errors="replace").stderr
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", loud)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", loud)
    bed = float(np.percentile(env, 20))
    return {"present": True, "lufs": float(lufs[-1]) if lufs else None, "true_peak_dbfs": float(tp[-1]) if tp else None,
            "clipping": bool(tp and float(tp[-1]) > -1.0), "bed_db": round(bed, 1), "sounds": sounds,
            "effects_above_bed_db": round(float(np.median([env[int(s["at_s"] * 100):int(s["at_s"] * 100) + 5].max()
                                                           for s in sounds])) - bed, 1) if sounds else None}


def sync_mark(f, fps, path, look_s=10.0):
    """Offset of the capture's audio against its video, from the sync mark: a full-screen white flash and a sharp
    sound in the same frame. Returns ms to subtract from sound times (positive = sound recorded late, negative =
    early; Studio captures ran about 380 ms early), or None without a mark."""
    n = min(len(f), int(look_s * fps))
    lum = f[:n].mean(axis=(1, 2))
    flash = np.nonzero(lum > 235)[0]
    if not len(flash):
        return None
    onsets, _ = sensor.audio_onsets(path)
    t_flash = flash[0] / fps
    near = [o for o in onsets if abs(o - t_flash) <= 0.7]
    return round((near[0] - t_flash) * 1000) if near else None  # the ping itself, not its tail: fire the mark in a quiet moment


def av_sync(trans, snd, offset_ms=0):
    """Each sound against the nearest transition start, after removing the capture offset."""
    out = []
    for s in snd.get("sounds", []):
        t = s["at_s"] - offset_ms / 1000
        near = min(trans, key=lambda x: abs(x["start_s"] - t), default=None)
        if near and abs(near["start_s"] - t) <= 0.3:
            lag = round((t - near["start_s"]) * 1000)
            out.append({"sound_s": round(t, 3), "transition_s": near["start_s"], "lag_ms": lag,
                        "flag": "late" if lag > 40 else ("early" if lag < -20 else None)})
    return out


# ---------------------------------------------------------------- basic QA

TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def ocr_boxes(rgb):
    """Word boxes with Tesseract (TSV), on the frame and on its inverted grey (light text on dark is missed otherwise).
    Stylised or tilted display type is often missed: missing text is unknown, not a pass."""
    import cv2
    boxes = []
    with tempfile.TemporaryDirectory() as d:
        for k, img in enumerate((cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), 255 - cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))):
            p = os.path.join(d, "f%d.png" % k)
            cv2.imwrite(p, img)
            tsv = subprocess.run([TESS, p, "stdout", "--psm", "11", "tsv"], capture_output=True, text=True,
                                 errors="replace").stdout
            for line in tsv.splitlines()[1:]:
                c = line.split("\t")
                if len(c) == 12 and len(c[11].strip()) > 1 and float(c[10]) > 55:
                    b = {"text": c[11].strip(), "x": int(c[6]), "y": int(c[7]), "w": int(c[8]), "h": int(c[9]),
                         "line": (k, c[2], c[3], c[4])}
                    if not any(abs(b["x"] - o["x"]) < 6 and abs(b["y"] - o["y"]) < 6 for o in boxes):
                        boxes.append(b)
    return boxes


def _lum(rgb):
    c = rgb / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def contrast(rgb, b):
    """WCAG ratio between the text and its background inside a word box (two luminance clusters)."""
    patch = _lum(rgb[b["y"]:b["y"] + b["h"], b["x"]:b["x"] + b["w"]].astype(np.float64)).ravel()
    if patch.size < 8:
        return None
    lo, hi = np.percentile(patch, 10), np.percentile(patch, 90)
    return round((hi + 0.05) / (lo + 0.05), 2)


def qa(rgb_frames, times):
    """Cut-off text, overlapping text and low contrast on the given frames (settled frames after each transition)."""
    problems = []
    for rgb, t in zip(rgb_frames, times):
        h, w = rgb.shape[:2]
        boxes = ocr_boxes(rgb)
        for b in boxes:
            m = max(2, b["h"] // 2)  # words past the edge are not read, so the last readable one sits within half a letter
            if b["x"] <= m or b["y"] <= m or b["x"] + b["w"] >= w - m or b["y"] + b["h"] >= h - m:
                problems.append({"at_s": t, "kind": "text cut off or jammed against the frame edge", "text": b["text"]})
            r = contrast(rgb, b)
            large = b["h"] >= 0.04 * h
            if r is not None and r < (3.0 if large else 4.5):
                problems.append({"at_s": t, "kind": "low contrast %.1f:1" % r, "text": b["text"]})
        # shortcut: overlapping words usually become unreadable to OCR, so overlaps mostly fall to the blind judge
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                # same OCR pass, different lines: two passes may box the same word slightly differently
                if a["line"][0] == b["line"][0] and a["line"] != b["line"] and a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] \
                        and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]:
                    problems.append({"at_s": t, "kind": "overlapping text", "text": a["text"] + " / " + b["text"]})
        if not boxes:
            problems.append({"at_s": t, "kind": "no readable text (unknown, check by eye)", "text": ""})
    return problems


# ---------------------------------------------------------------- report

def cut(path, start, end):
    """A window of a clip (e.g. the part of a tutorial reel that shows the menu) as a temporary mp4."""
    out = os.path.join(tempfile.mkdtemp(), "%s_%.1f-%.1f.mp4" % (os.path.splitext(os.path.basename(path))[0], start, end))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-to", str(end), "-i", path, "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "16", "-c:a", "aac", out], check=True)
    return out


def measure(path, crop=None, marker=False, with_qa=True, span=None):
    """span=(start_s, end_s) measures only that window; times in the report are then relative to its start."""
    if span:
        path = cut(path, *span)
    f, fps, (w, h) = read(path, crop)
    mask = None
    inputs = []
    if marker:
        inputs, box = marker_times(f, w, fps)
        mask = np.zeros(f.shape[1:], bool)
        x0, y0, x1, y1 = box
        mask[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = True
    trans, raw = motion(f, fps, mask)
    snd = audio(path)
    offset = sync_mark(f, fps, path)
    rep = {"clip": os.path.basename(path), "fps": round(fps, 2), "duration_s": round(len(f) / fps, 2),
           "inputs": inputs, "transitions": trans, "audio": snd, "sync_mark_offset_ms": offset,
           "av_sync": av_sync(trans, snd, offset or 0) if snd.get("present") else []}
    if marker:
        dead = []
        for t in inputs:
            j = int(t * fps)
            if not (raw[max(0, j - 2):j + int(fps)] > 0.002).any():
                dead.append(t)
        rep["inputs_without_reaction"] = dead
    if with_qa:
        settle = [min(len(f) - 1, int(round((x["start_s"] + x["ms"] / 1000) * fps)) + 2) for x in trans] or [len(f) - 1]
        # only the settled frames, grabbed one by one: decoding a whole reel in colour runs to gigabytes
        settle = sorted(set(min(len(f) - 1, s) for s in settle))[:8]
        times = [round(i / fps, 2) for i in settle]
        rep["qa"] = qa([frame_at(path, t, crop) for t in times], times)
    rep["summary"] = [ease_words(t) + " at %.2fs" % t["start_s"] for t in trans]
    return rep


def compare(mine, refs):
    """Motion and sound of an attempt against references, as fix-ready lines."""
    lines = []
    rt = [t for r in refs for t in r["transitions"]]
    if rt and mine["transitions"]:
        med = lambda xs: float(np.median(xs))
        for k, t in enumerate(mine["transitions"]):
            best = min(rt, key=lambda r: dtw(np.array(t["curve"]), np.array(r["curve"])))
            d = dtw(np.array(t["curve"]), np.array(best["curve"]))
            lines.append("transition %d (%.2fs): %s; closest reference %s; shape distance %.2f (0 same, >0.6 different)"
                         % (k + 1, t["start_s"], ease_words(t), ease_words(best), d))
        lines.append("durations: yours median %d ms, references median %d ms" %
                     (med([t["ms"] for t in mine["transitions"]]), med([t["ms"] for t in rt])))
        lines.append("stagger: yours median %d ms, references median %d ms" %
                     (med([t["stagger_ms"] for t in mine["transitions"]]), med([t["stagger_ms"] for t in rt])))
    rs = [s for r in refs for s in r["audio"].get("sounds", [])]
    ms = mine["audio"].get("sounds", [])
    if rs and ms:
        f = lambda key, xs: int(np.median([s[key] for s in xs]))
        for key, unit in (("centroid_hz", "Hz brightness"), ("length_ms", "ms length"), ("attack_ms", "ms attack")):
            lines.append("sounds %s: yours %d, references %d" % (unit, f(key, ms), f(key, rs)))
    for s in mine.get("av_sync", []):
        if s["flag"]:
            lines.append("sound at %.2fs is %s by %d ms against its transition" % (s["sound_s"], s["flag"], abs(s["lag_ms"])))
    if mine["audio"].get("clipping"):
        lines.append("audio clips (true peak %.1f dBFS)" % mine["audio"]["true_peak_dbfs"])
    return lines


# ---------------------------------------------------------------- self-test

def _synthetic(path, ease, dur_s, fps=60, total=1.6, start=0.4):
    """A white box sliding 600 px on grey with a known easing and duration."""
    import cv2
    wr = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (960, 540))
    for i in range(int(total * fps)):
        t = min(1.0, max(0.0, (i / fps - start) / dur_s))
        if ease == "linear":
            p = t
        elif ease == "ease_out":
            p = 1 - (1 - t) ** 3
        elif ease == "ease_in":
            p = t ** 3
        else:  # back out: past the end and back
            c = 2.2
            p = 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
        img = np.full((540, 960, 3), 90, np.uint8)
        x = int(80 + 600 * p)
        img[200:340, x:x + 140] = 255 if ease != "flash" else 90
        wr.write(img)
    wr.release()


def selftest():
    d = tempfile.mkdtemp()
    got = {}
    for ease, dur in (("linear", 0.30), ("ease_out", 0.25), ("ease_in", 0.25), ("back", 0.40)):
        p = os.path.join(d, ease + ".mp4")
        _synthetic(p, ease, dur)
        f, fps, _ = read(p)
        tr, _ = motion(f, fps)
        assert len(tr) == 1, (ease, tr)
        t = tr[0]
        got[ease] = t
        assert abs(t["start_s"] - 0.4) <= 2 / fps, (ease, t["start_s"])
        assert abs(t["ms"] - dur * 1000) <= 2 * 1000 / fps + 1, (ease, t["ms"], dur)
    print({k: (v["peak_at"], v["overshoot"]) for k, v in got.items()})
    assert got["ease_out"]["peak_at"] < 0.4 < 0.6 < got["ease_in"]["peak_at"], (got["ease_out"]["peak_at"], got["ease_in"]["peak_at"])
    assert 0.4 <= got["linear"]["peak_at"] <= 0.6, got["linear"]["peak_at"]
    assert got["back"]["overshoot"] > 0.15, got["back"]["overshoot"]
    assert got["ease_out"]["overshoot"] < 0.15 and got["linear"]["overshoot"] < 0.15, (got["ease_out"]["overshoot"], got["linear"]["overshoot"])
    same = dtw(np.array(got["ease_out"]["curve"]), np.array(got["ease_out"]["curve"]))
    diff = dtw(np.array(got["ease_out"]["curve"]), np.array(got["ease_in"]["curve"]))
    assert same == 0 and diff > 0.3, (same, diff)
    import cv2
    frame = np.full((780, 1444, 3), 120, np.uint8)
    cv2.putText(frame, "CUT OFF AT THE EDGE", (1100, 600), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 4)
    cv2.putText(frame, "SAFE TEXT", (300, 200), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 4)
    probs = qa([frame], [0])
    assert [p["kind"] for p in probs] == ["text cut off or jammed against the frame edge"], probs
    print("selftest ok:", {k: ease_words(v) for k, v in got.items()})


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--crop")
    ap.add_argument("--span", help="START:END seconds, e.g. 12.5:18")
    ap.add_argument("--marker", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.clip:
        selftest()
        sys.exit(0)
    r = measure(a.clip, a.crop, a.marker, span=tuple(map(float, a.span.split(":"))) if a.span else None)
    if a.out:
        json.dump(r, open(a.out, "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: r[k] for k in ("summary", "sync_mark_offset_ms", "av_sync")} | {"qa": r.get("qa")}, indent=1))

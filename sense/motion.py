"""How much a clip moves, and how alive it feels: the gap the 2026-11-18 menu rejection exposed ("there's no
animation") while every timing number looked fine.

py -3.13 -m sense.motion CLIP.mp4[@START:END[@W:H:X:Y]] [--png OUT.png]
py -3.13 -m sense.motion --selftest

Each frame is compared with the frame 100 ms earlier, at a small size. Optical flow was tried first and dropped:
it only sees texture and edges, so a flat slab sweeping across the screen (what menus are made of) read as almost
no motion. Hard cuts (most of the picture replaced within one frame) are dropped: they are edits, not motion.

  moving   share of the picture changing within 100 ms, averaged over the clip (how much of the screen is alive)
  alive    share of seconds in which more than 2 % of the picture changes (does it ever sit still)
  peak     95th percentile of that share (how big the big moments are)
  sweep    share of moments in which over 15 % of the picture changes at once (big gestures: slabs, pans, pops)
  events   bursts per second: times the changing share jumps up (how often something happens)

The picture (--png) shows where and when things move: a heat map of accumulated change over a middle frame, and a
timeline of the changing share. The blind judge only gets still images, so this is how it sees motion.
"""
import argparse, json, os, sys

import numpy as np

from sense import measure, style

H = 240           # analysis height
LAG_S = 0.1       # compare frames this far apart
DIFF = 14         # grey levels that count as change
CUT = 0.55        # share of pixels changing by over 40 grey levels within ONE frame: a cut


def flows(path, crop=None):
    """(per-step boolean change maps over LAG_S, fps, kept-step mask, frames)."""
    w, h, _ = measure.sensor.probe(path)
    if crop:
        w, h = (int(x) for x in crop.split(":")[:2])
    f, fps, _ = measure.read(path, crop, width=H if h >= w else int(round(H * w / h)))
    f = f.astype(np.int16)
    lag = max(1, int(round(LAG_S * fps)))
    cut_at = np.array([(np.abs(f[i + 1] - f[i]) > 40).mean() > CUT for i in range(len(f) - 1)] + [False])
    maps, keep = [], []
    for i in range(lag, len(f)):
        maps.append(np.abs(f[i] - f[i - lag]) > DIFF)
        keep.append(not cut_at[i - lag:i].any())
    return np.array(maps), fps, np.array(keep), f.astype(np.uint8)


def stats(maps, fps, keep):
    m = maps[keep] if keep.any() else maps
    share = m.mean(axis=(1, 2))
    per_s = max(1, int(round(fps)))
    secs = [share[i:i + per_s].max() for i in range(0, len(share), per_s)]
    # an event starts when the changing share goes over 3 %, and only counts again after it has dropped under 1.5 %:
    # without that, a background hovering around 3 % counted every wobble as a new event
    rises, armed = [], True
    for i, v in enumerate(share):
        if armed and v > 0.03:
            rises.append(i)
            armed = False
        elif v < 0.015:
            armed = True
    return {"moving": round(float(share.mean()), 3),
            "alive": round(float(np.mean([s > 0.02 for s in secs])), 2),
            "peak": round(float(np.percentile(share, 95)), 3),
            "sweep": round(float((share > 0.15).mean()), 3),
            "events": round(len(rises) / max(0.1, len(share) / fps), 2),
            "seconds": round(len(maps) / fps, 1)}


def picture(mags, fps, keep, frames, out_png, title=""):
    """Heat map of where things moved, over a middle frame, above a timeline of moving share and speed."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    acc = (mags[keep] if keep.any() else mags).mean(axis=0)
    heat = np.clip(acc / max(0.02, np.percentile(acc, 99)), 0, 1)
    base = cv2.cvtColor(frames[len(frames) // 2], cv2.COLOR_GRAY2RGB).astype(np.float32) * 0.45
    col = cv2.applyColorMap((heat * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)[..., ::-1].astype(np.float32)
    img = np.clip(base + col * heat[..., None] * 1.1, 0, 255).astype(np.uint8)
    top = Image.fromarray(img)
    if top.height != 300:
        top = top.resize((int(top.width * 300 / top.height), 300))
    W = max(top.width, 780)
    canvas = Image.new("RGB", (W, 300 + 150), (18, 18, 22))
    canvas.paste(top, (0, 0))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    moving = mags.mean(axis=(1, 2))
    n = len(moving)
    y0, gh = 318, 110
    d.rectangle([0, y0, W, y0 + gh], fill=(28, 28, 34))
    for series, scale, colr in ((moving, 0.5, (255, 120, 60)),):
        pts = [(int(i * (W - 1) / max(1, n - 1)), int(y0 + gh - min(1, v / scale) * gh)) for i, v in enumerate(series)]
        d.line(pts, fill=colr, width=2)
    for i in range(n):
        if not keep[i]:
            x = int(i * (W - 1) / max(1, n - 1))
            d.line([(x, y0), (x, y0 + gh)], fill=(90, 90, 90))
    for s in range(int(n / fps) + 1):
        x = int(s * fps * (W - 1) / max(1, n - 1))
        d.line([(x, y0 + gh), (x, y0 + gh + 4)], fill=(200, 200, 200))
        if s % 5 == 0:
            d.text((x + 2, y0 + gh + 4), "%ds" % s, fill=(200, 200, 200), font=font)
    d.text((6, 302), (title + "  " if title else "") + "orange: share of picture changing within 0.1 s (top = half)   "
           "grey: cuts", fill=(230, 230, 230), font=font)
    canvas.save(out_png)


def analyse(spec, out_png=None, title=""):
    path, span, crop = style._spec(spec)
    if span:
        path = measure.cut(path, *span)
    mags, fps, keep, frames = flows(path, crop)
    if out_png:
        picture(mags, fps, keep, frames, out_png, title)
    return stats(mags, fps, keep)


def compare(mine, refs):
    """Plain lines: the attempt's amount of motion against the references' range."""
    lines = []
    names = {"moving": "share of the picture moving", "alive": "seconds with visible motion",
             "peak": "size of the big moments", "sweep": "moments with a big area moving at once",
             "events": "things happening per second"}
    for k, label in names.items():
        lo, hi = min(r[k] for r in refs), max(r[k] for r in refs)
        v = mine[k]
        verdict = "within" if lo * 0.7 <= v <= hi * 1.3 else ("FAR BELOW" if v < lo * 0.5 else
                                                              "below" if v < lo else "above")
        lines.append("%s: yours %s, references %s-%s (%s)" % (label, v, lo, hi, verdict))
    return lines


def selftest():
    import cv2, tempfile
    d = tempfile.mkdtemp()
    out = {}
    for name in ("still", "twitch", "drift", "sweep"):
        p = os.path.join(d, name + ".mp4")
        wr = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*"mp4v"), 60, (640, 360))
        tex = np.where((np.arange(1400) // 40) % 2 == 0, 70, 150).astype(np.uint8)[None, :].repeat(360, axis=0)
        for i in range(180):
            t = i / 60
            img = np.full((360, 640), 90, np.uint8)
            if name == "drift":
                off = int(40 * t)                                   # whole background drifts 40 px/s
                img = tex[:, off:off + 640].copy()
            if name == "twitch" and 1.0 <= t < 1.15:                # one small box grows 10 % for 150 ms
                img[160:200, 300:340 + int(4 * (t - 1) / 0.15)] = 255
            elif name == "twitch":
                img[160:200, 300:340] = 255
            if name == "sweep":                                     # a big slab crosses the screen in 0.4 s, twice
                for t0 in (0.5, 1.8):
                    if t0 <= t < t0 + 0.4:
                        x = int(-400 + (t - t0) / 0.4 * 1440)
                        img[:, max(0, x):max(0, x + 400)] = 230
            wr.write(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
        wr.release()
        out[name] = analyse(p)
    print(json.dumps(out))
    assert out["still"]["moving"] < 0.005 and out["still"]["alive"] == 0, out["still"]
    assert out["twitch"]["moving"] < 0.01 and out["twitch"]["sweep"] == 0, out["twitch"]
    # stripes drifting 40 px/s: always a little alive, never a big moment
    assert out["drift"]["alive"] == 1 and 0.05 < out["drift"]["moving"] < 0.15 and out["drift"]["sweep"] == 0, out["drift"]
    assert out["sweep"]["sweep"] > 0.1 and out["sweep"]["peak"] > 0.3 and out["sweep"]["events"] >= 0.5, out["sweep"]
    print("selftest ok")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--png")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.clip:
        selftest()
    else:
        print(json.dumps(analyse(a.clip, a.png), indent=1))

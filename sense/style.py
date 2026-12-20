"""Style sheet from reference clips, and palette comparison of an attempt against it.

py -3.13 -m sense.style sheet OUT_DIR REF.mp4[@START:END[@W:H:X:Y]] [REF2...]   -> OUT_DIR/style.json + style.png
py -3.13 -m sense.style palette CLIP.mp4[@START:END] --against OUT_DIR/style.json

Palette: k-means in Lab space on frames sampled across the clip, with the top and bottom 8 % cut off (phone UI,
captions and creator watermarks live there). Typography is described by the judge-style subagent from the crops in
style.png, because no local tool reads display lettering reliably; it goes into style.json under "type".
"""
import argparse, json, os, subprocess, sys

import numpy as np

from sense import measure

K = 6


def _spec(arg):
    """CLIP[@START:END[@W:H:X:Y]]: a window of the clip, optionally cropped to where the work is shown."""
    parts = arg.split("@")
    span = tuple(map(float, parts[1].split(":"))) if len(parts) > 1 and parts[1] else None
    return parts[0], span, (parts[2] if len(parts) > 2 else None)


def sample_frames(path, span=None, crop=None, n=24, width=480):
    """n frames spread over the clip (grabbed one by one), as uint8 [n,h,w,3], and the path actually read."""
    if span:
        path = measure.cut(path, *span)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                               capture_output=True, text=True).stdout.strip() or 0)
    f = np.stack([measure.frame_at(path, t, crop, long_edge=width) for t in np.linspace(0.02 * dur, 0.98 * dur, n)])
    h = f.shape[1]
    trim = 0 if crop else int(h * 0.08)  # uncropped: phone UI, captions and watermarks sit at the top and bottom
    return f[:, trim:h - trim], path


def palette(frames, k=K):
    """[(hex, share)] most used first. Near-identical clusters are merged."""
    import cv2
    px = frames.reshape(-1, 3)[:: max(1, frames.size // 3 // 60000)]
    lab = cv2.cvtColor(px.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    _, lab_lbl, centers = cv2.kmeans(lab, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3,
                                     cv2.KMEANS_PP_CENTERS)
    shares = np.bincount(lab_lbl.ravel(), minlength=k) / len(lab_lbl)
    rgb = cv2.cvtColor(centers.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    out = []
    for i in np.argsort(-shares):
        hx = "#%02X%02X%02X" % tuple(int(x) for x in rgb[i])
        same = next((o for o in out if _dist(o[0], hx) < 12), None)
        if same:
            same[1] += float(shares[i])
        else:
            out.append([hx, float(shares[i])])
    return [(h, round(s, 3)) for h, s in out]


def _lab(hx):
    import cv2
    rgb = np.array([[[int(hx[i:i + 2], 16) for i in (1, 3, 5)]]], np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).reshape(3).astype(float) * [100 / 255, 1, 1] - [0, 128, 128]


def _dist(a, b):
    return float(np.linalg.norm(_lab(a) - _lab(b)))  # about 2.3 is a just-noticeable difference


def _contrast(a, b):
    lum = lambda hx: float(measure._lum(np.array([int(hx[i:i + 2], 16) for i in (1, 3, 5)], float)))
    la, lb = sorted((lum(a), lum(b)))
    return round((lb + 0.05) / (la + 0.05), 1)


def compare_palette(mine, ref):
    """Fix-ready lines: each main reference colour against the closest colour in the attempt."""
    lines = []
    for hx, share in ref[:4]:
        near = min(mine, key=lambda m: _dist(m[0], hx))
        d = _dist(near[0], hx)
        verdict = "matches" if d < 10 else ("close" if d < 25 else "MISSING")
        lines.append("ref colour %s (%.0f%% of screen): yours %s %s at %.0f%% (difference %.0f; under 10 reads as "
                     "the same)" % (hx, share * 100, verdict, near[0], near[1] * 100, d))
    extra = [m for m in mine[:4] if min(_dist(m[0], r[0]) for r in ref) > 25 and m[1] > 0.08]
    for hx, share in extra:
        lines.append("yours uses %s on %.0f%% of the screen; no reference colour is close" % (hx, share * 100))
    lines.append("main pair contrast: refs %.1f:1, yours %.1f:1" % (_contrast(ref[0][0], ref[1][0]),
                                                                    _contrast(mine[0][0], mine[1][0])))
    return lines


def sheet(out_dir, refs):
    """style.json (palette, motion, audio per reference and pooled) and style.png for the user and the judge."""
    from PIL import Image, ImageDraw, ImageFont
    os.makedirs(out_dir, exist_ok=True)
    pooled, items, strips = [], [], []
    for arg in refs:
        path, span, crop = _spec(arg)
        frames, cut_path = sample_frames(path, span, crop)
        pal = palette(frames)
        rep = measure.measure(cut_path, crop, with_qa=False)
        items.append({"clip": arg, "palette": pal, "motion": rep["summary"],
                      "median_transition_ms": int(np.median([t["ms"] for t in rep["transitions"]])) if rep["transitions"] else None,
                      "sounds": rep["audio"].get("sounds", [])[:12], "lufs": rep["audio"].get("lufs")})
        pooled.append(frames)
        strips.append((arg, frames[np.linspace(0, len(frames) - 1, 4).astype(int)], pal))
    allp = palette(np.concatenate([f[:: max(1, len(f) // 12)] for f in pooled]))
    style = {"palette": allp, "references": items,
             "type": "TO FILL: weight, case, mixed fonts, rotation in degrees, outline or shadow, size as share of "
                     "screen height, described from style.png by the judge-style subagent"}
    json.dump(style, open(os.path.join(out_dir, "style.json"), "w", encoding="utf-8"), indent=1)

    # one image: pooled swatches, then per reference four frames and its own swatches
    tw = 240
    th = int(strips[0][1].shape[1] * tw / strips[0][1].shape[2])
    W = tw * 4 + 260
    H = 90 + len(strips) * (th + 40)
    img = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    x = 10
    for hx, share in allp:
        w = max(40, int((W - 20) * share))
        d.rectangle([x, 10, x + w, 60], fill=hx)
        d.text((x + 4, 64), "%s %d%%" % (hx, share * 100), fill=(230, 230, 230), font=font)
        x += w
    y = 90
    for arg, fr, pal in strips:
        d.text((10, y), os.path.basename(arg)[:90], fill=(230, 230, 230), font=font)
        for i, im in enumerate(fr):
            img.paste(Image.fromarray(im).resize((tw, th)), (i * tw, y + 20))
        for j, (hx, share) in enumerate(pal[:6]):
            d.rectangle([tw * 4 + 10, y + 20 + j * 28, tw * 4 + 60, y + 44 + j * 28], fill=hx)
            d.text((tw * 4 + 66, y + 24 + j * 28), "%s %d%%" % (hx, share * 100), fill=(230, 230, 230), font=font)
        y += th + 40
    img.save(os.path.join(out_dir, "style.png"))
    return style


def selftest():
    f = np.zeros((4, 60, 80, 3), np.uint8)
    f[:, :, :40] = (230, 0, 18)   # Persona red on half
    f[:, :, 40:60] = (10, 10, 10)
    f[:, :, 60:] = (250, 250, 250)
    pal = palette(f, k=4)
    assert pal[0][0] in ("#E60012", "#E50012", "#E60112", "#E50112") or _dist(pal[0][0], "#E60012") < 3, pal
    assert abs(pal[0][1] - 0.5) < 0.02 and len(pal) == 3, pal
    lines = compare_palette([("#C0392B", 0.5), ("#0A0A0A", 0.3), ("#FAFAFA", 0.2)], pal)
    assert "close" in lines[0] or "MISSING" in lines[0], lines
    assert "matches" in lines[1], lines
    print("selftest ok:", pal, lines[0])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("sheet", "palette", "selftest"))
    ap.add_argument("args", nargs="*")
    ap.add_argument("--against")
    a = ap.parse_args()
    if a.cmd == "selftest":
        selftest()
    elif a.cmd == "sheet":
        s = sheet(a.args[0], a.args[1:])
        print(json.dumps(s["palette"]), "->", os.path.join(a.args[0], "style.png"))
    else:
        path, span, crop = _spec(a.args[0])
        mine = palette(sample_frames(path, span, crop)[0])
        print(json.dumps(mine))
        if a.against:
            print("\n".join(compare_palette(mine, json.load(open(a.against, encoding="utf-8"))["palette"])))

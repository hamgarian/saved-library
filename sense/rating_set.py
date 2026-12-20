"""Build a shuffled clip rating set from a user-supplied JSON manifest (no personal clips are bundled).

python -m sense.rating_set --manifest path/to/clips.json
"""
import argparse, json, os, random, subprocess, sys

from saved_library import config

HERE = os.path.dirname(os.path.abspath(__file__))


def _default_out():
    return os.path.join(str(config.data_dir()), "rating_set")


def build(manifest_path=None, out_dir=None, seed=7):
    """Manifest JSON entries: {what, source, start?, end?, video_filter?, audio_filter?}."""
    out_dir = out_dir or _default_out()
    if not manifest_path or not os.path.exists(manifest_path):
        sys.exit("Pass --manifest path/to/clips.json (list of {what, source, start, end, video_filter, audio_filter}).")
    clips = json.load(open(manifest_path, encoding="utf-8"))
    os.makedirs(out_dir, exist_ok=True)
    order = list(range(len(clips)))
    random.Random(seed).shuffle(order)
    manifest = []
    for n, i in enumerate(order, 1):
        c = clips[i]
        what, src = c["what"], c["source"]
        s, e, vf, af = c.get("start"), c.get("end"), c.get("video_filter"), c.get("audio_filter")
        if not os.path.exists(src):
            sys.exit("missing source %s" % src)
        name = "clip%02d.mp4" % n
        cmd = ["ffmpeg", "-v", "error", "-y"] + (["-ss", str(s)] if s is not None else []) + \
              (["-to", str(e)] if e is not None else []) + ["-i", src]
        vf = ",".join(x for x in (vf, "scale=-2:720:flags=lanczos", "fps=60") if x)
        cmd += ["-vf", vf] + (["-af", af] if af else []) + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                                                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
                                                            os.path.join(out_dir, name)]
        subprocess.run(cmd, check=True)
        manifest.append({"clip": name, "what": what, "source": src,
                         "span": [s, e], "video_filter": vf, "audio_filter": af})
        print(name, what)
    json.dump(manifest, open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", help="JSON file listing clips to include")
    ap.add_argument("--out", default=None, help="Output folder (default: <data_dir>/rating_set)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    build(a.manifest, a.out, a.seed)

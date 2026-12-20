"""Check a blind judge against user ratings stored in the library DB.

python -m sense.calibrate pack --topics topics.json   -> packs per rated clip
python -m sense.calibrate report                      -> agreement table against ratings stored via /rate
"""
import argparse, json, os, sys

from saved_library import config
from saved_library import library_core
from sense import judge


def _rset_dir():
    return os.path.join(str(config.data_dir()), "rating_set")


def _runs_dir():
    return os.path.join(str(config.data_dir()), "runs", "calib")


def pack_all(topics_path=None):
    rset = _rset_dir()
    runs = _runs_dir()
    manifest = json.load(open(os.path.join(rset, "manifest.json"), encoding="utf-8"))
    topics = json.load(open(topics_path, encoding="utf-8")) if topics_path and os.path.exists(topics_path) else {}
    default_topic = topics.get("default") or {"task": "visual quality and craft", "refs": []}
    for m in manifest:
        entry = topics.get(m.get("topic") or "default") or default_topic
        refs = list(entry.get("refs") or [])
        if not refs:
            print("skip", m["clip"], "(no reference clips configured in --topics)")
            continue
        src = os.path.join(rset, m["clip"]).replace("\\", "/")
        own = os.path.basename(m["source"]).split(".")[0]
        refs = [r for r in refs if own not in r] or refs
        out = os.path.join(runs, m["clip"][:-4])
        if os.path.exists(os.path.join(out, "prompt.md")):
            continue
        judge.pack(out, src, refs, task=entry["task"], seed=hash(m["clip"]) % 1000)
        print(m["clip"], "->", out)


def report():
    rset = _rset_dir()
    runs = _runs_dir()
    rated = library_core.ratings()
    manifest = {m["clip"]: m for m in json.load(open(os.path.join(rset, "manifest.json"), encoding="utf-8"))}
    agree = n = bad_passed = 0
    rows = []
    for clip in sorted(manifest):
        d = os.path.join(runs, clip[:-4])
        if clip not in rated or not os.path.exists(os.path.join(d, "verdict.json")):
            continue
        s = judge.score(d)
        user_good = rated[clip]["rating"] == "good"
        n += 1
        agree += s["pass"] == user_good
        bad_passed += s["pass"] and not user_good
        rows.append("%s %-4s judge %-4s %s | %s | user: %s" % (clip, "good" if user_good else "bad",
                    "pass" if s["pass"] else "fail", "" if s["pass"] == user_good else "DISAGREE",
                    manifest[clip]["what"], rated[clip].get("note") or ""))
    print("\n".join(rows))
    print("agreement %d/%d, bad clips the judge passed: %d -> %s" % (
        agree, n, bad_passed, "judge may run alone" if n >= 20 and agree >= 0.8 * n and not bad_passed else "not yet"))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("--topics", default=None, help="JSON mapping topic -> {task, refs}")
    p.set_defaults(fn=lambda a: pack_all(a.topics))
    sub.add_parser("report").set_defaults(fn=lambda _a: report())
    a = ap.parse_args()
    a.fn(a)

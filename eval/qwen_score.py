"""Score a Qwen pilot file against the Gemini results stored beside it, so each tuning round is measured the same way.

py -3.13 qwen_score.py qwen_pilot2.json [more.json ...]
Scores per post, averaged (Gemini's own numbers are the target):
  beats   timeline entries
  tags    total tags
  recall  share of Gemini's tags that Qwen also has (exact, or same words in another order / a shared main word)
  speech  share of transcript words that appear in the timeline 'audio' fields (posts with a transcript only)
  banned  tags the prompt forbids;  meta_bad  meta tags that contradict the post
"""
import json, re, sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
BANNED = {"short_form_video", "vertical_video", "reel", "cut", "scene_change", "instagram_reel"}


def tagset(j):
    out = set()
    for v in (j.get("tags") or {}).values():
        for x in v if isinstance(v, list) else []:
            t = x.get("tag") if isinstance(x, dict) else x
            if isinstance(t, str):
                out.add(t.lower().strip())
    return out


def words(s):
    return re.findall(r"[a-z0-9À-￿']+", (s or "").lower())


def recall(ref, got):
    if not ref:
        return None
    gw = [set(t.split("_")) - {"and", "of", "the", "a"} for t in got]
    hit = 0
    for t in ref:
        if t in got:
            hit += 1
            continue
        w = set(t.split("_")) - {"and", "of", "the", "a"}
        if w and any(len(w & g) / len(w) >= 0.5 for g in gw):
            hit += 1
    return hit / len(ref)


def speech(j, transcript):
    tw = words(transcript)
    if len(tw) < 5:
        return None
    heard = set(words(" ".join(b.get("audio") or "" for b in j.get("timeline") or [])))
    return sum(w in heard for w in tw) / len(tw)


def meta_bad(j):
    m = {t for t in tagset({"tags": {"meta": (j.get("tags") or {}).get("meta") or []}})}
    bad = 0
    bad += "has_tutorial_steps" in m and not j.get("steps")
    bad += "low_information" in m and bool(m & {"depth_walkthrough", "depth_spark"})
    bad += "depth_walkthrough" in m and "depth_spark" in m
    return bad


def long_share(j):
    """Share of timeline entries longer than 6 s (the prompt allows 5): an uneven timeline hides detail."""
    import modal_qwen as m
    sp = [m.span(b.get("t")) for b in j.get("timeline") or []]
    sp = [s for s in sp if s]
    return sum(b - a > 6 for a, b in sp) / len(sp) if sp else None


def score(j, transcript):
    tg = tagset(j)
    return {"beats": len(j.get("timeline") or []), "long": long_share(j), "steps": len(j.get("steps") or []),
            "tags": len(tg), "speech": speech(j, transcript),
            "banned": len(tg & BANNED), "meta_bad": meta_bad(j)}


def main(paths):
    import tags
    db = tags.db_connect()
    for path in paths:
        rep = json.load(open(path, encoding="utf-8"))
        rows = {r["code"]: r for r in db.execute(
            "select code, transcript from posts where code in (%s)" % ",".join("?" * len(rep)), [r["code"] for r in rep])}
        acc = {"gemini": [], "qwen": []}
        for r in rep:
            tr = rows[r["code"]]["transcript"]
            g, q = score(r["gemini"], tr), score(r["qwen"] or {}, tr)
            q["recall"] = recall(tagset(r["gemini"]), tagset(r["qwen"] or {}))
            g["recall"] = 1.0
            acc["gemini"].append(g)
            acc["qwen"].append(q)
        # steps judged per kind of post: an average hides one post that invents 17 steps
        tut = [(len(r["gemini"].get("steps") or []), len((r["qwen"] or {}).get("steps") or [])) for r in rep]
        has = [q >= 2 for g, q in tut if g >= 3]
        false = [q >= 2 for g, q in tut if g == 0]
        print("==", path, "(%d posts)  steps: tutorials caught %d/%d, invented on %d/%d no-step posts"
              % (len(rep), sum(has), len(has), sum(false), len(false)))
        for who, lst in acc.items():
            avg = {}
            for k in ("beats", "long", "steps", "tags", "recall", "speech", "banned", "meta_bad"):
                v = [x[k] for x in lst if x.get(k) is not None]
                avg[k] = sum(v) / len(v) if v else float("nan")
            print("  %-7s beats %5.1f  long %4.2f  steps %4.1f  tags %5.1f  recall %4.2f  speech %4.2f  banned %4.2f  meta_bad %4.2f"
                  % (who, avg["beats"], avg["long"], avg["steps"], avg["tags"], avg["recall"], avg["speech"], avg["banned"], avg["meta_bad"]))


if __name__ == "__main__":
    assert recall({"hit_stop"}, {"stop_hit"}) == 1.0 and recall({"a_b"}, {"c"}) == 0.0
    assert speech({"timeline": [{"audio": "halo semua apa kabar"}]}, "Halo semua, apa kabar hari ini") == 4 / 6
    main(sys.argv[1:])

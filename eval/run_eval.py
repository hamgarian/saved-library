"""Ask fresh Claude Code agents the eval questions through the saved-library MCP only, and grade the answers.

py -3.13 eval/run_eval.py [--only gd1,ed2] [--model sonnet] [--workers 3] [--out eval/results.json]

Each agent runs as `claude -p` with every built-in tool disallowed, so the MCP is its only way into the library.
Graded per question: cites at least `min_ids` of the expected posts (shortcode or reel:id), and contains one term
from every `all` group. Tracked: correct, tool calls, total tool-result characters.
"""
import argparse, concurrent.futures as cf, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BUILTIN = "Bash,Read,Write,Edit,Glob,Grep,WebFetch,WebSearch,NotebookEdit,Task,Agent,TodoWrite,Skill,PowerShell"
PROMPT = ("Answer this question about the saved library using only the saved-library MCP tools. "
          "Be concise, cite the item id(s) or link(s) you used, and say so if the library has no answer.\n\nQuestion: %s")


def ask(item, model):
    t = time.time()
    p = subprocess.run(["claude", "-p", PROMPT % item["q"], "--model", model, "--output-format", "stream-json", "--verbose",
                        "--allowedTools", "mcp__saved-library", "--disallowedTools", BUILTIN],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, cwd=os.path.expanduser("~"))
    calls, chars, answer = [], 0, ""
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        for c in msg.get("content") or [] if isinstance(msg.get("content"), list) else []:
            if c.get("type") == "tool_use":
                calls.append(c.get("name", "").replace("mcp__saved-library__", ""))
            elif c.get("type") == "tool_result":
                chars += len(json.dumps(c.get("content")))
        if ev.get("type") == "result":
            answer = ev.get("result") or ""
    return {"id": item["id"], "answer": answer, "calls": calls, "result_chars": chars, "secs": round(time.time() - t),
            "stderr": p.stderr[-300:] if not answer else ""}


def grade(item, r):
    a = r["answer"].lower()
    hit_ids = [i for i in item["ids"] if i.lower() in a]
    ok_ids = len(hit_ids) >= item.get("min_ids", len(item["ids"]) if len(item["ids"]) == 1 else 1)
    missing = [g for g in item.get("all", []) if not any(t.lower() in a for t in g)]
    return ok_ids and not missing, hit_ids, missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--questions", default=os.path.join(HERE, "library_eval.example.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "results.json"))
    a = ap.parse_args()
    items = json.load(open(a.questions, encoding="utf-8"))
    if a.only:
        items = [i for i in items if i["id"] in a.only.split(",")]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(lambda i: ask(i, a.model), items))
    rows, ok_n = [], 0
    for item, r in zip(items, results):
        ok, hit, missing = grade(item, r)
        ok_n += ok
        rows.append(dict(r, correct=ok, ids_found=hit, missing_terms=missing))
        print("%-4s %-5s calls %2d (%s) %6d chars %3ds %s" % (item["id"], "OK" if ok else "MISS", len(r["calls"]),
              ",".join(r["calls"])[:60], r["result_chars"], r["secs"], "" if ok else "missing %s ids %s" % (missing, hit)))
    calls = sorted(len(r["calls"]) for r in results)
    print("correct %d/%d | median calls %s" % (ok_n, len(items), calls[len(calls) // 2] if calls else None))
    json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()

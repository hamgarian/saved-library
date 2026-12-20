"""Seed a synthetic demo database so anyone can try saved-library without personal data.

Usage:
    saved-library-demo [--db PATH] [--vectors]
"""
from __future__ import annotations

import argparse
import json
import pathlib
from typing import Any

from . import config
from . import lib
from . import library_core as core
from . import tags as tagslib


def _sample_path() -> pathlib.Path:
    root = config._repo_root()
    if root is not None:
        cand = root / "examples" / "sample-items.json"
        if cand.is_file():
            return cand
    raise FileNotFoundError("examples/sample-items.json not found; pass --input PATH")


def load_demo(db_path: str | None = None, sample_file: str | None = None, build_vectors: bool = False) -> dict[str, Any]:
    """Populate a SQLite database with synthetic items, build FTS5 index, and optionally build embeddings."""
    if db_path:
        lib.DB = str(pathlib.Path(db_path).expanduser().resolve())
    path = pathlib.Path(sample_file).expanduser().resolve() if sample_file else _sample_path()
    payload = json.loads(path.read_text(encoding="utf-8"))

    db = core.connect()
    db.execute(
        """create table if not exists watch(
               pk text, pass text, state text default 'marked', media text, bytes int,
               model text, at text, error text, result text, primary key(pk, pass))"""
    )

    for col in payload.get("collections") or []:
        db.execute(
            "insert into collections(id, name) values(?,?) on conflict(id) do update set name=excluded.name",
            (str(col["id"]), col["name"]),
        )

    for it in payload.get("items") or []:
        db.execute(
            """insert into posts(
                   pk, code, url, user, type, caption, posted, duration, feed_pos, collections,
                   first_seen, status, analyzed_at, model, evidence, summary, kind, has_speech,
                   language, transcript, on_screen_text, useful_for, saved_at
               ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               on conflict(pk) do update set
                   caption=excluded.caption, summary=excluded.summary, transcript=excluded.transcript,
                   saved_at=excluded.saved_at, collections=excluded.collections""",
            (
                it["pk"],
                it["code"],
                it["url"],
                it["user"],
                it["type"],
                it.get("caption") or "",
                it.get("posted"),
                it.get("duration"),
                0,
                json.dumps(it.get("collections") or []),
                it.get("saved_at") or core.now(),
                "done",
                it.get("saved_at") or core.now(),
                "demo-seed",
                "video" if it["type"] in ("reel", "video") else "images",
                it.get("summary") or "",
                it.get("kind") or "other",
                int(bool(it.get("has_speech"))),
                it.get("language") or "en",
                it.get("transcript") or "",
                json.dumps([], ensure_ascii=False),
                it.get("useful_for") or "reference-only",
                it.get("saved_at"),
            ),
        )
        lib.reindex(db, it["pk"])
        watch = it.get("watch")
        if watch is not None:
            entry = dict(watch)
            entry["tags_raw"] = entry.get("tags") or {}
            db.execute(
                """insert into watch(pk, pass, state, model, at, result)
                   values(?, 'open', 'done', 'demo-seed', ?, ?)
                   on conflict(pk, pass) do update set result=excluded.result, state='done'""",
                (it["pk"], it.get("saved_at") or core.now(), json.dumps(entry, ensure_ascii=False)),
            )

    db.commit()
    vocab = tagslib.load_vocab_with_overrides()
    for row in db.execute("select pk, pass, result from watch where state='done'").fetchall():
        entry = json.loads(row["result"])
        entry["tags"] = tagslib.clean_tags(entry.get("tags_raw") or entry.get("tags") or {}, vocab)
        db.execute(
            "update watch set result=? where pk=? and pass=?",
            (json.dumps(entry, ensure_ascii=False), row["pk"], row["pass"]),
        )
    db.commit()

    indexed = core.build_index(db)

    if not db.execute("select 1 from notes limit 1").fetchone():
        for note in payload.get("notes") or []:
            core.add_note(note["item_id"], note["kind"], note["text"], note.get("artifact"), note.get("agent", "demo-seed"))
    for pilot in payload.get("pilots") or []:
        if not db.execute("select 1 from pilots where name=?", (pilot["name"],)).fetchone():
            db.execute(
                "insert into pilots(name, verdict, reason, items, skill, log, at) values(?,?,?,?,?,?,?)",
                (
                    pilot["name"],
                    pilot["verdict"],
                    pilot["reason"],
                    json.dumps(pilot["items"]),
                    pilot.get("skill"),
                    pilot.get("log"),
                    core.now(),
                ),
            )
    db.commit()

    embedded = 0
    if build_vectors:
        embedded = core.build_vectors(db)
    db.close()
    return {"db": lib._db_path(), "items": indexed, "embedded": embedded}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=None, help="Output SQLite DB path (default: SAVED_LIBRARY_DB or <data_dir>/library.db)")
    ap.add_argument("--input", default=None, help="Path to sample JSON file (default: examples/sample-items.json)")
    ap.add_argument("--vectors", action="store_true", help="Also build semantic embeddings (requires .[semantic])")
    args = ap.parse_args()
    out = load_demo(args.db, args.input, build_vectors=args.vectors)
    print(json.dumps(out, indent=2))
    print("Next steps:")
    print("  saved-library serve --port 8765     # open http://127.0.0.1:8765")
    print("  saved-library-mcp                   # start stdio MCP server")


if __name__ == "__main__":
    main()

from __future__ import annotations

import pathlib

from saved_library import config, lib, sources


def test_env_overrides(isolated_env, monkeypatch):
    assert config.db_path() == isolated_env["db"].resolve()
    assert config.cache_dir() == isolated_env["cache_dir"].resolve()
    assert config.media_dir() == isolated_env["media_dir"].resolve()
    monkeypatch.setenv("SAVED_LIBRARY_MONO_FONT", str(isolated_env["tmp"] / "missing.ttf"))
    assert config.find_mono_font() is None


def test_source_parsing_and_inference():
    assert sources.parse_item_id("reel:ABC123") == ("reel", "ABC123")
    assert sources.parse_item_id("youtube:xyz987654") == ("youtube", "xyz987654")
    assert sources.parse_item_id("BARE_CODE") == ("reel", "BARE_CODE")
    assert sources.youtube_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert sources.youtube_id("https://www.youtube.com/watch?v=abcDEF12345") == "abcDEF12345"
    assert sources.youtube_id("https://www.youtube.com/shorts/shortID123") == "shortID123"
    assert sources.source_from_url("https://www.instagram.com/reel/DEMO0001/") == "reel"
    assert sources.source_from_url("https://www.tiktok.com/@creator/video/12345") == "tiktok"
    assert sources.source_from_url("https://vimeo.com/123456") == "url"


def test_ingest_local_and_url(isolated_env):
    clip = isolated_env["tmp"] / "sample_clip.mp4"
    clip.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
    db = lib.connect()
    added_local = sources.ingest_local(db, [clip], creator="local_tester", caption="Local test clip")
    assert len(added_local) == 1
    assert added_local[0]["id"].startswith("video:")
    assert added_local[0]["type"] == "video"

    added_yt = sources.ingest_url(db, "https://www.youtube.com/watch?v=abcDEF12345", creator="yt_demo")
    assert added_yt["id"] == "youtube:abcDEF12345"
    assert added_yt["source"] == "youtube"
    row = db.execute("select state from watch where pk=?", (added_yt["pk"],)).fetchone()
    assert row[0] == "marked"
    db.close()

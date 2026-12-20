"""Pluggable media source registry and local/URL ingestion helpers.

Item IDs use the `<source>:<source_id>` scheme (e.g. `reel:DEMO0001`, `youtube:dQw4w9WgXcQ`,
`video:a1b2c3d4e5f6`, `url:9f8e7d6c5b4a`). Existing Instagram-only SQLite databases continue
to work unchanged because rows without an explicit source prefix resolve to `reel`.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import mimetypes
import os
import pathlib
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass(frozen=True)
class MediaSource:
    name: str
    description: str
    requires_download: bool = True


_SOURCES: dict[str, MediaSource] = {}


def register_source(name: str, description: str, requires_download: bool = True) -> MediaSource:
    src = MediaSource(name=name, description=description, requires_download=requires_download)
    _SOURCES[name] = src
    return src


def list_sources() -> dict[str, str]:
    return {k: v.description for k, v in _SOURCES.items()}


register_source("reel", "Instagram saved post (reel, photo, or carousel)")
register_source("youtube", "YouTube video or Short (ingested via URL / yt-dlp)")
register_source("tiktok", "TikTok video (ingested via URL / yt-dlp)")
register_source("video", "Local video or image file on disk", requires_download=False)
register_source("url", "Generic yt-dlp-compatible media URL")


def parse_item_id(item_id: str) -> tuple[str, str]:
    """Split '<source>:<source_id>' into (source, source_id). Bare codes default to 'reel'."""
    src, sep, sid = (item_id or "").partition(":")
    if not sep:
        return "reel", src
    return src.strip().lower() or "reel", sid.strip()


def item_id_for(source: str, source_id: str) -> str:
    return f"{source}:{source_id}"


def source_from_url(url: str | None) -> str:
    if not url:
        return "reel"
    low = url.lower()
    if low.startswith("file://") or (len(url) >= 2 and url[1] == ":" and ("\\" in url or "/" in url)):
        return "video"
    host = (urlparse(url).hostname or "").lower()
    if "instagram.com" in host:
        return "reel"
    if "youtube.com" in host or "youtu.be" in host:
        return "youtube"
    if "tiktok.com" in host:
        return "tiktok"
    return "url"


def source_from_row(row: Any) -> str:
    """Infer item source from a `posts` row while staying compatible with legacy DBs."""
    keys = row.keys() if hasattr(row, "keys") else ()
    code = str(row["code"] or "") if "code" in keys else ""
    if ":" in code:
        return parse_item_id(code)[0]
    url = row["url"] if "url" in keys else None
    pk = str(row["pk"] or "") if "pk" in keys else ""
    for prefix in _SOURCES:
        if pk.startswith(prefix + ":"):
            return prefix
    return source_from_url(url)


def source_page_url(source: str, source_id: str, url: str | None = None, post_type: str = "reel") -> str | None:
    if url:
        return url
    if source == "reel":
        kind = "reel" if post_type in ("reel", "video") else "p"
        return f"https://www.instagram.com/{kind}/{source_id}/"
    if source == "youtube":
        return f"https://www.youtube.com/watch?v={source_id}"
    return None


def youtube_id(url: str) -> str | None:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if "youtu.be" in host:
        vid = u.path.strip("/").split("/")[0]
        return vid if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid) else None
    if "youtube.com" in host:
        q = parse_qs(u.query)
        if q.get("v"):
            return q["v"][0]
        m = re.match(r"^/(?:shorts|embed|live)/([A-Za-z0-9_-]{6,20})", u.path)
        if m:
            return m.group(1)
    return None


def probe_duration(path: str | os.PathLike[str]) -> float | None:
    """Read media duration in seconds using ffprobe when available."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe, "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(path),
            ],
            capture_output=True, text=True, timeout=15,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return round(float(proc.stdout.strip()), 2)
    except Exception:
        pass
    return None


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def ingest_local(
    db: Any,
    paths: list[str | os.PathLike[str]],
    creator: str = "local",
    caption: str = "",
    collections: list[str] | None = None,
) -> list[dict[str, str]]:
    """Register local video/image files in `posts` and mark them `fetched` in `watch`.

    Files are referenced in place (never copied or uploaded until analysis runs).
    """
    added: list[dict[str, str]] = []
    cols_json = json.dumps(collections or [])
    for raw in paths:
        p = pathlib.Path(raw).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"media file not found: {p}")
        ext = p.suffix.lower()
        if ext in VIDEO_EXTS:
            typ = "video"
        elif ext in IMAGE_EXTS:
            typ = "photo"
        else:
            mime, _ = mimetypes.guess_type(str(p))
            if mime and mime.startswith("video/"):
                typ = "video"
            elif mime and mime.startswith("image/"):
                typ = "photo"
            else:
                raise ValueError(f"unsupported media type for {p.name}")
        digest = hashlib.sha1(f"{p}|{p.stat().st_size}".encode("utf-8")).hexdigest()[:12]
        pk = f"video:{digest}"
        dur = probe_duration(p) if typ == "video" else None
        db.execute(
            """insert into posts(pk, code, url, user, type, caption, feed_pos, collections, first_seen, status, duration)
               values(?, ?, ?, ?, ?, ?, 0, ?, ?, 'new', ?)
               on conflict(pk) do update set url=excluded.url, caption=coalesce(nullif(excluded.caption,''), posts.caption),
               duration=coalesce(excluded.duration, posts.duration)""",
            (pk, digest, p.as_uri(), creator, typ, caption or p.stem, cols_json, _utc_now(), dur),
        )
        db.execute(
            """create table if not exists watch(
                   pk text, pass text, state text default 'marked', media text, bytes int,
                   model text, at text, error text, result text, primary key(pk, pass))"""
        )
        db.execute(
            """insert into watch(pk, pass, state, media, bytes)
               values(?, 'open', 'fetched', ?, ?)
               on conflict(pk, pass) do update set media=excluded.media, bytes=excluded.bytes,
               state=case when watch.state='done' then 'done' else 'fetched' end""",
            (pk, str(p), p.stat().st_size),
        )
        added.append({"id": f"video:{digest}", "pk": pk, "path": str(p), "type": typ})
    db.commit()
    return added


def ingest_url(
    db: Any,
    url: str,
    creator: str = "",
    caption: str = "",
    collections: list[str] | None = None,
) -> dict[str, str]:
    """Register a remote URL (YouTube, TikTok, Instagram, or generic yt-dlp URL) for later fetch & analysis."""
    url = url.strip()
    if not url.startswith(("https://", "http://")):
        raise ValueError("URL must start with https:// or http://")
    src = source_from_url(url)
    if src == "youtube" and (vid := youtube_id(url)):
        code = vid
        pk = f"youtube:{vid}"
    elif src == "reel":
        m = re.search(r"/(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)", urlparse(url).path)
        code = m.group(1) if m else hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        pk = f"reel:{code}"
    else:
        code = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        pk = f"{src}:{code}"
    db.execute(
        """insert into posts(pk, code, url, user, type, caption, feed_pos, collections, first_seen, status)
           values(?, ?, ?, ?, ?, ?, 0, ?, ?, 'new')
           on conflict(pk) do update set url=excluded.url,
           user=coalesce(nullif(excluded.user,''), posts.user),
           caption=coalesce(nullif(excluded.caption,''), posts.caption)""",
        (pk, code, url, creator or src, "video" if src != "reel" else "reel", caption, json.dumps(collections or []), _utc_now()),
    )
    db.execute(
        """create table if not exists watch(
               pk text, pass text, state text default 'marked', media text, bytes int,
               model text, at text, error text, result text, primary key(pk, pass))"""
    )
    db.execute("insert or ignore into watch(pk, pass, state) values(?, 'open', 'marked')", (pk,))
    db.commit()
    return {"id": f"{src}:{code}", "pk": pk, "source": src, "url": url}

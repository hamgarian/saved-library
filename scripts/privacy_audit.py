"""Automated privacy and secret scanner for saved-library (safe to run locally and in CI).

Usage:
    python scripts/privacy_audit.py [--denylist .privacy-denylist.txt]
    git log --all -p | python scripts/privacy_audit.py --stdin
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv", "venv", "dist", "build"}
FORBIDDEN_EXTS = {".db", ".sqlite", ".sqlite3", ".token", ".bin", ".mp4", ".mov", ".mkv", ".webm", ".wav", ".mp3", ".m4a", ".pyc"}
FORBIDDEN_NAMES = {
    "saved-library.installed.user.js",
    "sync-run.js",
    "collections.json",
    "qwen_asr_cache.json",
    "qwen_hear_cache.json",
    ".env",
    ".privacy-denylist.txt",
}
FORBIDDEN_PREFIXES = ("qwen_pilot", "qwen38_pilot", "chat-export-", "results_", "self_ab_")

# Generic leak patterns (safe to store in a public repo without embedding any real personal values)
REGEX_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("openai_or_sk_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("github_pat", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("windows_user_path", re.compile(r"(?i)[A-Z]:\\Users\\[A-Za-z0-9._-]+")),
    ("unix_home_path", re.compile(r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9._-]+/")),
    ("hardcoded_drive_project", re.compile(r"(?i)\b[D-Z]:\\research-and-development\b")),
    ("email_address", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(?:com|org|net|edu|id|io|dev|ai)\b")),
]

# Allowed placeholder strings (e.g. RFC 2606 example domains or gitignored pattern docs)
ALLOW_SUBSTRINGS = (
    "example.com",
    "noreply@github.com",
    "user@host",
    "your-name",
    "localhost",
    "127.0.0.1",
)

SELF_PATH = pathlib.Path(__file__).resolve()


def _load_denylist(path: pathlib.Path | None) -> list[str]:
    if not path or not path.is_file():
        return []
    out: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(line.lower())
    return out


def _scan_text(label: str, text: str, denylist: list[str]) -> list[str]:
    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if any(a in low for a in ALLOW_SUBSTRINGS):
            continue
        for rule_name, rx in REGEX_RULES:
            m = rx.search(line)
            if m:
                findings.append(f"{label}:{lineno}: [{rule_name}] {m.group(0)[:60]}")
        for term in denylist:
            if term in low:
                findings.append(f"{label}:{lineno}: [denylist] matched term of length {len(term)}")
    return findings


def scan_repo(root: pathlib.Path = ROOT, denylist: list[str] | None = None) -> list[str]:
    denylist = denylist or []
    findings: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if p.resolve() == SELF_PATH or rel.as_posix() == "tests/test_privacy_scan.py":
            continue
        if p.name in FORBIDDEN_NAMES or p.name.startswith(FORBIDDEN_PREFIXES):
            findings.append(f"{rel.as_posix()}: [forbidden_filename]")
            continue
        if p.suffix.lower() in FORBIDDEN_EXTS:
            # Explicit allowlist for the synthetic public demo video only
            if rel.as_posix() == "assets/demo.mp4":
                continue
            findings.append(f"{rel.as_posix()}: [forbidden_extension] {p.suffix}")
            continue
        if rel.parts[:1] == ("assets",) and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
            continue
        if p.stat().st_size > 2_000_000:
            continue
        raw = p.read_bytes()
        if b"\x00" in raw:
            findings.append(f"{rel.as_posix()}: [null_bytes_detected]")
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            findings.append(f"{rel.as_posix()}: [invalid_utf8]")
            continue
        findings.extend(_scan_text(rel.as_posix(), text, denylist))
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--denylist", default=None, help="Optional local gitignored deny-list (one substring per line)")
    ap.add_argument("--stdin", action="store_true", help="Scan text piped on stdin (e.g. git log -p)")
    args = ap.parse_args()

    dl_path = pathlib.Path(args.denylist) if args.denylist else (pathlib.Path(args.root) / ".privacy-denylist.txt")
    denylist = _load_denylist(dl_path)

    if args.stdin:
        text = sys.stdin.read()
        findings = _scan_text("<stdin>", text, denylist)
    else:
        findings = scan_repo(pathlib.Path(args.root).resolve(), denylist)

    if findings:
        print(f"PRIVACY AUDIT FAILED: {len(findings)} finding(s)")
        for f in findings:
            print("  " + f)
        return 1
    print("privacy audit ok: 0 findings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_repo_passes_privacy_audit():
    spec = importlib.util.spec_from_file_location("privacy_audit", ROOT / "scripts" / "privacy_audit.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    findings = mod.scan_repo(ROOT)
    assert findings == [], f"Privacy audit findings:\n" + "\n".join(findings)

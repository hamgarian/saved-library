from __future__ import annotations

import json
import socket
import threading
import time
import urllib.error
import urllib.request

from saved_library import lib


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_http_dashboard_api_and_sync_auth(demo_db, monkeypatch):
    port = _free_port()
    monkeypatch.setenv("SAVED_LIBRARY_SYNC_TOKEN", "test-secret-token")

    # Spin up Handler using cmd_serve in a daemon thread
    import argparse

    args = argparse.Namespace(port=port, total=0, downloads=str(demo_db.parent))
    # Patch background loops so test stays fast and offline
    monkeypatch.setattr(lib, "pipeline_loop", lambda: None)
    monkeypatch.setattr(lib, "thumb_loop", lambda: None)

    t = threading.Thread(target=lib.cmd_serve, args=(args,), daemon=True)
    t.start()

    base = f"http://127.0.0.1:{port}"
    for _ in range(40):
        try:
            with urllib.request.urlopen(f"{base}/", timeout=2) as r:
                assert r.status == 200
                html = r.read().decode("utf-8")
                assert "Saved Library" in html
                break
        except Exception:
            time.sleep(0.1)
    else:
        raise AssertionError("HTTP server did not start in time")

    with urllib.request.urlopen(f"{base}/activity", timeout=5) as r:
        assert r.status == 200
        assert "Agent activity" in r.read().decode("utf-8")

    with urllib.request.urlopen(f"{base}/api/v1/library_overview", timeout=5) as r:
        ov = json.loads(r.read().decode("utf-8"))
        assert ov["server"]["items"] == 15

    with urllib.request.urlopen(f"{base}/api/v1/search?query=hit", timeout=5) as r:
        sr = json.loads(r.read().decode("utf-8"))
        assert any(it["id"] in ("reel:DEMO0001", "reel:DEMO0002") for it in sr["results"])

    # Write tool rejected on GET
    try:
        urllib.request.urlopen(f"{base}/api/v1/add_note", timeout=5)
        raise AssertionError("Expected 405 for GET write tool")
    except urllib.error.HTTPError as e:
        assert e.code == 405

    # /api/sync rejects missing/bad token
    req_bad = urllib.request.Request(
        f"{base}/api/sync",
        data=json.dumps({"items": []}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Sync-Token": "wrong"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req_bad, timeout=5)
        raise AssertionError("Expected 403 for bad sync token")
    except urllib.error.HTTPError as e:
        assert e.code == 403

    # /api/sync accepts valid token
    req_ok = urllib.request.Request(
        f"{base}/api/sync",
        data=json.dumps({"items": [{"pk": "900000000000000099", "code": "SYNC9999", "user": "demo", "type": "reel"}]}).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Sync-Token": "test-secret-token"},
        method="POST",
    )
    with urllib.request.urlopen(req_ok, timeout=5) as r:
        body = json.loads(r.read().decode("utf-8"))
        assert body["added"] == ["SYNC9999"]

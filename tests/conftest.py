from __future__ import annotations

import pathlib

import pytest

from saved_library import demo, lib


@pytest.fixture()
def isolated_env(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    cache_dir = tmp_path / "cache"
    media_dir = tmp_path / "media-work"
    db_file = data_dir / "library.db"
    monkeypatch.setenv("SAVED_LIBRARY_DATA_DIR", str(data_dir))
    monkeypatch.setenv("SAVED_LIBRARY_DB", str(db_file))
    monkeypatch.setenv("SAVED_LIBRARY_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("SAVED_LIBRARY_MEDIA_DIR", str(media_dir))
    monkeypatch.setattr(lib, "DB", None)
    return {"tmp": tmp_path, "data_dir": data_dir, "cache_dir": cache_dir, "media_dir": media_dir, "db": db_file}


@pytest.fixture()
def demo_db(isolated_env):
    info = demo.load_demo(str(isolated_env["db"]), build_vectors=False)
    assert info["items"] == 15
    return isolated_env["db"]

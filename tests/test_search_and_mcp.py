from __future__ import annotations

import pytest

from saved_library import library_core as core
from saved_library import library_mcp


def test_mcp_tool_surface():
    tools = library_mcp.mcp._tool_manager.list_tools()
    names = {t.name for t in tools}
    expected = {
        "library_overview",
        "search",
        "get_item",
        "browse_tags",
        "similar",
        "technique_material",
        "creator",
        "view_reel",
        "notes",
        "add_note",
        "edit_tags",
        "edit_vocabulary",
        "undo",
        "record_verdict",
        "log_task",
    }
    assert names == expected
    by_name = {t.name: t for t in tools}
    assert by_name["search"].annotations.read_only_hint is True
    assert by_name["add_note"].annotations.read_only_hint is False


def test_overview_search_and_folding(demo_db):
    ov = core.library_overview()
    assert ov["server"]["items"] == 15
    assert ov["server"]["thin_items"] == 1
    assert ov["server"]["sources"]["youtube"]["items"] == 1
    assert ov["server"]["sources"]["video"]["items"] == 1
    assert "fence" in ov

    # Near-duplicates DEMO0001 and DEMO0002 fold into one result
    res = core.search("hit stop", craft_only=True, detail="matches")
    assert len(res["results"]) == 1
    top = res["results"][0]
    assert {top["id"], *top["near_duplicates"]} == {"reel:DEMO0001", "reel:DEMO0002"}
    assert res["server"]["coverage"]["verdict"] == "found"

    # craft_only drops meme & self_improvement
    all_meme = core.search("cat refactor", craft_only=False)
    craft_meme = core.search("cat refactor", craft_only=True)
    assert any(r["id"] == "reel:DEMO0013" for r in all_meme["results"])
    assert not any(r["id"] == "reel:DEMO0013" for r in craft_meme["results"])

    # Multilingual Indonesian item searchable
    id_hit = core.search("match cut mulus")
    assert any(r["id"] == "reel:DEMO0005" for r in id_hit["results"])

    # Source filter
    yt_hit = core.search("mcp", source="youtube")
    assert [r["id"] for r in yt_hit["results"]] == ["youtube:DEMO0011"]


def test_item_tags_material_notes_undo_and_verdict(demo_db):
    item = core.get_item("reel:DEMO0001", sections=["summary", "steps", "timeline"])
    assert item["server"]["id"] == "reel:DEMO0001"
    assert len(item["post_data"]["timeline"]) == 3
    assert "fence" in item

    tags_out = core.browse_tags(type="editing", prefix="kinetic")
    assert any(t["tag"] == "kinetic_typography" for t in tags_out["server"]["tags"])

    mat = core.technique_material("melee hit stop", limit=3)
    assert mat["items"] and mat["items"][0]["id"] in ("reel:DEMO0001", "reel:DEMO0002")

    cr = core.creator("demo_shaderbox")
    assert cr["server"]["items"] == 3  # DEMO0004, DEMO0008, and thin item DEMO0015

    note = core.add_note("reel:DEMO0003", "tried", "Used 15/85 easing on title cards.", artifact="demo://card")
    assert note["server"]["note_id"] >= 1
    feed = core.activity(item_id="reel:DEMO0003")
    assert any(e["text"].startswith("Used 15/85") for e in feed["server"]["activity"])

    edited = core.edit_tags("reel:DEMO0003", add=[{"type": "technique", "tag": "custom_easing"}], reason="unit test")
    cid = edited["server"]["change_ids"][0]
    assert "custom_easing" in core.get_item("reel:DEMO0003")["server"]["tags"]["technique"]
    assert core.undo(cid)["server"]["undone"] is True
    assert "custom_easing" not in core.get_item("reel:DEMO0003")["server"]["tags"].get("technique", [])

    v = core.record_verdict("test-pilot", "kept", "crisp motion", ["reel:DEMO0003"])
    assert v["server"]["verdict"] == "kept"

    lt = core.log_task("title card test", 2, verdict="kept", corrections=0, lesson="check easing first")
    assert lt["server"]["trend"]["total"] == 1


def test_view_reel_missing_ffmpeg_gives_clear_error(demo_db, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _name: None)
    with pytest.raises(RuntimeError, match="ffmpeg"):
        core.view_reel("reel:DEMO0001")

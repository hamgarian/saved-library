from __future__ import annotations

from saved_library import config, lib, tags


def test_lib_selftest_passes(isolated_env):
    lib.cmd_selftest(None)


def test_vocab_file_loads_and_cleans():
    vp = config.vocab_path()
    assert vp.is_file()
    vocab = tags.load_vocab(vp.read_text(encoding="utf-8"))
    assert len(vocab[0]) > 50
    cleaned = tags.clean_tags(
        {
            "technique": [{"tag": "cut", "confidence": "high"}],
            "tool": ["Adobe After Effects", "smartphone"],
            "editing": ["animated_captions"],
        },
        vocab,
    )
    by_type = {t: {x["tag"] for x in lst} for t, lst in cleaned.items() if lst}
    assert "hard_cut" in by_type["editing"]
    assert "kinetic_typography" in by_type["editing"]
    assert "text_overlay" in by_type["editing"]  # implied parent
    assert "after_effects" in by_type["tool"]
    assert "smartphone" in by_type["subject"]  # hardware demoted from tool -> subject

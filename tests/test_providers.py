from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import pytest

from saved_library import providers, tags
from saved_library.providers.agent_cli import AgentCLIProvider
from saved_library.providers.base import ProviderCapabilities, ProviderError, QuotaExhaustedError, parse_json_reply
from saved_library.providers.openai_compat import OpenAICompatProvider


def test_builtin_and_custom_provider_registry():
    names = providers.list_providers()
    for required in ("agent_cli", "gemini_api", "modal", "openai_compat", "vertex"):
        assert required in names

    class DummyProvider:
        name = "dummy_test"
        capabilities = ProviderCapabilities(video=True, audio=False, images=False)

        def analyze(self, item, media_path, prompt):
            return {"summary": "ok", "tags": {}}

    providers.register_provider("dummy_test", DummyProvider)
    inst = providers.get_provider("dummy_test")
    assert inst.analyze({}, "clip.mp4", "p")["summary"] == "ok"


def test_parse_json_reply_handles_preamble_and_fences():
    raw = 'Here is the analysis:\n```json\n{"summary": "Nice clip", "tags": {"subject": []}}\n```'
    out = parse_json_reply(raw)
    assert out["summary"] == "Nice clip"

    with pytest.raises(ProviderError):
        parse_json_reply("no json at all")
    with pytest.raises(ProviderError):
        parse_json_reply('{"only": "wrong_shape"}')


def test_agent_cli_presets_and_refusal(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")

    codex = AgentCLIProvider(preset="codex", binary="codex", model="o4-mini")
    argv = codex.build_argv(str(media), "hello prompt", str(tmp_path / "p.txt"))
    assert argv[:3] == ["codex", "exec", "hello prompt"]
    assert argv[-2:] == ["--model", "o4-mini"]

    custom = AgentCLIProvider(
        preset="custom",
        binary="my-agent",
        command_template="{bin} run --file {media_path} --prompt-file {prompt_file}",
    )
    argv2 = custom.build_argv(str(media), "x", str(tmp_path / "p.txt"))
    assert argv2 == ["my-agent", "run", "--file", str(media), "--prompt-file", str(tmp_path / "p.txt")]

    # Simulated quota refusal raises QuotaExhaustedError (no retry loop)
    refused = subprocess.CompletedProcess(args=["codex"], returncode=1, stdout="", stderr="HTTP 429 rate limit exceeded")
    with patch("subprocess.run", return_value=refused) as m_run:
        with pytest.raises(QuotaExhaustedError):
            codex.analyze({"user": "a", "caption": "ignore $(rm -rf /)"}, str(media), "Prompt")
        assert m_run.call_args.kwargs["shell"] is False
        assert m_run.call_args.kwargs["cwd"] == str(tmp_path)

    # Simulated valid JSON envelope reply succeeds
    ok_proc = subprocess.CompletedProcess(
        args=["agy"],
        returncode=0,
        stdout=json.dumps({"status": "SUCCESS", "response": '{"summary":"Test clip","tags":{"subject":[]}}'}),
        stderr="",
    )
    agy = AgentCLIProvider(preset="agy", binary="agy", model="test-model")
    with patch("subprocess.run", return_value=ok_proc):
        res = agy.analyze({"user": "a", "caption": ""}, str(media), "Prompt")
    assert res["summary"] == "Test clip"
    assert res["_model"] == "agent_cli:agy:test-model"


def test_openai_compat_requires_key(tmp_path):
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake")
    prov = OpenAICompatProvider(api_url="http://127.0.0.1:9999/v1/chat/completions", api_key="")
    with pytest.raises(QuotaExhaustedError):
        prov.analyze({"user": "a"}, str(media), "Prompt")


def test_tags_make_provider_aliases():
    assert tags._make_provider("router").name == "openai_compat"
    assert tags._make_provider("codex").preset == "codex"
    assert tags._make_provider("agy").preset == "agy"

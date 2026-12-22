import json

import httpx
import pytest

from evalforge.providers import CachedProvider, FunctionProvider, OllamaProvider, make_provider


def ollama_with(handler):
    return OllamaProvider(model="llama3.2:3b", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_ollama_sends_chat_request_and_parses_reply():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "hi"}, "eval_count": 7})

    out = ollama_with(handler).complete([{"role": "user", "content": "q"}], temperature=0.0)
    assert out.text == "hi" and out.output_tokens == 7
    assert seen["url"].endswith("/api/chat")
    assert seen["body"]["stream"] is False
    assert seen["body"]["options"] == {"temperature": 0.0, "seed": 7}


def test_ollama_missing_model_gives_pull_hint():
    p = ollama_with(lambda r: httpx.Response(404, json={"error": "model not found"}))
    with pytest.raises(RuntimeError, match="ollama pull llama3.2:3b"):
        p.complete([{"role": "user", "content": "q"}])


def test_ollama_unreachable_gives_serve_hint():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(RuntimeError, match="ollama serve"):
        ollama_with(handler).complete([{"role": "user", "content": "q"}])


def test_cache_avoids_second_call_and_persists(tmp_path):
    calls = []

    def fn(msgs):
        calls.append(1)
        return "answer"

    path = tmp_path / "cache.json"
    p = CachedProvider(FunctionProvider(fn, name="f"), path)
    msgs = [{"role": "user", "content": "q"}]
    assert p.complete(msgs).cached is False
    assert p.complete(msgs).cached is True
    assert len(calls) == 1
    reloaded = CachedProvider(FunctionProvider(fn, name="f"), path)
    assert reloaded.complete(msgs).text == "answer" and len(calls) == 1


def test_cache_key_includes_model_name(tmp_path):
    path = tmp_path / "cache.json"
    CachedProvider(FunctionProvider(lambda m: "a", name="m1"), path).complete([{"role": "user", "content": "q"}])
    out = CachedProvider(FunctionProvider(lambda m: "b", name="m2"), path).complete([{"role": "user", "content": "q"}])
    assert out.text == "b"


def test_make_provider():
    assert make_provider("ollama:qwen2.5:7b").name == "ollama:qwen2.5:7b"
    with pytest.raises(ValueError):
        make_provider("openai:gpt-4o")

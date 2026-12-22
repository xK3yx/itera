import httpx
import pytest

from app.config import get_settings
from app.pathways import service

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("wanted, pulled, expected", [
    ("qwen2.5:7b", ["qwen2.5:7b"], True),
    ("qwen2.5:7b", ["qwen3-vl:4b"], False),
    ("qwen2.5:7b", [], False),
    ("llama3", ["llama3:latest"], True),
])
async def test_ollama_counts_only_when_it_has_the_model(monkeypatch, wanted, pulled, expected):
    settings = get_settings()
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "ollama_model", wanted)
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"models": [{"name": n} for n in pulled]}))
    client = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, "AsyncClient", lambda **kw: client(transport=transport, **kw))
    assert await service.llm_available() is expected

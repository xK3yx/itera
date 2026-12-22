"""The second Groq model, and what the learner is told when both have used up their day."""
import json
from functools import partial
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.config import Settings
from app.services import llm_client, llm_tracker
from app.services.llm_client import DailyLimitError

pytestmark = pytest.mark.asyncio

MAIN, SECOND = "openai/gpt-oss-120b", "openai/gpt-oss-20b"
USED_UP = "The free AI limit for today is used up. Course pathways, recall and review still work."
MESSAGES = [{"role": "user", "content": "hello"}]


def _limit(window: str) -> httpx.Response:
    """Groq's 429, as it words it."""
    message = f"Rate limit reached for model `m` in organization `o` on requests {window}: Limit 100, Used 100."
    return httpx.Response(429, headers={"retry-after-ms": "1"}, json={"error": {"message": message}})


class Groq:
    """Fake api.groq.com: each model answers with its next reply, the last one for good."""

    def __init__(self):
        self.asked, self.replies = [], {MAIN: ["ok"], SECOND: ["ok"]}

    def handle(self, request):
        body = json.loads(request.content)
        model = body["model"]
        self.asked.append(model)
        replies = self.replies[model]
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if reply == "day":
            return _limit("per day (RPD)")
        if reply == "minute":
            return _limit("per minute (RPM)")
        if body.get("stream"):
            chunk = {"id": "1", "object": "chat.completion.chunk", "created": 0, "model": model,
                     "choices": [{"index": 0, "delta": {"content": model}}]}
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")
        return httpx.Response(200, json={
            "id": "1", "object": "chat.completion", "created": 0, "model": model,
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": model}}]})


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def groq(monkeypatch):
    fake, clock = Groq(), Clock()
    settings = Settings(_env_file=None, secret_key="x", jwt_secret_key="y", database_url="sqlite://",
                        groq_api_key="test-key")
    monkeypatch.setattr(llm_client, "get_settings", lambda: settings)
    monkeypatch.setattr(llm_tracker, "get_settings", lambda: settings)
    monkeypatch.setattr(llm_client, "DefaultAsyncHttpxClient",
                        partial(openai.DefaultAsyncHttpxClient, transport=httpx.MockTransport(fake.handle)))
    # Only this module's clock: the event loop reads time.monotonic too, and would never wake from a retry's wait.
    monkeypatch.setattr(llm_client, "time", SimpleNamespace(monotonic=clock))

    async def no_ollama(*args):
        raise ConnectionError("no Ollama here")

    async def no_ollama_stream(*args):
        raise ConnectionError("no Ollama here")
        yield

    monkeypatch.setitem(llm_tracker._PROVIDER_CALLS, "ollama", no_ollama)
    monkeypatch.setitem(llm_tracker._PROVIDER_STREAMS, "ollama", no_ollama_stream)
    llm_client.used_up.clear()
    fake.clock = clock
    yield fake
    llm_client.used_up.clear()


async def _call():
    return await llm_tracker.tracked_llm_call(MESSAGES, call_type="pathway_outline")


async def _stream():
    return "".join([text async for text in llm_tracker.tracked_llm_stream(MESSAGES, call_type="guide")])


def test_the_second_model_is_configurable():
    fields = {"_env_file": None, "secret_key": "x", "jwt_secret_key": "y", "database_url": "sqlite://"}
    assert Settings(**fields).groq_fallback_model == SECOND


async def test_a_daily_limit_moves_to_the_second_model_at_once(groq):
    groq.replies[MAIN] = ["day", "ok"]
    result = await _call()
    assert (result["content"], result["model"]) == (SECOND, SECOND)
    assert groq.asked == [MAIN, SECOND]  # no retry of the used-up one

    groq.asked.clear()
    groq.clock.now += 14 * 60
    await _call()
    assert groq.asked == [SECOND]  # remembered

    groq.asked.clear()
    groq.clock.now += 2 * 60
    assert (await _call())["model"] == MAIN


async def test_a_per_minute_limit_is_retried_on_the_same_model(groq):
    groq.replies[MAIN] = ["minute", "minute", "ok"]
    assert (await _call())["model"] == MAIN
    assert groq.asked == [MAIN] * 3


async def test_with_both_used_up_the_call_says_so_and_stops_asking(groq):
    groq.replies = {MAIN: ["day"], SECOND: ["day"]}
    for _ in range(2):
        with pytest.raises(DailyLimitError) as raised:
            await llm_tracker.tracked_llm_call_with_json_retry(MESSAGES, call_type="pathway_outline")
        assert str(raised.value) == USED_UP
    assert groq.asked == [MAIN, SECOND]


async def test_a_stream_uses_the_second_model_too(groq):
    groq.replies[MAIN] = ["day"]
    assert await _stream() == SECOND
    assert groq.asked == [MAIN, SECOND]


async def test_a_stream_with_both_used_up_says_so(groq):
    groq.replies = {MAIN: ["day"], SECOND: ["day"]}
    with pytest.raises(DailyLimitError):
        await _stream()
    assert groq.asked == [MAIN, SECOND]

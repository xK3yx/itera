"""
Tracked LLM call wrapper.
Every LLM call goes through tracked_llm_call() — logs to DB + console,
detects hallucinations, records latency/tokens/provider.
"""
import re
import time
import uuid
import logging
from typing import AsyncIterator, Optional

from app.services.llm_client import (DailyLimitError, extract_and_parse_json, groq_client, groq_kwargs,
                                     is_daily_limit, open_models, rest)
from app.config import get_settings

logger = logging.getLogger(__name__)


# ---------- Hallucination detection ----------

def detect_hallucinations(response: str, call_type: str) -> list:
    """Return a list of flagged issues found in the LLM response."""
    flags = []
    if not response:
        return flags

    response_lower = response.lower()

    # Hallucinated URLs — LLM-generated URLs are almost always fabricated
    urls = re.findall(r'https?://[^\s\'">\)]+', response)
    for url in urls:
        if call_type in ("roadmap_structure", "topic_generation", "kb_generation"):
            flags.append({
                "type": "hallucinated_url",
                "value": url,
                "severity": "high",
                "note": "LLM generated a URL — these are almost always fake",
            })

    # Future year references
    future_years = re.findall(r'20(?:2[8-9]|[3-9]\d)', response)
    for year in set(future_years):
        flags.append({
            "type": "hallucinated_future_date",
            "value": year,
            "severity": "medium",
            "note": f"References future year {year}",
        })

    # Factual errors about well-known technologies
    wrong_patterns = [
        (r"python\s+is\s+a\s+compiled", "Python incorrectly described as compiled"),
        (r"javascript\s+is\s+(?:a\s+)?strongly\s+typed", "JavaScript incorrectly described as strongly typed"),
        (r"html\s+is\s+a\s+programming\s+language", "HTML incorrectly described as a programming language"),
    ]
    for pattern, note in wrong_patterns:
        m = re.search(pattern, response_lower)
        if m:
            flags.append({
                "type": "factual_error",
                "value": m.group(),
                "severity": "high",
                "note": note,
            })

    # Truncated JSON
    if call_type in ("roadmap_structure", "topic_generation", "kb_generation"):
        open_braces = response.count('{') - response.count('}')
        open_brackets = response.count('[') - response.count(']')
        if open_braces > 0 or open_brackets > 0:
            flags.append({
                "type": "truncated_json",
                "value": f"Unclosed: {open_braces} braces, {open_brackets} brackets",
                "severity": "medium",
                "note": "LLM output was truncated — JSON repair was needed",
            })

    return flags


# ---------- Internal LLM call helpers ----------

# Calls where a quick look isn't enough: a mistake in a learner's words has to be found.
REASONING_EFFORT = {"recall_feedback": "medium"}


async def _call_ollama(messages: list, temperature: float, max_tokens: int, **_) -> tuple[str, str, str]:
    """Returns (raw_response, model_used, provider)."""
    from openai import AsyncOpenAI
    s = get_settings()
    client = AsyncOpenAI(base_url=f"{s.ollama_base_url}/v1", api_key="ollama")
    resp = await client.chat.completions.create(
        model=s.ollama_model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content.strip(), s.ollama_model, "ollama"


async def _call_groq(messages: list, temperature: float, max_tokens: int,
                     effort: str = "low") -> tuple[str, str, str]:
    """Returns (raw_response, model_used, provider)."""
    s = get_settings()
    if not s.groq_api_key:
        raise RuntimeError("Ollama is unreachable and GROQ_API_KEY is not configured")
    client = groq_client()
    for model in open_models():
        try:
            resp = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                **groq_kwargs(model, max_tokens, effort),
            )
        except Exception as err:
            if not is_daily_limit(err):
                raise
            rest(model)
        else:
            return (resp.choices[0].message.content or "").strip(), model, "groq"
    raise DailyLimitError()


_PROVIDER_CALLS = {"ollama": _call_ollama, "groq": _call_groq}


async def _call_providers(messages: list, temperature: float, max_tokens: int,
                          call_type: str = "") -> tuple[str, str, str]:
    """Try each provider in LLM_PRIMARY order and return the first success."""
    order = get_settings().llm_provider_order
    last_err: Exception = RuntimeError("No LLM provider configured")
    spent = None  # said instead of whatever the fallback then failed with
    for i, name in enumerate(order):
        try:
            extra = {"effort": REASONING_EFFORT[call_type]} if call_type in REASONING_EFFORT else {}
            return await _PROVIDER_CALLS[name](messages, temperature, max_tokens, **extra)
        except Exception as err:
            last_err = err
            if isinstance(err, DailyLimitError):
                spent = err
            if i + 1 < len(order):
                logger.warning("[LLM] %s failed (%s) — falling back to %s", name, _describe(err, call_type),
                               order[i + 1])
    raise spent or last_err


# ---------- Streaming providers ----------

async def _deltas(client, **request) -> AsyncIterator[str]:
    async for chunk in await client.chat.completions.create(stream=True, **request):
        # Reasoning models send chunks with no content; some providers end with no choices.
        if chunk.choices and (text := chunk.choices[0].delta.content):
            yield text


async def _stream_ollama(messages: list, temperature: float, max_tokens: int) -> AsyncIterator[str]:
    from openai import AsyncOpenAI
    s = get_settings()
    client = AsyncOpenAI(base_url=f"{s.ollama_base_url}/v1", api_key="ollama")
    async for text in _deltas(client, model=s.ollama_model, messages=messages, temperature=temperature,
                              max_tokens=max_tokens):
        yield text


async def _stream_groq(messages: list, temperature: float, max_tokens: int) -> AsyncIterator[str]:
    client = groq_client()
    for model in open_models():
        try:
            # A limit is refused before the first token, so no answer is ever started twice.
            async for text in _deltas(client, model=model, messages=messages, temperature=temperature,
                                      **groq_kwargs(model, max_tokens)):
                yield text
            return
        except Exception as err:
            if not is_daily_limit(err):
                raise
            rest(model)
    raise DailyLimitError()


_PROVIDER_STREAMS = {"ollama": _stream_ollama, "groq": _stream_groq}


# ---------- Logging ----------

# These calls carry what a learner wrote. Their log rows keep the metrics only: the rows outlive the
# pathway and are not removed when the learner deletes it.
LEARNER_TEXT_CALLS = {"recall_feedback", "guide"}


def _describe(err: Exception, call_type: str) -> str:
    """What may be written down about a failure: for learner text, only the kind of error."""
    return type(err).__name__ if call_type in LEARNER_TEXT_CALLS else str(err)

def _record(db, log_id, call_type, messages, raw_response, model_used, provider_used, start_time,
            parsed_ok, error_msg, roadmap_id=None, topic_id=None) -> tuple[int, int]:
    """One console line and, when there is a session, one llm_call_logs row. Returns (latency, tokens)."""
    # Estimate tokens (~4 chars per token)
    input_text = " ".join(m.get("content", "") for m in messages)
    est_input_tokens = max(1, len(input_text) // 4)
    latency_ms = int((time.time() - start_time) * 1000)
    est_output_tokens = max(0, len(raw_response) // 4)
    est_total_tokens = est_input_tokens + est_output_tokens

    hallucination_flags = detect_hallucinations(raw_response, call_type)
    if call_type in LEARNER_TEXT_CALLS:
        # The flags and a provider's error can both quote the text.
        messages, raw_response, hallucination_flags = [], "", []
        error_msg = "call failed" if error_msg else None

    # Console log — always
    flag_count = len(hallucination_flags)
    logger.info(
        "[LLM] %s | %s:%s | %dms | tokens: %d+%d=%d | parsed: %s | hallucinations: %d",
        call_type, provider_used, model_used, latency_ms,
        est_input_tokens, est_output_tokens, est_total_tokens,
        parsed_ok, flag_count,
    )
    if flag_count:
        logger.warning("[LLM] Hallucination flags: %s", hallucination_flags)

    # DB log — if session provided
    if db is not None:
        try:
            from app.models.llm_call_log import LLMCallLog
            import uuid as _uuid
            log_entry = LLMCallLog(
                id=_uuid.UUID(log_id),
                call_type=call_type,
                model_used=model_used,
                provider=provider_used,
                prompt_messages=messages,
                raw_response=raw_response,
                parsed_successfully=parsed_ok,
                parse_attempts=1,
                tokens_input=est_input_tokens,
                tokens_output=est_output_tokens,
                tokens_total=est_total_tokens,
                latency_ms=latency_ms,
                error_message=error_msg,
                hallucination_flags=hallucination_flags if hallucination_flags else None,
                roadmap_id=_uuid.UUID(roadmap_id) if roadmap_id else None,
                topic_id=topic_id,
            )
            db.add(log_entry)
            # Caller's transaction will commit — we don't commit here
        except Exception as log_err:
            logger.warning("[LLM] Failed to write LLM log to DB: %s", log_err)

    return latency_ms, est_total_tokens


# ---------- Main tracked calls ----------

async def tracked_llm_stream(
    messages: list,
    call_type: str,
    temperature: float = 0.3,
    max_tokens: int = 1500,
    db=None,
) -> AsyncIterator[str]:
    """
    Like tracked_llm_call, but yields the answer as it is written. The fallback provider is only tried
    while nothing has been yielded. Logged once, when the stream ends.
    """
    start_time = time.time()
    order = get_settings().llm_provider_order
    parts: list[str] = []
    model_used = provider_used = "unknown"
    parsed_ok, error_msg = False, None
    spent = None
    try:
        for i, name in enumerate(order):
            provider_used, model_used = name, getattr(get_settings(), f"{name}_model")
            try:
                async for text in _PROVIDER_STREAMS[name](messages, temperature, max_tokens):
                    parts.append(text)
                    yield text
                if not parts:
                    raise RuntimeError("empty reply")
                parsed_ok = True
                if name == "groq":
                    model_used = next(iter(open_models()), model_used)  # the second, if it answered
                return
            except Exception as err:
                if isinstance(err, DailyLimitError):
                    spent = err
                if parts or i + 1 == len(order):
                    raise spent or err
                logger.warning("[LLM] %s failed (%s), falling back to %s", name, _describe(err, call_type),
                               order[i + 1])
        raise RuntimeError("No LLM provider configured")
    except Exception as err:
        error_msg = _describe(err, call_type)
        # A chained error would print its message, which can quote the learner.
        if isinstance(err, DailyLimitError):
            raise
        cause = None if call_type in LEARNER_TEXT_CALLS else err
        raise RuntimeError(f"LLM call failed ({call_type}): {error_msg}") from cause
    finally:
        _record(db, str(uuid.uuid4()), call_type, messages, "".join(parts), model_used, provider_used,
                start_time, parsed_ok, error_msg)


async def tracked_llm_call(
    messages: list,
    call_type: str,
    roadmap_id: Optional[str] = None,
    topic_id: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 2000,
    db=None,
) -> dict:
    """
    Call the LLM (LLM_PRIMARY first, then the fallback) and log everything.
    Returns: {"content": str, "log_id": str, "model": str, "provider": str, "latency_ms": int, "tokens_total": int}
    """
    start_time = time.time()
    log_id = str(uuid.uuid4())
    model_used = None
    provider_used = None
    raw_response = ""
    error_msg = None
    parsed_ok = False
    spent = None

    try:
        raw_response, model_used, provider_used = await _call_providers(
            messages, temperature, max_tokens, call_type)
        parsed_ok = True

    except Exception as e:
        spent = e if isinstance(e, DailyLimitError) else None
        error_msg = _describe(e, call_type)
        model_used = model_used or "unknown"
        provider_used = provider_used or "unknown"

    latency_ms, est_total_tokens = _record(
        db, log_id, call_type, messages, raw_response, model_used, provider_used, start_time,
        parsed_ok, error_msg, roadmap_id, topic_id,
    )

    if spent:
        raise spent
    if error_msg:
        raise RuntimeError(f"LLM call failed ({call_type}): {error_msg}")

    return {
        "content": raw_response,
        "log_id": log_id,
        "model": model_used,
        "provider": provider_used,
        "latency_ms": latency_ms,
        "tokens_total": est_total_tokens,
    }


async def tracked_llm_call_with_json_retry(
    messages: list,
    call_type: str,
    roadmap_id: Optional[str] = None,
    topic_id: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 2000,
    max_retries: int = 2,
    db=None,
) -> dict:
    """
    tracked_llm_call + JSON parsing with retry.
    Returns the parsed dict (not the tracking envelope).
    """
    msgs = [dict(m) for m in messages]
    last_raw = ""
    parse_attempts = 0

    for attempt in range(max_retries + 1):
        result = await tracked_llm_call(
            msgs,
            call_type=call_type,
            roadmap_id=roadmap_id,
            topic_id=topic_id,
            temperature=temperature,
            max_tokens=max_tokens,
            db=db,
        )
        last_raw = result["content"]
        parse_attempts += 1
        try:
            parsed = extract_and_parse_json(last_raw)
            logger.info("[LLM] JSON parsed successfully (attempt %d) for %s", attempt + 1, call_type)
            return parsed
        except (ValueError, Exception) as e:
            if attempt < max_retries:
                logger.warning("[LLM] JSON parse failed (attempt %d) for %s: %s", attempt + 1, call_type,
                               _describe(e, call_type))
                msgs[-1]["content"] += (
                    "\n\nCRITICAL: Your previous response was not valid JSON. "
                    "Return ONLY a valid JSON object. No markdown, no explanation, no text outside the JSON."
                )
            else:
                raise ValueError(
                    f"LLM failed to produce valid JSON after {max_retries + 1} attempts "
                    f"for call_type={call_type}: {_describe(e, call_type)}"
                ) from None

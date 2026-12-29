import asyncio
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret

logger = logging.getLogger(__name__)

# Per-provider lightweight spacing so free-tier RPM limits aren't slammed by concurrent agents
_PROVIDER_LOCKS: dict[str, asyncio.Lock] = {}
_PROVIDER_LAST_CALL: dict[str, float] = {}
_MIN_INTERVAL_SEC: dict[str, float] = {
    "gemini": 2.5,
}

GEMINI_FALLBACK_CHAIN = [
    "gemini/gemini-2.5-flash",
    "gemini/gemini-3.5-flash",
    "gemini/gemini-2.5-flash-lite",
    "gemini/gemini-3.1-flash-lite",
]


MODEL_CATALOG: list[dict[str, Any]] = [
    {"id": "openai/gpt-4o", "provider": "openai", "label": "GPT-4o", "tier": "flagship", "supports_tools": True},
    {"id": "openai/gpt-4o-mini", "provider": "openai", "label": "GPT-4o Mini", "tier": "fast", "supports_tools": True},
    {"id": "openai/o3-mini", "provider": "openai", "label": "o3-mini", "tier": "reasoning", "supports_tools": True},
    {"id": "anthropic/claude-3-7-sonnet-20250219", "provider": "anthropic", "label": "Claude 3.7 Sonnet", "tier": "flagship", "supports_tools": True},
    {"id": "anthropic/claude-3-5-sonnet-20241022", "provider": "anthropic", "label": "Claude 3.5 Sonnet", "tier": "flagship", "supports_tools": True},
    {"id": "anthropic/claude-3-5-haiku-20241022", "provider": "anthropic", "label": "Claude 3.5 Haiku", "tier": "fast", "supports_tools": True},
    {"id": "gemini/gemini-2.5-pro", "provider": "gemini", "label": "Gemini 2.5 Pro", "tier": "flagship", "supports_tools": True},
    {"id": "gemini/gemini-2.5-flash", "provider": "gemini", "label": "Gemini 2.5 Flash", "tier": "fast", "supports_tools": True},
    {"id": "gemini/gemini-3.5-flash", "provider": "gemini", "label": "Gemini 3.5 Flash", "tier": "fast", "supports_tools": True},
    {"id": "gemini/gemini-3.1-pro-preview", "provider": "gemini", "label": "Gemini 3.1 Pro", "tier": "flagship", "supports_tools": True},
    {"id": "groq/openai/gpt-oss-120b", "provider": "groq", "label": "GPT-OSS 120B (Groq)", "tier": "flagship", "supports_tools": True},
    {"id": "groq/qwen/qwen3.8-27b", "provider": "groq", "label": "Qwen 3.8 27B (Groq)", "tier": "fast", "supports_tools": True},
    {"id": "groq/openai/gpt-oss-20b", "provider": "groq", "label": "GPT-OSS 20B (Groq)", "tier": "fast", "supports_tools": True},
    {"id": "ollama/qwen2.5-coder:14b", "provider": "ollama", "label": "Qwen 2.5 Coder 14B (Ollama)", "tier": "local", "supports_tools": True},
    {"id": "ollama/deepseek-coder-v2", "provider": "ollama", "label": "DeepSeek Coder V2 (Ollama)", "tier": "local", "supports_tools": True},
]


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    content: str
    tool_calls: list[LLMToolCall]
    model: str
    raw_message: dict[str, Any]
    usage: dict[str, int]


def infer_provider(model: str) -> str:
    lower = model.lower()
    if lower.startswith("groq/"):
        return "groq"
    if lower.startswith("anthropic/") or "claude" in lower:
        return "anthropic"
    if lower.startswith("gemini/") or lower.startswith("vertex_ai/") or "gemini" in lower:
        return "gemini"
    if lower.startswith("ollama/"):
        return "ollama"
    if lower.startswith("openai/") or lower.startswith("gpt-") or lower.startswith("o1") or lower.startswith("o3"):
        return "openai"
    return "litellm"


async def resolve_user_secrets(db: AsyncSession, user_id: str) -> dict[str, dict[str, str]]:
    """Loads encrypted per-user API keys merged over environment defaults."""
    from app.models.sql_models import ApiKey

    settings = get_settings()
    resolved: dict[str, dict[str, str]] = {
        "openai": {"api_key": settings.openai_api_key, "api_base": ""},
        "gemini": {"api_key": settings.gemini_api_key, "api_base": ""},
        "anthropic": {"api_key": settings.anthropic_api_key, "api_base": ""},
        "groq": {"api_key": settings.groq_api_key, "api_base": ""},
        "litellm": {"api_key": settings.litellm_api_key, "api_base": settings.litellm_api_base},
        "ollama": {"api_key": "ollama", "api_base": settings.ollama_api_base},
        "github": {"api_key": settings.github_token, "api_base": "https://api.github.com"},
        "e2b": {"api_key": settings.e2b_api_key, "api_base": ""},
        "daytona": {"api_key": settings.daytona_api_key, "api_base": settings.daytona_api_url},
        "vercel": {"api_key": settings.vercel_token, "api_base": "https://api.vercel.com"},
    }

    result = await db.execute(select(ApiKey).where(ApiKey.user_id == user_id))
    for row in result.scalars().all():
        secret = decrypt_secret(row.encrypted_key)
        if secret:
            resolved.setdefault(row.provider, {"api_key": "", "api_base": ""})
            resolved[row.provider]["api_key"] = secret
            if row.api_base:
                resolved[row.provider]["api_base"] = row.api_base
    return resolved


def has_llm_key(model: str, secrets: dict[str, dict[str, str]]) -> bool:
    provider = infer_provider(model)
    if provider == "ollama":
        return True
    if secrets.get(provider, {}).get("api_key"):
        return True
    if secrets.get("litellm", {}).get("api_key") and secrets.get("litellm", {}).get("api_base"):
        return True
    return False


def pick_available_model(requested: str, secrets: dict[str, dict[str, str]]) -> tuple[str, bool]:
    if has_llm_key(requested, secrets):
        return requested, True
    for candidate, prov in [
        ("openai/gpt-4o-mini", "openai"),
        ("gemini/gemini-2.5-flash", "gemini"),
        ("anthropic/claude-3-5-sonnet-20241022", "anthropic"),
    ]:
        if secrets.get(prov, {}).get("api_key"):
            return candidate, True
    return requested, False


def _parse_retry_delay(err_text: str, default_wait: float) -> float:
    m = re.search(r"retry in\s+([0-9]+(?:\.[0-9]+)?)s", err_text, flags=re.IGNORECASE)
    if m:
        return min(30.0, max(2.0, float(m.group(1)) + 1.0))
    return default_wait


async def _pace_provider(provider: str) -> None:
    min_gap = _MIN_INTERVAL_SEC.get(provider, 0.0)
    if min_gap <= 0:
        return
    lock = _PROVIDER_LOCKS.setdefault(provider, asyncio.Lock())
    async with lock:
        last = _PROVIDER_LAST_CALL.get(provider, 0.0)
        now = time.monotonic()
        wait = min_gap - (now - last)
        if wait > 0:
            await asyncio.sleep(wait)
        _PROVIDER_LAST_CALL[provider] = time.monotonic()


async def call_llm(
    *,
    model: str,
    messages: list[dict[str, Any]],
    secrets: dict[str, dict[str, str]],
    tools: Optional[list[dict[str, Any]]] = None,
    temperature: float = 0.2,
    max_tokens: int = 8192,
) -> LLMResponse:
    """Unified async LLM call using LiteLLM with smart retry, backoff, pacing, and Gemini fallback rotation."""
    import litellm

    litellm.drop_params = True
    provider = infer_provider(model)
    creds = secrets.get(provider, {})
    api_key = creds.get("api_key") or None
    api_base = creds.get("api_base") or None

    if not api_key and secrets.get("litellm", {}).get("api_key"):
        api_key = secrets["litellm"]["api_key"]
        api_base = secrets["litellm"].get("api_base") or api_base

    if provider != "ollama" and not api_key:
        raise RuntimeError(
            f"No API key configured for provider '{provider}' (model '{model}'). "
            f"Add your key in Settings -> API Keys or set it in .env."
        )

    if provider == "gemini" and api_key:
        os.environ.setdefault("GEMINI_API_KEY", api_key)
    if provider == "groq" and api_key:
        os.environ.setdefault("GROQ_API_KEY", api_key)

    candidates = [model]
    if provider == "gemini":
        for alt in GEMINI_FALLBACK_CHAIN:
            if alt not in candidates:
                candidates.append(alt)
    elif provider == "groq":
        for alt in ("groq/openai/gpt-oss-120b", "groq/qwen/qwen3.8-27b", "groq/openai/gpt-oss-20b"):
            if alt not in candidates:
                candidates.append(alt)

    last_exc: Optional[Exception] = None
    max_attempts = 5

    for attempt in range(max_attempts):
        active_model = candidates[min(attempt, len(candidates) - 1)] if attempt > 0 else candidates[0]
        await _pace_provider(provider)

        kwargs: dict[str, Any] = {
            "model": active_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "api_key": api_key,
        }
        if api_base:
            kwargs["api_base"] = api_base
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await litellm.acompletion(**kwargs)
            choice = response.choices[0]
            msg = choice.message

            content = msg.content or ""
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part) for part in content
                )

            parsed_tool_calls: list[LLMToolCall] = []
            raw_tool_calls_dump: list[dict[str, Any]] = []
            if getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    fn = tc.function
                    try:
                        args = json.loads(fn.arguments) if isinstance(fn.arguments, str) else dict(fn.arguments)
                    except Exception:
                        args = {}
                    parsed_tool_calls.append(LLMToolCall(id=tc.id, name=fn.name, arguments=args))
                    fn_entry: dict[str, Any] = {
                        "name": fn.name,
                        "arguments": fn.arguments if isinstance(fn.arguments, str) else json.dumps(args),
                    }
                    fn_psf = getattr(fn, "provider_specific_fields", None)
                    if fn_psf:
                        fn_entry["provider_specific_fields"] = fn_psf
                    tc_entry: dict[str, Any] = {
                        "id": tc.id,
                        "type": "function",
                        "function": fn_entry,
                    }
                    # Preserve Gemini thought_signature / provider_specific_fields / extra_content
                    tc_psf = getattr(tc, "provider_specific_fields", None)
                    if tc_psf:
                        tc_entry["provider_specific_fields"] = tc_psf
                    tc_extra = getattr(tc, "extra_content", None)
                    if tc_extra:
                        tc_entry["extra_content"] = tc_extra
                    raw_tool_calls_dump.append(tc_entry)

            raw_message: dict[str, Any] = {"role": "assistant", "content": content}
            if raw_tool_calls_dump:
                raw_message["tool_calls"] = raw_tool_calls_dump
            msg_psf = getattr(msg, "provider_specific_fields", None)
            if msg_psf:
                raw_message["provider_specific_fields"] = msg_psf
            reasoning = getattr(msg, "reasoning_content", None)
            if reasoning:
                raw_message["reasoning_content"] = reasoning
            thinking_blocks = getattr(msg, "thinking_blocks", None)
            if thinking_blocks:
                raw_message["thinking_blocks"] = thinking_blocks

            usage_obj = getattr(response, "usage", None)
            usage = {
                "prompt_tokens": int(getattr(usage_obj, "prompt_tokens", 0) or 0),
                "completion_tokens": int(getattr(usage_obj, "completion_tokens", 0) or 0),
                "total_tokens": int(getattr(usage_obj, "total_tokens", 0) or 0),
            }

            return LLMResponse(
                content=content,
                tool_calls=parsed_tool_calls,
                model=getattr(response, "model", active_model) or active_model,
                raw_message=raw_message,
                usage=usage,
            )
        except Exception as exc:
            last_exc = exc
            err_str = str(exc)
            lower = err_str.lower()
            is_retryable = any(
                k in lower
                for k in (
                    "429",
                    "rate limit",
                    "ratelimit",
                    "resource_exhausted",
                    "503",
                    "unavailable",
                    "high demand",
                    "timeout",
                    "overloaded",
                    "malformed_function_call",
                    "returned no output",
                    "internalservererror",
                )
            )
            if not is_retryable or attempt >= max_attempts - 1:
                raise
            wait_sec = _parse_retry_delay(err_str, min(20.0, 2.5 * (attempt + 1)))
            logger.warning(
                "LLM call transient error on %s (attempt %d/%d): retrying in %.1fs (%s)",
                active_model, attempt + 1, max_attempts, wait_sec, err_str[:160],
            )
            await asyncio.sleep(wait_sec)

    assert last_exc is not None
    raise last_exc

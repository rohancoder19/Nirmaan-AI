import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret

logger = logging.getLogger(__name__)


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
    """Returns requested model if key exists, otherwise checks other configured cloud keys."""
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


async def call_llm(
    *,
    model: str,
    messages: list[dict[str, Any]],
    secrets: dict[str, dict[str, str]],
    tools: Optional[list[dict[str, Any]]] = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
) -> LLMResponse:
    """Unified async LLM call using LiteLLM supporting OpenAI, Gemini, Anthropic, Ollama & proxies."""
    import litellm

    litellm.drop_params = True
    provider = infer_provider(model)
    creds = secrets.get(provider, {})
    api_key = creds.get("api_key") or None
    api_base = creds.get("api_base") or None

    # Support global LiteLLM proxy override if configured without direct provider key
    if not api_key and secrets.get("litellm", {}).get("api_key"):
        api_key = secrets["litellm"]["api_key"]
        api_base = secrets["litellm"].get("api_base") or api_base

    if provider != "ollama" and not api_key:
        raise RuntimeError(
            f"No API key configured for provider '{provider}' (model '{model}'). "
            f"Add your key in Settings -> API Keys or set it in .env."
        )

    # Normalize bare Gemini key env for litellm compatibility
    if provider == "gemini" and api_key:
        os.environ.setdefault("GEMINI_API_KEY", api_key)

    kwargs: dict[str, Any] = {
        "model": model,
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
            raw_tool_calls_dump.append(
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": fn.name, "arguments": fn.arguments if isinstance(fn.arguments, str) else json.dumps(args)},
                }
            )

    raw_message: dict[str, Any] = {"role": "assistant", "content": content}
    if raw_tool_calls_dump:
        raw_message["tool_calls"] = raw_tool_calls_dump

    usage_obj = getattr(response, "usage", None)
    usage = {
        "prompt_tokens": int(getattr(usage_obj, "prompt_tokens", 0) or 0),
        "completion_tokens": int(getattr(usage_obj, "completion_tokens", 0) or 0),
        "total_tokens": int(getattr(usage_obj, "total_tokens", 0) or 0),
    }

    return LLMResponse(
        content=content,
        tool_calls=parsed_tool_calls,
        model=getattr(response, "model", model) or model,
        raw_message=raw_message,
        usage=usage,
    )

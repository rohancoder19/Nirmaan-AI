import json
from pathlib import Path
from typing import Any

from app.core.events import emit_project_event
from app.core.redis_client import event_broker
from app.llm.provider import call_llm
from app.mcp.builtin_tools import mcp_registry
from app.mcp.registry import ToolContext


async def run_agent_with_tools(
    *,
    agent_name: str,
    model: str,
    system_prompt: str,
    user_task: str,
    secrets: dict[str, dict[str, str]],
    ctx: ToolContext,
    allowed_tools: list[str],
    max_steps: int = 8,
    temperature: float = 0.2,
) -> tuple[str, list[dict[str, Any]]]:
    """Executes a ReAct tool-calling loop for a single specialized agent using MCP tools."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_task},
    ]
    tools = mcp_registry.list_openai_tools(allowed_tools)
    tool_trace: list[dict[str, Any]] = []
    final_text = ""

    for step in range(max_steps):
        if ctx.run_id and await event_broker.is_cancelled(ctx.run_id):
            final_text = final_text or "Run stopped by user."
            break

        resp = await call_llm(
            model=model,
            messages=messages,
            secrets=secrets,
            tools=tools if tools else None,
            temperature=temperature,
            max_tokens=4096,
        )

        if resp.content:
            final_text = resp.content
            await emit_project_event(
                ctx.project_id,
                "agent_thought",
                {"content": resp.content, "step": step + 1, "model": resp.model, "message": resp.content[:240]},
                run_id=ctx.run_id,
                agent=agent_name,
                persist=False,
            )

        messages.append(resp.raw_message)

        if not resp.tool_calls:
            break

        for tc in resp.tool_calls:
            if ctx.run_id and await event_broker.is_cancelled(ctx.run_id):
                break

            mcp_tool_name = tc.name.replace("__", ".")
            await emit_project_event(
                ctx.project_id,
                "tool_call",
                {
                    "tool": mcp_tool_name,
                    "arguments": _summarize_args(tc.arguments),
                    "message": f"{agent_name} → {mcp_tool_name}",
                },
                run_id=ctx.run_id,
                agent=agent_name,
                persist=True,
            )

            outcome = await mcp_registry.invoke(mcp_tool_name, ctx, tc.arguments)
            serialized = json.dumps(outcome, default=str)
            if len(serialized) > 16000:
                serialized = serialized[:16000] + '... [truncated]"}'

            tool_trace.append(
                {
                    "tool": mcp_tool_name,
                    "ok": outcome.get("ok", False),
                    "arguments": _summarize_args(tc.arguments),
                    "error": outcome.get("error"),
                }
            )

            await emit_project_event(
                ctx.project_id,
                "tool_result",
                {
                    "tool": mcp_tool_name,
                    "ok": outcome.get("ok", False),
                    "error": outcome.get("error"),
                    "message": f"{mcp_tool_name}: {'ok' if outcome.get('ok') else outcome.get('error', 'error')}",
                },
                run_id=ctx.run_id,
                agent=agent_name,
                level="error" if not outcome.get("ok") else "info",
                persist=True,
            )

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": serialized,
                }
            )

    return final_text, tool_trace


def _summarize_args(args: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (args or {}).items():
        if isinstance(v, str) and len(v) > 180:
            out[k] = v[:180] + f"... ({len(v)} chars)"
        else:
            out[k] = v
    return out

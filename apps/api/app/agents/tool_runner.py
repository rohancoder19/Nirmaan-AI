import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.database import AsyncSessionLocal
from app.core.events import emit_project_event
from app.core.redis_client import event_broker
from app.llm.provider import call_llm
from app.mcp.builtin_tools import mcp_registry
from app.mcp.registry import ToolContext
from app.sandbox.base import requires_human_approval


async def _wait_for_approval(ctx: ToolContext, command: str, reason: str) -> bool:
    """Persists an ApprovalRequest, emits a real-time WS card, and waits briefly for decision."""
    import asyncio
    from sqlalchemy import select
    from app.models.sql_models import ApprovalRequest

    approval_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        req = ApprovalRequest(
            id=approval_id,
            project_id=ctx.project_id,
            run_id=ctx.run_id,
            agent=ctx.agent_name or "agent",
            action_type="shell",
            title=f"Approve sensitive command: {command[:80]}",
            details=f"{reason}\n\nCommand:\n{command}",
            status="pending",
        )
        db.add(req)
        await db.commit()

    await emit_project_event(
        ctx.project_id,
        "approval_required",
        {
            "approval_id": approval_id,
            "agent": ctx.agent_name,
            "action_type": "shell",
            "title": f"Approve sensitive command",
            "details": f"{reason}\nCommand: {command}",
            "message": f"Waiting for human approval: {command[:100]}",
        },
        run_id=ctx.run_id,
        agent=ctx.agent_name,
        level="warning",
        persist=True,
    )

    # Poll up to 120s for human decision or cancellation
    for _ in range(120):
        if ctx.run_id and await event_broker.is_cancelled(ctx.run_id):
            return False
        async with AsyncSessionLocal() as db:
            res = await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id))
            row = res.scalar_one_or_none()
            if row and row.status != "pending":
                return row.status == "approved"
        await asyncio.sleep(1.0)
    return False


async def _fallback_fenced_file_write(
    *,
    agent_name: str,
    model: str,
    system_prompt: str,
    user_task: str,
    secrets: dict[str, dict[str, str]],
    ctx: ToolContext,
    temperature: float,
) -> tuple[str, list[dict[str, Any]], int]:
    """Recovers cleanly from provider MALFORMED_FUNCTION_CALL errors by requesting
    plain-text fenced file blocks (no JSON tool escaping needed) and writing them via MCP."""
    await emit_project_event(
        ctx.project_id,
        "agent_thought",
        {"content": "Tool-calling returned malformed JSON — switching to direct fenced-file mode.", "message": "Switching to direct fenced-file recovery mode"},
        run_id=ctx.run_id,
        agent=agent_name,
        level="warning",
        persist=True,
    )
    fallback_prompt = (
        user_task
        + "\n\nIMPORTANT: Do NOT use function/tool calls. Output each file using this exact fenced block format:\n"
        "```file:path/to/file.ext\n"
        "<complete file contents here>\n"
        "```\n"
        "Provide COMPLETE, visually polished, production-grade code with full styling, realistic copy, and zero placeholders or stub comments."
    )
    resp = await call_llm(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": fallback_prompt},
        ],
        secrets=secrets,
        tools=None,
        temperature=temperature,
        max_tokens=8192,
    )
    trace: list[dict[str, Any]] = []
    pattern = re.compile(r"```file:([^\n`]+)\r?\n(.*?)```", flags=re.DOTALL)
    matches = pattern.findall(resp.content or "")
    for raw_path, body in matches:
        rel_path = raw_path.strip()
        if not rel_path:
            continue
        outcome = await mcp_registry.invoke("fs.write", ctx, {"path": rel_path, "content": body})
        trace.append({"tool": "fs.write", "ok": outcome.get("ok", False), "arguments": {"path": rel_path, "size": len(body)}})
        await emit_project_event(
            ctx.project_id,
            "tool_result",
            {"tool": "fs.write", "ok": outcome.get("ok", False), "message": f"Recovered & wrote {rel_path}"},
            run_id=ctx.run_id,
            agent=agent_name,
            persist=True,
        )
    return resp.content or f"Wrote {len(trace)} file(s).", trace, int(resp.usage.get("total_tokens", 0))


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
    token_budget_remaining: int = 200_000,
) -> tuple[str, list[dict[str, Any]], int]:
    """Executes a ReAct tool-calling loop with token accounting and human approval gates."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_task},
    ]
    tools = mcp_registry.list_openai_tools(allowed_tools)
    tool_trace: list[dict[str, Any]] = []
    final_text = ""
    tokens_spent = 0

    for step in range(max_steps):
        if ctx.run_id and await event_broker.is_cancelled(ctx.run_id):
            final_text = final_text or "Run stopped by user."
            break
        if tokens_spent >= token_budget_remaining:
            final_text = (final_text + "\n\n[Token budget limit reached for this agent step.]").strip()
            break

        try:
            resp = await call_llm(
                model=model,
                messages=messages,
                secrets=secrets,
                tools=tools if tools else None,
                temperature=temperature,
                max_tokens=8192,
            )
        except Exception as exc:
            err_lower = str(exc).lower()
            if tools and (
                "malformed_function_call" in err_lower
                or "returned no output" in err_lower
                or "thought_signature" in err_lower
            ):
                fb_text, fb_trace, fb_tok = await _fallback_fenced_file_write(
                    agent_name=agent_name,
                    model=model,
                    system_prompt=system_prompt,
                    user_task=user_task,
                    secrets=secrets,
                    ctx=ctx,
                    temperature=temperature,
                )
                return fb_text, tool_trace + fb_trace, tokens_spent + fb_tok
            raise
        tokens_spent += int(resp.usage.get("total_tokens", 0))

        if resp.content:
            final_text = resp.content
            await emit_project_event(
                ctx.project_id,
                "agent_thought",
                {
                    "content": resp.content,
                    "step": step + 1,
                    "model": resp.model,
                    "tokens_used": tokens_spent,
                    "message": resp.content[:240],
                },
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

            # Human-in-the-loop approval check for sensitive shell operations
            if mcp_tool_name == "shell.exec":
                cmd_str = str(tc.arguments.get("command", ""))
                needs_ok, reason = requires_human_approval(cmd_str)
                if needs_ok:
                    approved = await _wait_for_approval(ctx, cmd_str, reason)
                    if not approved:
                        outcome = {"ok": False, "error": f"Command rejected or timed out awaiting human approval ({reason})."}
                        tool_trace.append({"tool": mcp_tool_name, "ok": False, "error": outcome["error"]})
                        messages.append({"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": json.dumps(outcome)})
                        continue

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

    return final_text, tool_trace, tokens_spent


def _summarize_args(args: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in (args or {}).items():
        if isinstance(v, str) and len(v) > 180:
            out[k] = v[:180] + f"... ({len(v)} chars)"
        else:
            out[k] = v
    return out

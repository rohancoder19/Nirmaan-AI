import asyncio
import json
import re
from pathlib import Path
from typing import Any

from app.agents.prompts import AGENT_METADATA, AGENT_TOOL_ALLOWLIST, SYSTEM_PROMPTS
from app.agents.state import AgentState
from app.agents.tool_runner import run_agent_with_tools
from app.core.database import AsyncSessionLocal
from app.core.events import emit_project_event
from app.core.redis_client import event_broker
from app.llm.provider import call_llm
from app.mcp.registry import ToolContext
from app.sandbox.factory import get_sandbox_provider
from app.services import blueprints, file_service, memory_service, test_service

VALID_NON_ORCH = [k for k in AGENT_METADATA.keys() if k != "orchestrator"]


def _ctx(state: AgentState, agent_name: str) -> ToolContext:
    return ToolContext(
        project_id=state["project_id"],
        workspace=Path(state["workspace_path"]),
        sandbox_provider=state.get("sandbox_provider", "local"),
        github_token=state.get("secrets", {}).get("github", {}).get("api_key", ""),
        run_id=state.get("run_id"),
        agent_name=agent_name,
    )


def _model_for(state: AgentState, agent_name: str) -> str:
    overrides = state.get("agent_models") or {}
    return overrides.get(agent_name) or state["default_model"]


def _budget_left(state: AgentState) -> int:
    return max(0, int(state.get("token_budget", 200_000)) - int(state.get("tokens_used", 0)))


async def _start_agent(state: AgentState, agent_name: str) -> bool:
    run_id = state.get("run_id", "")
    if run_id and await event_broker.is_cancelled(run_id):
        return False
    meta = AGENT_METADATA[agent_name]
    await emit_project_event(
        state["project_id"],
        "agent_start",
        {"agent": agent_name, "label": meta["label"], "role": meta["role"], "message": f"{meta['label']} started"},
        run_id=run_id,
        agent=agent_name,
        persist=True,
    )
    return True


async def _end_agent(
    state: AgentState,
    agent_name: str,
    summary: str,
    trace: list[dict[str, Any]],
    tokens_spent: int = 0,
    status: str = "completed",
) -> dict[str, Any]:
    meta = AGENT_METADATA[agent_name]
    await emit_project_event(
        state["project_id"],
        "agent_complete",
        {
            "agent": agent_name,
            "label": meta["label"],
            "status": status,
            "summary": summary[:1200],
            "tool_calls": len(trace),
            "tokens_used": tokens_spent,
            "message": f"{meta['label']} {status} ({tokens_spent} tok)" if tokens_spent else f"{meta['label']} {status}",
        },
        run_id=state.get("run_id"),
        agent=agent_name,
        persist=True,
    )
    history = list(state.get("agent_history") or [])
    history.append({"agent": agent_name, "status": status, "summary": summary[:400], "tool_calls": len(trace), "tokens": tokens_spent})
    return {
        "agent_history": history,
        "iteration": int(state.get("iteration", 0)) + 1,
        "tokens_used": int(state.get("tokens_used", 0)) + tokens_spent,
    }


def parse_orchestrator_selection(raw: str, mode: str) -> list[str]:
    """Extracts validated agent IDs from Master Orchestrator JSON with safe defaults."""
    if mode == "debug":
        return ["debugging", "testing"]
    if mode == "test":
        return ["testing"]
    if mode == "review":
        return ["code_review", "security_audit"]
    if mode == "security":
        return ["security_audit"]
    if mode == "deploy":
        return ["security_audit", "deployment"]

    try:
        cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        data = json.loads(match.group(0) if match else cleaned)
        chosen = [str(a).strip() for a in data.get("selected_agents", []) if str(a).strip() in VALID_NON_ORCH]
        if chosen:
            return list(dict.fromkeys(chosen))
    except Exception:
        pass

    if mode == "modify":
        return ["planner", "frontend", "testing"]
    return ["planner", "ui_ux", "frontend", "testing", "deployment"]


async def _run_single_agent(state: AgentState, agent_name: str, task: str, max_steps: int = 6) -> tuple[str, list[dict[str, Any]], int]:
    if not await _start_agent(state, agent_name):
        return "Cancelled by user.", [], 0
    summary, trace, tok = await run_agent_with_tools(
        agent_name=agent_name,
        model=_model_for(state, agent_name),
        system_prompt=SYSTEM_PROMPTS[agent_name],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, agent_name),
        allowed_tools=AGENT_TOOL_ALLOWLIST[agent_name],
        max_steps=max_steps,
        token_budget_remaining=max(2000, _budget_left(state)),
    )
    return summary, trace, tok


async def orchestrator_node(state: AgentState) -> dict[str, Any]:
    if not await _start_agent(state, "orchestrator"):
        return {"cancelled": True}
    workspace = Path(state["workspace_path"])
    existing = file_service.list_flat_files(workspace, limit=150)
    retrieved = memory_service.retrieve_relevant_files(workspace, state["user_prompt"], top_k=6)

    async with AsyncSessionLocal() as db:
        mem_ctx = await memory_service.format_memory_context(db, state["project_id"])

    mode = state.get("mode", "build")
    tokens_spent = 0
    raw = ""

    if mode in ("debug", "test", "review", "security", "deploy"):
        selected = parse_orchestrator_selection("", mode)
        raw = f"Mode '{mode}' routed directly to: {', '.join(selected)}"
    else:
        user_msg = (
            f"Project: {state.get('project_name')}\n"
            f"Mode: {mode}\n"
            f"Existing files ({len(existing)}): {existing[:60]}\n"
            f"Top relevant files: {[r['path'] for r in retrieved]}\n"
            f"Project Memory:\n{mem_ctx}\n\n"
            f"User request:\n{state['user_prompt']}"
        )
        try:
            resp = await call_llm(
                model=_model_for(state, "orchestrator"),
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPTS["orchestrator"]},
                    {"role": "user", "content": user_msg},
                ],
                secrets=state["secrets"],
                temperature=0.1,
                max_tokens=400,
            )
            raw = resp.content
            tokens_spent = int(resp.usage.get("total_tokens", 0))
        except Exception as exc:
            raw = f"Orchestrator fallback ({exc})"
        selected = parse_orchestrator_selection(raw, mode)

    await emit_project_event(
        state["project_id"],
        "orchestrator_plan",
        {"selected_agents": selected, "rationale": raw[:600], "message": f"Selected {len(selected)} agents: {', '.join(selected)}"},
        run_id=state.get("run_id"),
        agent="orchestrator",
        persist=True,
    )

    blueprint = blueprints.match_blueprint(state["user_prompt"])
    update = await _end_agent(state, "orchestrator", f"Selected agents: {', '.join(selected)}", [], tokens_spent)
    return {
        **update,
        "selected_agents": selected,
        "orchestrator_plan": raw,
        "existing_files": existing,
        "project_memory": mem_ctx,
        "retrieved_context": retrieved,
        "blueprint_match": blueprint,
    }


async def planning_stage_node(state: AgentState) -> dict[str, Any]:
    """Runs Requirement Analysis, Project Planning, Architecture, and UI/UX (parallelized where independent)."""
    if state.get("cancelled"):
        return {}
    selected = set(state.get("selected_agents") or [])
    bp = state.get("blueprint_match")
    bp_section = (
        f"\nMatched Blueprint ({bp['title']} — recommended stack: {bp['recommended_stack']}):\n"
        f"- Core features: {bp.get('core_features', [])}\n"
        f"- Suggested API contracts: {bp.get('api_contracts', [])}\n"
        f"- Suggested DB entities: {bp.get('db_entities', [])}\n"
        "(Customize this blueprint to match the user's exact request; do NOT copy blindly.)\n"
        if bp
        else ""
    )
    base_ctx = (
        f"Project: {state.get('project_name')}\n"
        f"Mode: {state.get('mode')}\n"
        f"Project Memory:\n{(state.get('project_memory') or '')[:1500]}\n"
        f"Relevant existing files: {[r['path'] for r in (state.get('retrieved_context') or [])]}\n"
        f"{bp_section}"
        f"User request:\n{state['user_prompt']}\n"
    )
    out: dict[str, Any] = {}
    history = list(state.get("agent_history") or [])
    tok_total = int(state.get("tokens_used", 0))
    iters = int(state.get("iteration", 0))

    # Run planner first if selected so others can use its plan
    if "planner" in selected:
        summary, trace, tok = await _run_single_agent(state, "planner", base_ctx, max_steps=5)
        u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, "planner", summary, trace, tok)
        history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
        out["plan"] = summary

    # Run independent design/analysis agents in parallel!
    parallel_targets = [a for a in ("requirements", "architecture", "ui_ux") if a in selected]
    if parallel_targets:
        plan_snippet = (out.get("plan") or state.get("plan") or "")[:2500]
        tasks = [
            _run_single_agent(
                {**state, "tokens_used": tok_total},
                agent,
                f"{base_ctx}\nPlan:\n{plan_snippet}",
                max_steps=4,
            )
            for agent in parallel_targets
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for agent, res in zip(parallel_targets, results):
            if isinstance(res, Exception):
                summary, trace, tok, st = str(res), [], 0, "failed"
            else:
                summary, trace, tok, st = res[0], res[1], res[2], "completed"
            u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, agent, summary, trace, tok, status=st)
            history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
            if agent == "requirements":
                out["requirements_spec"] = summary
            elif agent == "architecture":
                out["architecture_spec"] = summary
            elif agent == "ui_ux":
                out["design_spec"] = summary

    # Load structured PROJECT_SPEC.json written by Planner (if present)
    spec_file = Path(state["workspace_path"]) / "docs" / "PROJECT_SPEC.json"
    if spec_file.exists():
        try:
            loaded_spec = json.loads(spec_file.read_text(encoding="utf-8"))
            if isinstance(loaded_spec, dict):
                out["project_spec"] = loaded_spec
        except Exception:
            pass

    # Persist key decisions to long-term ProjectMemory
    async with AsyncSessionLocal() as db:
        await memory_service.upsert_memory(db, state["project_id"], "requirement", "latest_prompt", state["user_prompt"][:1000])
        if out.get("plan"):
            await memory_service.upsert_memory(db, state["project_id"], "architecture", "latest_plan", out["plan"][:2000])
        if out.get("project_spec"):
            await memory_service.upsert_memory(db, state["project_id"], "stack", "project_spec", json.dumps(out["project_spec"])[:3000])

    out.update({"agent_history": history, "tokens_used": tok_total, "iteration": iters})
    return out


async def engineering_stage_node(state: AgentState) -> dict[str, Any]:
    """Runs Database + Backend + API Integration + Frontend respecting dependencies and parallelism."""
    if state.get("cancelled"):
        return {}
    selected = set(state.get("selected_agents") or [])
    history = list(state.get("agent_history") or [])
    tok_total = int(state.get("tokens_used", 0))
    iters = int(state.get("iteration", 0))
    out: dict[str, Any] = {}

    common = (
        f"User request:\n{state['user_prompt']}\n\n"
        f"Plan:\n{(state.get('plan') or '')[:2500]}\n\n"
        f"Architecture:\n{(state.get('architecture_spec') or '')[:1500]}\n\n"
        f"Design:\n{(state.get('design_spec') or '')[:1500]}\n"
    )

    if "database" in selected:
        summary, trace, tok = await _run_single_agent({**state, "tokens_used": tok_total}, "database", common, max_steps=6)
        u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, "database", summary, trace, tok)
        history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
        out["database_summary"] = summary

    if "backend" in selected:
        summary, trace, tok = await _run_single_agent(
            {**state, "tokens_used": tok_total},
            "backend",
            f"{common}\nDatabase:\n{(out.get('database_summary') or '')[:1200]}",
            max_steps=8,
        )
        u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, "backend", summary, trace, tok)
        history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
        out["backend_summary"] = summary

    # API Integration & Frontend can run sequentially or frontend uses backend/api summary
    if "api_integration" in selected:
        summary, trace, tok = await _run_single_agent(
            {**state, "tokens_used": tok_total},
            "api_integration",
            f"{common}\nBackend:\n{(out.get('backend_summary') or '')[:1200]}",
            max_steps=5,
        )
        u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, "api_integration", summary, trace, tok)
        history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
        out["api_integration_summary"] = summary

    if "frontend" in selected:
        summary, trace, tok = await _run_single_agent(
            {**state, "tokens_used": tok_total},
            "frontend",
            f"{common}\nBackend:\n{(out.get('backend_summary') or '')[:1200]}\nAPI Client:\n{(out.get('api_integration_summary') or '')[:800]}\nWrite ALL imported files cleanly with zero missing modules.",
            max_steps=14,
        )
        u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, "frontend", summary, trace, tok)
        history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
        out["frontend_summary"] = summary

    out.update({"agent_history": history, "tokens_used": tok_total, "iteration": iters})
    return out


async def testing_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled"):
        return {"cancelled": True}
    selected = set(state.get("selected_agents") or [])
    if selected and "testing" not in selected and state.get("mode") not in ("debug", "test"):
        return {"test_passed": True}
    if not await _start_agent(state, "testing"):
        return {"cancelled": True}

    workspace = Path(state["workspace_path"])
    preview_url = state.get("preview_url")
    preview_port = state.get("preview_port")

    if state.get("auto_preview", True) and not preview_url:
        provider = get_sandbox_provider(state.get("sandbox_provider", "local"))
        st = await provider.start_preview(state["project_id"], workspace)
        if st.running:
            preview_url = st.url
            preview_port = st.port

    results = await test_service.run_automated_checks(
        state["project_id"],
        workspace,
        preview_url=preview_url,
        sandbox_provider=state.get("sandbox_provider", "local"),
        project_spec=state.get("project_spec"),
    )
    passed = bool(results.get("passed"))
    error_context = results.get("error_summary") or ""
    summary = (
        f"Checks executed: {len(results.get('checks', []))} | Result: {'PASSED' if passed else 'FAILED'}"
        + (f"\n\n{error_context[:1500]}" if error_context else "")
    )
    if not passed:
        async with AsyncSessionLocal() as db:
            await memory_service.upsert_memory(db, state["project_id"], "bug", "latest_test_failure", error_context[:1500])

    update = await _end_agent(state, "testing", summary, [], status="completed" if passed else "failed")
    return {
        **update,
        "test_results": results,
        "completeness_report": results.get("completeness") or {},
        "api_checks_passed": bool(results.get("api_checks_passed", True)),
        "test_passed": passed,
        "error_context": error_context,
        "preview_url": preview_url,
        "preview_port": preview_port,
    }


async def debugging_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "debugging"):
        return {"cancelled": True}
    retries = int(state.get("debug_retries", 0)) + 1
    task = (
        f"Debug attempt #{retries} of {state.get('max_debug_retries', 3)}.\n"
        f"Original request:\n{state['user_prompt']}\n\n"
        f"Error output to diagnose and fix:\n{(state.get('error_context') or 'Inspect workspace errors and fix them.')[:6000]}"
    )
    summary, trace, tok = await run_agent_with_tools(
        agent_name="debugging",
        model=_model_for(state, "debugging"),
        system_prompt=SYSTEM_PROMPTS["debugging"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "debugging"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["debugging"],
        max_steps=10,
        token_budget_remaining=max(2000, _budget_left(state)),
    )
    update = await _end_agent(state, "debugging", summary, trace, tok)
    return {**update, "debug_summary": summary, "debug_retries": retries}


async def quality_stage_node(state: AgentState) -> dict[str, Any]:
    """Runs Security Audit and Code Review in parallel when selected."""
    if state.get("cancelled"):
        return {}
    selected = set(state.get("selected_agents") or [])
    targets = [a for a in ("security_audit", "code_review") if a in selected]
    if not targets:
        return {}

    history = list(state.get("agent_history") or [])
    tok_total = int(state.get("tokens_used", 0))
    iters = int(state.get("iteration", 0))
    out: dict[str, Any] = {}

    tasks = [
        _run_single_agent(
            {**state, "tokens_used": tok_total},
            agent,
            f"Project: {state.get('project_name')}\nRequest: {state['user_prompt']}\nTest passed: {state.get('test_passed', False)}",
            max_steps=5,
        )
        for agent in targets
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for agent, res in zip(targets, results):
        if isinstance(res, Exception):
            summary, trace, tok, st = str(res), [], 0, "failed"
        else:
            summary, trace, tok, st = res[0], res[1], res[2], "completed"
        u = await _end_agent({**state, "agent_history": history, "tokens_used": tok_total, "iteration": iters}, agent, summary, trace, tok, status=st)
        history, tok_total, iters = u["agent_history"], u["tokens_used"], u["iteration"]
        if agent == "security_audit":
            out["security_report"] = summary
        elif agent == "code_review":
            out["code_review_report"] = summary

    out.update({"agent_history": history, "tokens_used": tok_total, "iteration": iters})
    return out


async def deployment_node(state: AgentState) -> dict[str, Any]:
    selected = set(state.get("selected_agents") or [])
    if state.get("cancelled"):
        return {"cancelled": True}
    if selected and "deployment" not in selected:
        final = state.get("code_review_report") or state.get("security_report") or state.get("frontend_summary") or state.get("debug_summary") or "Completed requested workflow."
        return {"final_summary": final}
    if not await _start_agent(state, "deployment"):
        return {"cancelled": True}

    task = (
        f"Project name: {state.get('project_name')}\n"
        f"User request: {state['user_prompt']}\n"
        f"Verification passed: {state.get('test_passed', False)}\n"
        f"Preview URL: {state.get('preview_url') or 'not started'}\n\n"
        "Call deploy.prepare and git.commit, then provide a concise final summary."
    )
    summary, trace, tok = await run_agent_with_tools(
        agent_name="deployment",
        model=_model_for(state, "deployment"),
        system_prompt=SYSTEM_PROMPTS["deployment"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "deployment"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["deployment"],
        max_steps=4,
        token_budget_remaining=max(2000, _budget_left(state)),
    )
    update = await _end_agent(state, "deployment", summary, trace, tok)
    return {**update, "deployment_summary": summary, "final_summary": summary}


def route_after_orchestrator(state: AgentState) -> str:
    if state.get("cancelled"):
        return "end"
    mode = state.get("mode", "build")
    if mode == "debug":
        return "debugging"
    if mode == "test":
        return "testing"
    if mode in ("review", "security"):
        return "quality_stage"
    if mode == "deploy":
        return "quality_stage"
    return "planning_stage"


def route_after_testing(state: AgentState) -> str:
    if state.get("cancelled"):
        return "end"
    if state.get("test_passed"):
        return "quality_stage"
    if int(state.get("debug_retries", 0)) < int(state.get("max_debug_retries", 3)):
        return "debugging"
    return "quality_stage"

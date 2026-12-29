from pathlib import Path
from typing import Any

from app.agents.prompts import AGENT_METADATA, AGENT_TOOL_ALLOWLIST, SYSTEM_PROMPTS
from app.agents.state import AgentState
from app.agents.tool_runner import run_agent_with_tools
from app.core.events import emit_project_event
from app.core.redis_client import event_broker
from app.mcp.registry import ToolContext
from app.sandbox.factory import get_sandbox_provider
from app.services import file_service, test_service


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


async def _end_agent(state: AgentState, agent_name: str, summary: str, trace: list[dict[str, Any]], status: str = "completed") -> dict[str, Any]:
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
            "message": f"{meta['label']} {status}",
        },
        run_id=state.get("run_id"),
        agent=agent_name,
        persist=True,
    )
    history = list(state.get("agent_history") or [])
    history.append({"agent": agent_name, "status": status, "summary": summary[:400], "tool_calls": len(trace)})
    return {"agent_history": history, "iteration": int(state.get("iteration", 0)) + 1}


async def planner_node(state: AgentState) -> dict[str, Any]:
    if not await _start_agent(state, "planner"):
        return {"cancelled": True}
    workspace = Path(state["workspace_path"])
    existing = file_service.list_flat_files(workspace, limit=120)
    mode = state.get("mode", "build")
    task = (
        f"Project name: {state.get('project_name')}\n"
        f"Mode: {mode}\n"
        f"User request:\n{state['user_prompt']}\n\n"
        f"Existing workspace files ({len(existing)}): {existing[:60]}"
    )
    summary, trace = await run_agent_with_tools(
        agent_name="planner",
        model=_model_for(state, "planner"),
        system_prompt=SYSTEM_PROMPTS["planner"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "planner"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["planner"],
        max_steps=5,
    )
    update = await _end_agent(state, "planner", summary, trace)
    return {**update, "plan": summary, "existing_files": existing}


async def ui_ux_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "ui_ux"):
        return {"cancelled": True}
    task = (
        f"User request:\n{state['user_prompt']}\n\n"
        f"Architecture plan:\n{(state.get('plan') or '')[:3500]}\n\n"
        "Create a focused, high-craft UI/UX design spec in docs/DESIGN.md."
    )
    summary, trace = await run_agent_with_tools(
        agent_name="ui_ux",
        model=_model_for(state, "ui_ux"),
        system_prompt=SYSTEM_PROMPTS["ui_ux"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "ui_ux"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["ui_ux"],
        max_steps=4,
    )
    update = await _end_agent(state, "ui_ux", summary, trace)
    return {**update, "design_spec": summary}


async def database_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "database"):
        return {"cancelled": True}
    task = (
        f"User request:\n{state['user_prompt']}\n\n"
        f"Architecture plan:\n{(state.get('plan') or '')[:3500]}\n\n"
        "Implement schemas/models/seeds if the project needs a database; otherwise state concisely that no DB layer is required."
    )
    summary, trace = await run_agent_with_tools(
        agent_name="database",
        model=_model_for(state, "database"),
        system_prompt=SYSTEM_PROMPTS["database"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "database"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["database"],
        max_steps=6,
    )
    update = await _end_agent(state, "database", summary, trace)
    return {**update, "database_summary": summary}


async def backend_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "backend"):
        return {"cancelled": True}
    task = (
        f"User request:\n{state['user_prompt']}\n\n"
        f"Architecture plan:\n{(state.get('plan') or '')[:3500]}\n\n"
        f"Database summary:\n{(state.get('database_summary') or '')[:1500]}\n\n"
        "Implement backend APIs/services if needed; otherwise state concisely that this is a frontend/static project."
    )
    summary, trace = await run_agent_with_tools(
        agent_name="backend",
        model=_model_for(state, "backend"),
        system_prompt=SYSTEM_PROMPTS["backend"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "backend"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["backend"],
        max_steps=8,
    )
    update = await _end_agent(state, "backend", summary, trace)
    return {**update, "backend_summary": summary}


async def frontend_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "frontend"):
        return {"cancelled": True}
    task = (
        f"User request:\n{state['user_prompt']}\n\n"
        f"Architecture plan:\n{(state.get('plan') or '')[:3000]}\n\n"
        f"UI/UX design spec:\n{(state.get('design_spec') or '')[:2000]}\n\n"
        f"Backend summary:\n{(state.get('backend_summary') or '')[:1500]}\n\n"
        "Write complete, polished, runnable frontend code. Install npm packages only if package.json requires them."
    )
    summary, trace = await run_agent_with_tools(
        agent_name="frontend",
        model=_model_for(state, "frontend"),
        system_prompt=SYSTEM_PROMPTS["frontend"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "frontend"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["frontend"],
        max_steps=12,
    )
    update = await _end_agent(state, "frontend", summary, trace)
    return {**update, "frontend_summary": summary}


async def testing_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "testing"):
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

    # Run deterministic automated checks directly first
    results = await test_service.run_automated_checks(
        state["project_id"],
        workspace,
        preview_url=preview_url,
        sandbox_provider=state.get("sandbox_provider", "local"),
    )
    passed = bool(results.get("passed"))
    error_context = results.get("error_summary") or ""
    summary = (
        f"Checks executed: {len(results.get('checks', []))} | "
        f"Result: {'PASSED' if passed else 'FAILED'}"
        + (f"\n\n{error_context[:1500]}" if error_context else "")
    )
    update = await _end_agent(state, "testing", summary, [], status="completed" if passed else "failed")
    return {
        **update,
        "test_results": results,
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
        f"Original user request:\n{state['user_prompt']}\n\n"
        f"Error output to diagnose and fix:\n{(state.get('error_context') or 'No explicit error provided — inspect project and test results.')[:6000]}"
    )
    summary, trace = await run_agent_with_tools(
        agent_name="debugging",
        model=_model_for(state, "debugging"),
        system_prompt=SYSTEM_PROMPTS["debugging"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "debugging"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["debugging"],
        max_steps=8,
    )
    update = await _end_agent(state, "debugging", summary, trace)
    return {**update, "debug_summary": summary, "debug_retries": retries}


async def deployment_node(state: AgentState) -> dict[str, Any]:
    if state.get("cancelled") or not await _start_agent(state, "deployment"):
        return {"cancelled": True}
    task = (
        f"Project name: {state.get('project_name')}\n"
        f"User request: {state['user_prompt']}\n"
        f"Verification passed: {state.get('test_passed', False)}\n"
        f"Preview URL: {state.get('preview_url') or 'not started'}\n\n"
        "Call deploy.prepare and git.commit, then provide a concise final release summary."
    )
    summary, trace = await run_agent_with_tools(
        agent_name="deployment",
        model=_model_for(state, "deployment"),
        system_prompt=SYSTEM_PROMPTS["deployment"],
        user_task=task,
        secrets=state["secrets"],
        ctx=_ctx(state, "deployment"),
        allowed_tools=AGENT_TOOL_ALLOWLIST["deployment"],
        max_steps=4,
    )
    update = await _end_agent(state, "deployment", summary, trace)
    return {**update, "deployment_summary": summary, "final_summary": summary}


def route_after_testing(state: AgentState) -> str:
    if state.get("cancelled"):
        return "end"
    if state.get("test_passed"):
        return "deployment"
    if int(state.get("debug_retries", 0)) < int(state.get("max_debug_retries", 3)):
        return "debugging"
    return "deployment"


def route_from_start(state: AgentState) -> str:
    mode = state.get("mode", "build")
    if mode == "debug":
        return "debugging"
    if mode == "test":
        return "testing"
    if mode == "deploy":
        return "deployment"
    return "planner"

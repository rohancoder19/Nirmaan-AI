import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.agents.nodes import (
    backend_node,
    database_node,
    debugging_node,
    deployment_node,
    frontend_node,
    planner_node,
    route_after_testing,
    route_from_start,
    testing_node,
    ui_ux_node,
)
from app.agents.state import AgentState
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.events import emit_project_event
from app.core.mongo import doc_store
from app.core.redis_client import event_broker
from app.llm.provider import pick_available_model, resolve_user_secrets

logger = logging.getLogger(__name__)


def build_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("planner", planner_node)
    graph.add_node("ui_ux", ui_ux_node)
    graph.add_node("database", database_node)
    graph.add_node("backend", backend_node)
    graph.add_node("frontend", frontend_node)
    graph.add_node("testing", testing_node)
    graph.add_node("debugging", debugging_node)
    graph.add_node("deployment", deployment_node)

    graph.set_conditional_entry_point(
        route_from_start,
        {
            "planner": "planner",
            "debugging": "debugging",
            "testing": "testing",
            "deployment": "deployment",
        },
    )
    graph.add_edge("planner", "ui_ux")
    graph.add_edge("ui_ux", "database")
    graph.add_edge("database", "backend")
    graph.add_edge("backend", "frontend")
    graph.add_edge("frontend", "testing")
    graph.add_conditional_edges(
        "testing",
        route_after_testing,
        {
            "debugging": "debugging",
            "deployment": "deployment",
            "end": END,
        },
    )
    graph.add_edge("debugging", "testing")
    graph.add_edge("deployment", END)
    return graph.compile()


compiled_graph = build_agent_graph()


async def execute_autonomous_run(
    *,
    run_id: str,
    project_id: str,
    user_id: str,
    prompt: str,
    mode: str = "build",
    model: Optional[str] = None,
    agent_models: Optional[dict[str, str]] = None,
    auto_preview: bool = True,
    error_context: str = "",
    max_debug_retries: Optional[int] = None,
) -> None:
    from app.models.sql_models import AgentRun, Project

    settings = get_settings()
    await event_broker.clear_flag(f"cancel:{run_id}")

    async with AsyncSessionLocal() as db:
        proj_res = await db.execute(select(Project).where(Project.id == project_id))
        project = proj_res.scalar_one_or_none()
        run_res = await db.execute(select(AgentRun).where(AgentRun.id == run_id))
        run = run_res.scalar_one_or_none()
        if not project or not run:
            return

        secrets = await resolve_user_secrets(db, user_id)
        requested_model = model or project.default_model or settings.default_model
        selected_model, has_key = pick_available_model(requested_model, secrets)

        # Save user message to Mongo/JSONL chat log
        await doc_store.append(
            "chat_messages",
            project_id,
            {"run_id": run_id, "role": "user", "agent": None, "content": prompt},
        )

        if not has_key:
            msg = (
                f"No AI provider API key is configured for `{requested_model}`. "
                "Open **Settings → API Keys** to add your OpenAI, Google Gemini, or Anthropic API key "
                "(or configure a local Ollama model like `ollama/qwen2.5-coder:14b`)."
            )
            run.status = "failed"
            run.error_message = msg
            run.finished_at = datetime.now(timezone.utc)
            project.status = "error"
            await db.commit()
            await doc_store.append(
                "chat_messages",
                project_id,
                {"run_id": run_id, "role": "assistant", "agent": "system", "content": msg},
            )
            await emit_project_event(
                project_id,
                "run_failed",
                {"status": "failed", "error": msg, "message": msg},
                run_id=run_id,
                level="error",
            )
            return

        run.status = "running"
        run.model = selected_model
        project.status = "building"
        await db.commit()

        await emit_project_event(
            project_id,
            "run_started",
            {"run_id": run_id, "mode": mode, "model": selected_model, "message": f"Autonomous {mode} run started ({selected_model})"},
            run_id=run_id,
        )

        initial_state: AgentState = {
            "run_id": run_id,
            "project_id": project_id,
            "project_name": project.name,
            "workspace_path": project.workspace_path,
            "sandbox_provider": project.sandbox_provider,
            "user_prompt": prompt,
            "mode": mode,
            "default_model": selected_model,
            "agent_models": agent_models or {},
            "secrets": secrets,
            "auto_preview": auto_preview,
            "error_context": error_context,
            "iteration": 0,
            "debug_retries": 0,
            "max_debug_retries": max_debug_retries if max_debug_retries is not None else settings.max_debug_retries,
            "cancelled": False,
            "agent_history": [],
        }

        try:
            final_state = await compiled_graph.ainvoke(initial_state)
            cancelled = bool(final_state.get("cancelled")) or await event_broker.is_cancelled(run_id)
            summary = final_state.get("final_summary") or final_state.get("frontend_summary") or final_state.get("debug_summary") or "Run finished."

            run.status = "stopped" if cancelled else "completed"
            run.iteration = int(final_state.get("iteration", 0))
            run.debug_retries = int(final_state.get("debug_retries", 0))
            run.summary = summary
            run.finished_at = datetime.now(timezone.utc)

            if final_state.get("plan"):
                project.plan_json = final_state["plan"]
            if final_state.get("design_spec"):
                project.design_json = final_state["design_spec"]
            if final_state.get("preview_url"):
                project.preview_url = final_state["preview_url"]
                project.preview_port = final_state.get("preview_port")
            project.status = "idle" if cancelled else ("ready" if final_state.get("test_passed", True) else "error")
            await db.commit()

            await doc_store.append(
                "chat_messages",
                project_id,
                {"run_id": run_id, "role": "assistant", "agent": "deployment", "content": summary},
            )
            await emit_project_event(
                project_id,
                "run_completed",
                {
                    "status": run.status,
                    "summary": summary,
                    "test_passed": final_state.get("test_passed"),
                    "preview_url": final_state.get("preview_url"),
                    "message": f"Run {run.status}",
                },
                run_id=run_id,
            )
        except Exception as exc:
            logger.exception("Autonomous run %s failed", run_id)
            err = str(exc)
            run.status = "failed"
            run.error_message = err
            run.finished_at = datetime.now(timezone.utc)
            project.status = "error"
            await db.commit()

            await doc_store.append(
                "chat_messages",
                project_id,
                {"run_id": run_id, "role": "assistant", "agent": "system", "content": f"Autonomous run failed: {err}"},
            )
            await emit_project_event(
                project_id,
                "run_failed",
                {"status": "failed", "error": err, "message": f"Run failed: {err[:200]}"},
                run_id=run_id,
                level="error",
            )

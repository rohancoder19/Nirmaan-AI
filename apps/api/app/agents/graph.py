import json
import logging
from datetime import datetime, timezone
from typing import Optional

from langgraph.graph import END, StateGraph
from sqlalchemy import select

from app.agents.nodes import (
    debugging_node,
    deployment_node,
    engineering_stage_node,
    orchestrator_node,
    planning_stage_node,
    quality_stage_node,
    route_after_orchestrator,
    route_after_testing,
    testing_node,
)
from app.agents.state import AgentState
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.events import emit_project_event
from app.core.mongo import doc_store
from app.core.redis_client import event_broker
from app.llm.provider import pick_available_model, resolve_user_secrets
from app.services import memory_service

logger = logging.getLogger(__name__)


def build_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("orchestrator", orchestrator_node)
    graph.add_node("planning_stage", planning_stage_node)
    graph.add_node("engineering_stage", engineering_stage_node)
    graph.add_node("testing", testing_node)
    graph.add_node("debugging", debugging_node)
    graph.add_node("quality_stage", quality_stage_node)
    graph.add_node("deployment", deployment_node)

    graph.set_entry_point("orchestrator")
    graph.add_conditional_edges(
        "orchestrator",
        route_after_orchestrator,
        {
            "planning_stage": "planning_stage",
            "debugging": "debugging",
            "testing": "testing",
            "quality_stage": "quality_stage",
            "end": END,
        },
    )
    graph.add_edge("planning_stage", "engineering_stage")
    graph.add_edge("engineering_stage", "testing")
    graph.add_conditional_edges(
        "testing",
        route_after_testing,
        {
            "debugging": "debugging",
            "quality_stage": "quality_stage",
            "end": END,
        },
    )
    graph.add_edge("debugging", "testing")
    graph.add_edge("quality_stage", "deployment")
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
    token_budget: Optional[int] = None,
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

        await doc_store.append(
            "chat_messages",
            project_id,
            {"run_id": run_id, "role": "user", "agent": None, "content": prompt},
        )

        if not has_key:
            msg = (
                f"No AI provider API key is configured for `{requested_model}`. "
                "Open **Settings → API Keys** to add your OpenAI, Google Gemini, or Anthropic API key."
            )
            run.status = "failed"
            run.error_message = msg
            run.finished_at = datetime.now(timezone.utc)
            project.status = "error"
            await db.commit()
            await emit_project_event(project_id, "run_failed", {"status": "failed", "error": msg, "message": msg}, run_id=run_id, level="error")
            return

        budget = token_budget or run.token_budget or settings.default_token_budget
        run.status = "running"
        run.model = selected_model
        run.token_budget = budget
        project.status = "building"
        await db.commit()

        await emit_project_event(
            project_id,
            "run_started",
            {"run_id": run_id, "mode": mode, "model": selected_model, "token_budget": budget, "message": f"Master Orchestrator started ({mode}, {selected_model})"},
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
            "tokens_used": 0,
            "token_budget": budget,
            "cancelled": False,
            "agent_history": [],
        }

        try:
            final_state = await compiled_graph.ainvoke(initial_state)
            cancelled = bool(final_state.get("cancelled")) or await event_broker.is_cancelled(run_id)
            summary = final_state.get("final_summary") or final_state.get("frontend_summary") or final_state.get("debug_summary") or "Run finished."
            selected_agents = final_state.get("selected_agents") or []
            comp = final_state.get("completeness_report") or {}
            tests_ran = bool((final_state.get("test_results") or {}).get("checks"))
            test_passed = bool(final_state.get("test_passed")) if tests_ran else False
            comp_passed = bool(comp.get("passed", test_passed))
            err_ctx = (final_state.get("error_context") or "").strip()

            # Strict, truthful project completion status (never confuse agent finish with working project!)
            if cancelled:
                proj_status = "cancelled"
                run_status = "stopped"
            elif test_passed and comp_passed:
                proj_status = "completed"
                run_status = "completed"
            elif comp.get("total_files", 0) > 1:
                proj_status = "partially_completed"
                run_status = "completed"
            else:
                proj_status = "failed"
                run_status = "failed"

            run.status = run_status
            run.iteration = int(final_state.get("iteration", 0))
            run.debug_retries = int(final_state.get("debug_retries", 0))
            run.tokens_used = int(final_state.get("tokens_used", 0))
            run.selected_agents_json = json.dumps(selected_agents)
            run.checkpoint_json = json.dumps(
                {
                    "selected_agents": selected_agents,
                    "test_passed": test_passed,
                    "completeness_passed": comp_passed,
                    "project_status": proj_status,
                    "error_context": err_ctx[:2000],
                }
            )
            # Append truthful verification status report to final chat message
            report_lines = [
                f"**Project Status:** `{proj_status.upper()}`",
                f"**Verification:** {'PASSED' if (test_passed and comp_passed) else 'NEEDS ATTENTION'}",
            ]
            if final_state.get("preview_url"):
                report_lines.append(f"**Live Preview:** {final_state['preview_url']}")
            if err_ctx and proj_status != "completed":
                report_lines.append(f"**Remaining Issues:**\n{err_ctx[:800]}")
            final_report = f"{summary}\n\n---\n" + "\n".join(report_lines)

            run.summary = final_report
            run.finished_at = datetime.now(timezone.utc)

            if final_state.get("plan"):
                project.plan_json = final_state["plan"]
            if final_state.get("design_spec"):
                project.design_json = final_state["design_spec"]
            if final_state.get("preview_url"):
                project.preview_url = final_state["preview_url"]
                project.preview_port = final_state.get("preview_port")
            project.status = proj_status
            await db.commit()

            await memory_service.upsert_memory(db, project_id, "modification", f"run_{run_id[:8]}", final_report[:800])
            await memory_service.record_audit(
                db,
                action=f"agent_run_{proj_status}",
                user_id=user_id,
                project_id=project_id,
                details=f"mode={mode} agents={selected_agents} tokens={run.tokens_used}",
            )

            await doc_store.append(
                "chat_messages",
                project_id,
                {"run_id": run_id, "role": "assistant", "agent": "orchestrator", "content": final_report},
            )
            await emit_project_event(
                project_id,
                "run_completed",
                {
                    "status": proj_status,
                    "summary": final_report,
                    "selected_agents": selected_agents,
                    "tokens_used": run.tokens_used,
                    "token_budget": run.token_budget,
                    "test_passed": test_passed,
                    "completeness_passed": comp_passed,
                    "preview_url": final_state.get("preview_url"),
                    "message": f"Project {proj_status.replace('_', ' ')} ({run.tokens_used} tokens)",
                },
                run_id=run_id,
            )
        except Exception as exc:
            logger.exception("Autonomous run %s failed", run_id)
            raw_err = str(exc)
            lower_err = raw_err.lower()
            if "429" in lower_err or "resource_exhausted" in lower_err or "rate limit" in lower_err:
                err = (
                    "AI provider rate limit hit (429 Free Tier quota exhausted even after automatic retries). "
                    "Wait ~30 seconds and click Retry / Resume, or add an OpenAI / Anthropic / paid Gemini key in Settings."
                )
            elif "503" in lower_err or "unavailable" in lower_err or "high demand" in lower_err:
                err = (
                    "AI model is temporarily overloaded (503 Service Unavailable) even after retrying fallback models. "
                    "Switch model in the top dropdown or retry in a moment."
                )
            else:
                err = raw_err
            run.status = "failed"
            run.error_message = err
            run.finished_at = datetime.now(timezone.utc)
            project.status = "error"
            await db.commit()
            await memory_service.record_audit(db, action="agent_run_failed", user_id=user_id, project_id=project_id, details=err[:500])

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

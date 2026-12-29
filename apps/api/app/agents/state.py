from typing import Any, Optional, TypedDict


class AgentState(TypedDict, total=False):
    run_id: str
    project_id: str
    project_name: str
    workspace_path: str
    sandbox_provider: str
    user_prompt: str
    mode: str  # auto|build|modify|debug|test|review|security|deploy
    default_model: str
    agent_models: dict[str, str]
    secrets: dict[str, dict[str, str]]
    auto_preview: bool

    # Dynamic orchestration
    selected_agents: list[str]
    orchestrator_plan: str
    project_memory: str
    retrieved_context: list[dict[str, Any]]

    # Shared artifacts produced across specialized agents
    existing_files: list[str]
    project_spec: dict[str, Any]
    blueprint_match: Optional[dict[str, Any]]
    requirements_spec: str
    plan: str
    architecture_spec: str
    design_spec: str
    database_summary: str
    backend_summary: str
    api_integration_summary: str
    frontend_summary: str
    completeness_report: dict[str, Any]
    test_results: dict[str, Any]
    test_passed: bool
    api_checks_passed: bool
    error_context: str
    debug_summary: str
    security_report: str
    code_review_report: str
    deployment_summary: str
    preview_url: Optional[str]
    preview_port: Optional[int]
    final_status: str  # completed|partially_completed|failed|cancelled

    # Budgets & control
    iteration: int
    debug_retries: int
    max_debug_retries: int
    tokens_used: int
    token_budget: int
    cancelled: bool
    final_summary: str
    agent_history: list[dict[str, Any]]

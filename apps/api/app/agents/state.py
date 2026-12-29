from typing import Any, Optional, TypedDict


class AgentState(TypedDict, total=False):
    run_id: str
    project_id: str
    project_name: str
    workspace_path: str
    sandbox_provider: str
    user_prompt: str
    mode: str  # build|modify|debug|test|deploy
    default_model: str
    agent_models: dict[str, str]
    secrets: dict[str, dict[str, str]]
    auto_preview: bool

    # Shared artifacts produced across agents
    existing_files: list[str]
    plan: str
    design_spec: str
    database_summary: str
    backend_summary: str
    frontend_summary: str
    test_results: dict[str, Any]
    test_passed: bool
    error_context: str
    debug_summary: str
    deployment_summary: str
    preview_url: Optional[str]
    preview_port: Optional[int]

    # Control counters
    iteration: int
    debug_retries: int
    max_debug_retries: int
    cancelled: bool
    final_summary: str
    agent_history: list[dict[str, Any]]

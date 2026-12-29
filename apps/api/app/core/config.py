from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), ".env"],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Nirmaan AI"
    secret_key: str = "nirmaan-dev-secret-change-in-production-64-chars-minimum-please"
    access_token_expire_minutes: int = 60 * 24 * 7
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    runner_url: str = "http://localhost:8010"
    runner_secret: str = "change-this-runner-secret"
    workspaces_dir: str = str(ROOT_DIR / "workspaces")
    data_dir: str = str(ROOT_DIR / "data")

    # Databases
    database_url: str = f"sqlite+aiosqlite:///{(ROOT_DIR / 'data' / 'nirmaan.db').as_posix()}"
    mongodb_uri: str = ""
    mongodb_db_name: str = "nirmaan_ai"
    redis_url: str = ""

    # AI Providers
    default_model: str = "openai/gpt-4o-mini"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    litellm_api_base: str = ""
    litellm_api_key: str = ""
    ollama_api_base: str = "http://localhost:11434"

    # Per-agent overrides
    model_planner: Optional[str] = None
    model_ui_ux: Optional[str] = None
    model_frontend: Optional[str] = None
    model_backend: Optional[str] = None
    model_database: Optional[str] = None
    model_testing: Optional[str] = None
    model_debugging: Optional[str] = None
    model_deployment: Optional[str] = None

    # Autonomous loop limits
    max_agent_iterations: int = 24
    max_debug_retries: int = 3
    default_token_budget: int = 200_000
    command_timeout_seconds: int = 120
    require_ws_auth: bool = True
    rate_limit_per_minute: int = 180
    auth_rate_limit_per_minute: int = 30

    # Sandbox
    sandbox_provider: str = "local"
    docker_sandbox_image: str = "nirmaan-sandbox:latest"
    e2b_api_key: str = ""
    daytona_api_key: str = ""
    daytona_api_url: str = "https://app.daytona.io/api"

    # GitHub & Deploy
    github_token: str = ""
    github_default_visibility: str = "private"
    vercel_token: str = ""
    railway_token: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def workspaces_path(self) -> Path:
        p = Path(self.workspaces_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()

    def get_agent_model(self, agent_name: str, fallback: Optional[str] = None) -> str:
        override = getattr(self, f"model_{agent_name}", None)
        return override or fallback or self.default_model


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.app_env.lower() == "production":
        if "change-in-production" in s.secret_key or len(s.secret_key) < 32:
            raise RuntimeError("SECRET_KEY must be set to a strong >=32 char random secret in production.")
        if s.runner_secret in ("", "change-this-runner-secret"):
            raise RuntimeError("RUNNER_SECRET must be set to a strong random secret in production.")
    s.workspaces_path
    s.data_path
    return s

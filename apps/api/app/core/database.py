from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_async_engine(
    settings.database_url,
    echo=False,
    future=True,
    pool_pre_ping=True,
    connect_args=connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def init_db() -> None:
    from sqlalchemy import text
    from app.models import sql_models  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Lightweight additive column migration for existing SQLite databases
        if settings.database_url.startswith("sqlite"):
            cols = await conn.execute(text("PRAGMA table_info(agent_runs)"))
            existing = {row[1] for row in cols.fetchall()}
            migrations = [
                ("selected_agents_json", "TEXT"),
                ("checkpoint_json", "TEXT"),
                ("tokens_used", "INTEGER DEFAULT 0"),
                ("token_budget", "INTEGER DEFAULT 200000"),
            ]
            for col_name, col_def in migrations:
                if col_name not in existing:
                    await conn.execute(text(f"ALTER TABLE agent_runs ADD COLUMN {col_name} {col_def}"))


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session

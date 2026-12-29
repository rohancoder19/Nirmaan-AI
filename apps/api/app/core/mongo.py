import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class DocumentStore:
    """MongoDB document store (motor) with automatic JSONL fallback for zero-config local dev."""

    def __init__(self) -> None:
        self._client = None
        self._db = None
        self._use_mongo = False
        self._fallback_dir: Optional[Path] = None

    async def connect(self) -> None:
        settings = get_settings()
        self._fallback_dir = settings.data_path / "doc_store"
        self._fallback_dir.mkdir(parents=True, exist_ok=True)

        if not settings.mongodb_uri:
            logger.info("MONGODB_URI not set — using local JSONL document store fallback.")
            self._use_mongo = False
            return

        try:
            from motor.motor_asyncio import AsyncIOMotorClient

            client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
            await client.admin.command("ping")
            self._client = client
            self._db = client[settings.mongodb_db_name]
            self._use_mongo = True
            logger.info("Connected to MongoDB (%s).", settings.mongodb_db_name)
        except Exception as exc:
            logger.warning("MongoDB unavailable (%s) — falling back to local JSONL store.", exc)
            self._use_mongo = False

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    @property
    def backend_name(self) -> str:
        return "mongodb" if self._use_mongo else "local_jsonl"

    def _file_for(self, collection: str, project_id: str) -> Path:
        if self._fallback_dir is None:
            self._fallback_dir = get_settings().data_path / "doc_store"
            self._fallback_dir.mkdir(parents=True, exist_ok=True)
        safe_col = "".join(c for c in collection if c.isalnum() or c == "_")
        safe_pid = "".join(c for c in project_id if c.isalnum() or c in "-_")
        col_dir = self._fallback_dir / safe_col
        col_dir.mkdir(parents=True, exist_ok=True)
        return col_dir / f"{safe_pid}.jsonl"

    async def append(self, collection: str, project_id: str, doc: dict[str, Any]) -> dict[str, Any]:
        record = {
            "_id": doc.get("_id") or str(uuid.uuid4()),
            "project_id": project_id,
            "timestamp": doc.get("timestamp") or datetime.now(timezone.utc).isoformat(),
            **doc,
        }
        if self._use_mongo and self._db is not None:
            await self._db[collection].insert_one(dict(record))
        else:
            path = self._file_for(collection, project_id)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, default=str) + "\n")
        return record

    async def list_by_project(
        self, collection: str, project_id: str, limit: int = 200, run_id: Optional[str] = None
    ) -> list[dict[str, Any]]:
        if self._use_mongo and self._db is not None:
            query: dict[str, Any] = {"project_id": project_id}
            if run_id:
                query["run_id"] = run_id
            cursor = self._db[collection].find(query).sort("timestamp", 1).limit(limit)
            docs = await cursor.to_list(length=limit)
            for d in docs:
                d["_id"] = str(d["_id"])
            return docs

        path = self._file_for(collection, project_id)
        if not path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                    if run_id and item.get("run_id") != run_id:
                        continue
                    rows.append(item)
                except json.JSONDecodeError:
                    continue
        return rows[-limit:]

    async def delete_project_docs(self, collection: str, project_id: str) -> None:
        if self._use_mongo and self._db is not None:
            await self._db[collection].delete_many({"project_id": project_id})
            return
        path = self._file_for(collection, project_id)
        if path.exists():
            path.unlink()


doc_store = DocumentStore()

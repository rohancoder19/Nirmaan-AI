import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sql_models import AuditLog, ProjectMemory
from app.services.file_service import list_flat_files


_STOPWORDS = {
    "the", "and", "for", "with", "this", "that", "from", "into", "your", "are", "was", "have", "has",
    "not", "but", "can", "will", "all", "new", "use", "using", "make", "add", "build", "create",
}


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-zA-Z0-9_]{2,}", text.lower()) if t not in _STOPWORDS]


def retrieve_relevant_files(workspace: Path, query: str, top_k: int = 8) -> list[dict[str, Any]]:
    """Lightweight BM25/TF-IDF semantic-style code retriever (zero external vector DB required)."""
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []
    root = workspace.resolve()
    files = list_flat_files(root, limit=300)
    docs: list[tuple[str, Counter[str], str]] = []
    df: Counter[str] = Counter()

    for rel in files:
        full = root / rel
        if full.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".ico", ".zip", ".woff2", ".lock"}:
            continue
        try:
            if full.stat().st_size > 256_000:
                continue
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        toks = _tokenize(rel.replace("/", " ") + " " + text[:15000])
        if not toks:
            continue
        counts = Counter(toks)
        docs.append((rel, counts, text))
        for tok in set(q_tokens):
            if counts[tok] > 0:
                df[tok] += 1

    n_docs = max(len(docs), 1)
    scored: list[dict[str, Any]] = []
    for rel, counts, text in docs:
        score = 0.0
        for tok in q_tokens:
            tf = counts[tok]
            if tf <= 0:
                continue
            idf = math.log((n_docs + 1) / (df[tok] + 1)) + 1.0
            path_boost = 1.8 if tok in rel.lower() else 1.0
            score += (1.0 + math.log(tf)) * idf * path_boost
        if score > 0:
            scored.append({"path": rel, "score": round(score, 3), "preview": text[:600]})

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


async def upsert_memory(
    db: AsyncSession,
    project_id: str,
    category: str,
    key: str,
    value: str,
) -> ProjectMemory:
    res = await db.execute(
        select(ProjectMemory).where(
            ProjectMemory.project_id == project_id,
            ProjectMemory.category == category,
            ProjectMemory.key == key[:120],
        )
    )
    row = res.scalar_one_or_none()
    if row:
        row.value = value[:8000]
    else:
        row = ProjectMemory(
            project_id=project_id,
            category=category[:48],
            key=key[:120],
            value=value[:8000],
        )
        db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def list_memory(db: AsyncSession, project_id: str, limit: int = 50) -> list[ProjectMemory]:
    res = await db.execute(
        select(ProjectMemory)
        .where(ProjectMemory.project_id == project_id)
        .order_by(desc(ProjectMemory.updated_at))
        .limit(limit)
    )
    return list(res.scalars().all())


async def format_memory_context(db: AsyncSession, project_id: str, max_chars: int = 3500) -> str:
    items = await list_memory(db, project_id, limit=30)
    if not items:
        return "No saved project memory yet."
    lines = [f"- [{m.category}] {m.key}: {m.value[:350]}" for m in items]
    return "\n".join(lines)[:max_chars]


async def record_audit(
    db: AsyncSession,
    *,
    action: str,
    user_id: Optional[str] = None,
    project_id: Optional[str] = None,
    details: str = "",
    ip_address: Optional[str] = None,
) -> None:
    try:
        log = AuditLog(
            user_id=user_id,
            project_id=project_id,
            action=action[:80],
            details=details[:2000],
            ip_address=ip_address,
        )
        db.add(log)
        await db.commit()
    except Exception:
        await db.rollback()

import asyncio
import json
import logging
from typing import Any, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EventBroker:
    """Redis pub/sub & cache wrapper with in-memory fallback for zero-config local dev."""

    def __init__(self) -> None:
        self._redis = None
        self._use_redis = False
        self._local_cache: dict[str, str] = {}
        self._subscribers: dict[str, set[asyncio.Queue]] = {}
        self._cancel_flags: set[str] = set()

    async def connect(self) -> None:
        settings = get_settings()
        if not settings.redis_url:
            logger.info("REDIS_URL not set — using in-memory pub/sub and cache fallback.")
            self._use_redis = False
            return
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2)
            await client.ping()
            self._redis = client
            self._use_redis = True
            logger.info("Connected to Redis.")
        except Exception as exc:
            logger.warning("Redis unavailable (%s) — falling back to in-memory broker.", exc)
            self._use_redis = False

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    @property
    def backend_name(self) -> str:
        return "redis" if self._use_redis else "in_memory"

    def subscribe_local(self, channel: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._subscribers.setdefault(channel, set()).add(q)
        return q

    def unsubscribe_local(self, channel: str, q: asyncio.Queue) -> None:
        subs = self._subscribers.get(channel)
        if subs and q in subs:
            subs.remove(q)
            if not subs:
                self._subscribers.pop(channel, None)

    async def publish(self, channel: str, event: dict[str, Any]) -> None:
        payload = json.dumps(event, default=str)
        # Always fan out to in-process WebSocket queues for low latency
        for q in list(self._subscribers.get(channel, ())):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except Exception:
                    pass
        if self._use_redis and self._redis is not None:
            try:
                await self._redis.publish(channel, payload)
            except Exception as exc:
                logger.debug("Redis publish error: %s", exc)

    async def set_flag(self, key: str, value: str = "1", ttl: int = 3600) -> None:
        if self._use_redis and self._redis is not None:
            await self._redis.set(key, value, ex=ttl)
        else:
            self._local_cache[key] = value
            if key.startswith("cancel:"):
                self._cancel_flags.add(key)

    async def get_flag(self, key: str) -> Optional[str]:
        if self._use_redis and self._redis is not None:
            return await self._redis.get(key)
        return self._local_cache.get(key)

    async def clear_flag(self, key: str) -> None:
        if self._use_redis and self._redis is not None:
            await self._redis.delete(key)
        else:
            self._local_cache.pop(key, None)
            self._cancel_flags.discard(key)

    async def is_cancelled(self, run_id: str) -> bool:
        val = await self.get_flag(f"cancel:{run_id}")
        return val == "1"


event_broker = EventBroker()

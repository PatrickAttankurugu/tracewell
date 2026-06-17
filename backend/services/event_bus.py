"""Redis-backed pub/sub event bus for streaming live investigation progress.

The investigation runs in a FastAPI BackgroundTask (one process/worker) while the
client's WebSocket may be served by another worker. An in-process callback can't
bridge that gap, so progress events are published to a Redis channel per
investigation and every WebSocket subscriber relays them to its client. This is the
same fan-out pattern used for real-time dashboards at scale.
"""
import json
import logging
from typing import Any, AsyncIterator

import redis.asyncio as aioredis

from backend.config import settings

logger = logging.getLogger(__name__)

_redis: aioredis.Redis | None = None


def _client() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


def _channel(investigation_id: str) -> str:
    return f"investigation:{investigation_id}:events"


async def publish_event(investigation_id: str, event: dict[str, Any]) -> None:
    """Publish a progress event. Never raises — a telemetry failure must not
    abort the investigation itself."""
    try:
        await _client().publish(_channel(investigation_id), json.dumps(event, default=str))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"event_bus publish failed for {investigation_id}: {e}")


async def subscribe_events(investigation_id: str) -> AsyncIterator[dict[str, Any]]:
    """Yield events for an investigation until the caller stops iterating."""
    pubsub = _client().pubsub()
    await pubsub.subscribe(_channel(investigation_id))
    try:
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue
            try:
                yield json.loads(message["data"])
            except (json.JSONDecodeError, TypeError):
                continue
    finally:
        await pubsub.unsubscribe(_channel(investigation_id))
        await pubsub.aclose()

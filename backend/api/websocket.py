import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.services.event_bus import subscribe_events

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/investigations/{investigation_id}")
async def investigation_websocket(websocket: WebSocket, investigation_id: UUID):
    """Stream live agent-by-agent progress for an investigation.

    Relays events published to the Redis bus by the investigation runner. The
    client receives a JSON message each time an agent starts/completes, plus a
    terminal 'investigation_complete' event."""
    await websocket.accept()
    inv_id = str(investigation_id)

    async def relay():
        async for event in subscribe_events(inv_id):
            await websocket.send_json(event)
            if event.get("type") == "investigation_complete":
                break

    relay_task = asyncio.create_task(relay())
    try:
        # Keep the socket open; also drain client pings so disconnects are detected.
        while not relay_task.done():
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
    except WebSocketDisconnect:
        pass
    finally:
        relay_task.cancel()

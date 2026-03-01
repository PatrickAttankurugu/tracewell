import json
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["WebSocket"])


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, investigation_id: str, websocket: WebSocket):
        await websocket.accept()
        if investigation_id not in self.active_connections:
            self.active_connections[investigation_id] = []
        self.active_connections[investigation_id].append(websocket)

    def disconnect(self, investigation_id: str, websocket: WebSocket):
        if investigation_id in self.active_connections:
            self.active_connections[investigation_id].remove(websocket)
            if not self.active_connections[investigation_id]:
                del self.active_connections[investigation_id]

    async def broadcast(self, investigation_id: str, message: dict):
        if investigation_id in self.active_connections:
            for connection in self.active_connections[investigation_id]:
                await connection.send_text(json.dumps(message))


manager = ConnectionManager()


@router.websocket("/ws/investigations/{investigation_id}")
async def investigation_websocket(websocket: WebSocket, investigation_id: UUID):
    inv_id = str(investigation_id)
    await manager.connect(inv_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(inv_id, websocket)

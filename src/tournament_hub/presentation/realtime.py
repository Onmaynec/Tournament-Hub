from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket


class SocketHub:
    def __init__(self) -> None:
        self.connections: dict[UUID, set[WebSocket]] = defaultdict(set)

    async def connect(self, tournament_id: UUID, socket: WebSocket) -> None:
        await socket.accept()
        self.connections[tournament_id].add(socket)

    def disconnect(self, tournament_id: UUID, socket: WebSocket) -> None:
        self.connections[tournament_id].discard(socket)

    async def publish(self, tournament_id: UUID, event: str, payload: dict[str, object]) -> None:
        for socket in tuple(self.connections[tournament_id]):
            try:
                await socket.send_json({"event": event, "payload": payload})
            except RuntimeError:
                self.disconnect(tournament_id, socket)


hub = SocketHub()

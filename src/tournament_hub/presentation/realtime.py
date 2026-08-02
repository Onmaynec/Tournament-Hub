from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket


class SocketHub:
    def __init__(self) -> None:
        self.connections: dict[UUID, set[WebSocket]] = defaultdict(set)
        self.match_connections: dict[UUID, set[WebSocket]] = defaultdict(set)

    async def connect(self, tournament_id: UUID, socket: WebSocket) -> None:
        await socket.accept()
        self.connections[tournament_id].add(socket)

    def disconnect(self, tournament_id: UUID, socket: WebSocket) -> None:
        self.connections[tournament_id].discard(socket)

    async def connect_match(self, match_id: UUID, socket: WebSocket) -> None:
        await socket.accept()
        self.match_connections[match_id].add(socket)

    def disconnect_match(self, match_id: UUID, socket: WebSocket) -> None:
        self.match_connections[match_id].discard(socket)

    async def _broadcast(
        self,
        sockets: set[WebSocket],
        event: str,
        payload: dict[str, object],
    ) -> None:
        for socket in tuple(sockets):
            try:
                await socket.send_json({"event": event, "payload": payload})
            except RuntimeError:
                sockets.discard(socket)

    async def publish_match(
        self,
        match_id: UUID,
        event: str,
        payload: dict[str, object],
    ) -> None:
        await self._broadcast(self.match_connections[match_id], event, payload)

    async def publish(self, tournament_id: UUID, event: str, payload: dict[str, object]) -> None:
        await self._broadcast(self.connections[tournament_id], event, payload)
        raw_match_id = payload.get("id")
        if not isinstance(raw_match_id, str):
            return
        try:
            match_id = UUID(raw_match_id)
        except ValueError:
            return
        await self.publish_match(match_id, event, payload)


hub = SocketHub()

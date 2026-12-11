"""Session lifecycle: the room state machine seen in the vendor logs.

    create room -> login room -> session_connect -> streaming -> exit/clear room

Only the ordering and the event names are evidence-backed. Payloads are passed
through, because their schema is not yet known.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from .constants import ROLES
from .signal import SignalChannel


class SessionError(RuntimeError):
    pass


STATE_CREATING = "creating"
STATE_CREATED = "created"
STATE_JOINING = "joining"
STATE_CONNECTED = "connected"
STATE_CLOSED = "closed"
STATE_FAILED = "failed"


@dataclass
class SessionRecord:
    id: str
    role: str
    state: str = STATE_CREATING
    room_id: str | None = None
    created_at: float = field(default_factory=time.time)
    payload: dict[str, Any] = field(default_factory=dict)
    last_event: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "state": self.state,
            "roomId": self.room_id,
            "createdAt": self.created_at,
            "lastEvent": self.last_event,
        }


Listener = Callable[[dict[str, Any]], Awaitable[None] | None]


class SessionManager:
    def __init__(
        self,
        *,
        signal_url: str | None = None,
        token: str | None = None,
        reconnect_key: str | None = None,
    ) -> None:
        self.signal_url = signal_url
        self.token = token
        self.reconnect_key = reconnect_key
        self.sessions: dict[str, SessionRecord] = {}
        self._channel: SignalChannel | None = None
        self._listeners: list[Listener] = []

    # -- listeners ---------------------------------------------------------

    def subscribe(self, listener: Listener) -> None:
        self._listeners.append(listener)

    async def _publish(self, message: dict[str, Any]) -> None:
        for cb in list(self._listeners):
            result = cb(message)
            if hasattr(result, "__await__"):
                await result  # type: ignore[union-attr]

    # -- channel -----------------------------------------------------------

    async def channel(self) -> SignalChannel:
        if self._channel is not None:
            return self._channel
        if not self.signal_url or not self.token:
            raise SessionError(
                "signal channel not configured: set UU_SIGNAL_URL and UU_TOKEN, "
                "or pass them to SessionManager"
            )
        channel = SignalChannel(
            self.signal_url,
            self.token,
            reconnect_key=self.reconnect_key,
            controlling=True,
        )
        channel.on_event(self._on_event)
        await channel.connect()
        self._channel = channel
        return channel

    async def _on_event(self, name: str, data: Any) -> None:
        payload = data if isinstance(data, dict) else {"data": data}
        for record in self.sessions.values():
            if record.state == STATE_CLOSED:
                continue
            if name == "room_info":
                record.room_id = payload.get("room_id", record.room_id)
                record.state = STATE_CONNECTED
            elif name == "session_connect":
                record.state = STATE_JOINING
            elif name == "room":
                if record.state == STATE_CREATING:
                    record.state = STATE_CREATED
                record.room_id = payload.get("room_id", record.room_id)
            elif name in ("leave", "released"):
                record.state = STATE_CLOSED
            record.last_event = {"name": name, "at": time.time()}
        await self._publish({"type": "signal", "name": name, "args": payload})

    # -- operations --------------------------------------------------------

    async def create(
        self,
        *,
        role: str = ROLES["controlled"],
        room_number: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> SessionRecord:
        if role not in ROLES.values():
            raise SessionError(f"invalid role: {role}")
        channel = await self.channel()
        record = SessionRecord(id=str(uuid.uuid4()), role=role)
        record.payload = {"role": role}
        if room_number:
            record.payload["room_number"] = room_number
        if extra:
            record.payload.update(extra)
        self.sessions[record.id] = record
        await channel.emit("session_create", record.payload)
        await self._publish({"type": "session", "session": record.to_dict()})
        return record

    async def join(
        self, session_id: str, *, room_id: str | None = None, extra: dict[str, Any] | None = None
    ) -> SessionRecord:
        record = self.sessions.get(session_id)
        if record is None:
            raise SessionError(f"unknown session: {session_id}")
        channel = await self.channel()
        record.state = STATE_JOINING
        payload: dict[str, Any] = {"room_id": room_id or record.room_id}
        if extra:
            payload.update(extra)
        await channel.emit("session_connect", payload)
        await self._publish({"type": "session", "session": record.to_dict()})
        return record

    async def leave(self, session_id: str) -> SessionRecord:
        record = self.sessions.get(session_id)
        if record is None:
            raise SessionError(f"unknown session: {session_id}")
        channel = await self.channel()
        await channel.emit("leave", {})
        record.state = STATE_CLOSED
        await self._publish({"type": "session", "session": record.to_dict()})
        return record

    def list(self) -> list[SessionRecord]:
        return list(self.sessions.values())

    def get(self, session_id: str) -> SessionRecord | None:
        return self.sessions.get(session_id)

    async def close(self) -> None:
        if self._channel is not None:
            await self._channel.close()
            self._channel = None
        for record in self.sessions.values():
            record.state = STATE_CLOSED

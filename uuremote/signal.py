"""Signal channel: Socket.IO v5 / Engine.IO v4 over WebSocket.

Evidence: ``WebSocket++/0.8.2``, ``?EIO=4&transport=websocket`` and the
ControllerSignalConnection / ControlledSignalConnection symbols in
``streamer.dll``; headers ``X-NRD-AUTH``, ``X-NRD-RECONN-KEY``,
``X-NRD-CONTROLLING``.

The Socket.IO event payload schemas are **not** known yet. This module exposes
the transport with the correct headers and lets callers send the known event
names with their own payloads.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import socketio

from .constants import HEADERS, SIGNAL_EVENTS

EventHandler = Callable[[str, Any], Awaitable[None] | None]


class SignalError(RuntimeError):
    pass


class SignalChannel:
    def __init__(
        self,
        url: str,
        token: str,
        *,
        reconnect_key: str | None = None,
        controlling: bool = False,
        timeout: float = 15.0,
    ) -> None:
        if not url:
            raise SignalError("signal url is required")
        if not token:
            raise SignalError("signal token is required")

        self.url = url
        self.timeout = timeout
        self._headers = {HEADERS["auth"]: token}
        if reconnect_key:
            self._headers[HEADERS["reconnect_key"]] = reconnect_key
        if controlling:
            self._headers[HEADERS["controlling"]] = "1"

        self.sio = socketio.AsyncClient(reconnection=True, reconnection_delay=1)
        self._handlers: list[EventHandler] = []
        self._connected = asyncio.Event()
        self._last_error: str | None = None

        self.sio.on("connect", self._on_connect)
        self.sio.on("disconnect", self._on_disconnect)
        self.sio.on("connect_error", self._on_connect_error)
        for name in SIGNAL_EVENTS:
            self.sio.on(name, self._make_handler(name))

    # -- lifecycle ---------------------------------------------------------

    async def connect(self) -> None:
        try:
            await self.sio.connect(
                self.url,
                headers=self._headers,
                transports=["websocket"],
                wait_timeout=self.timeout,
            )
        except Exception as exc:  # socketio raises its own exception types
            raise SignalError(f"signal connect failed: {exc}") from exc
        self._connected.set()

    async def close(self) -> None:
        if self.sio.connected:
            await self.sio.disconnect()

    @property
    def sid(self) -> str | None:
        return self.sio.get_sid()

    @property
    def last_error(self) -> str | None:
        return self._last_error

    # -- events ------------------------------------------------------------

    def on_event(self, handler: EventHandler) -> None:
        self._handlers.append(handler)

    def _make_handler(self, name: str):
        async def handler(data: Any = None) -> None:
            for cb in list(self._handlers):
                result = cb(name, data)
                if asyncio.iscoroutine(result):
                    await result

        return handler

    async def _on_connect(self) -> None:
        self._connected.set()

    async def _on_disconnect(self, *args: Any) -> None:
        self._connected.clear()

    async def _on_connect_error(self, data: Any) -> None:
        self._last_error = str(data)

    # -- sending -----------------------------------------------------------

    async def emit(self, name: str, payload: Any = None) -> None:
        await self.sio.emit(name, payload if payload is not None else {})

    async def emit_with_ack(self, name: str, payload: Any = None, timeout: float | None = None) -> Any:
        return await self.sio.call(name, payload if payload is not None else {}, timeout=timeout or self.timeout)

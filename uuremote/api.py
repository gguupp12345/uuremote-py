"""FastAPI surface.

The routes mirror the vendor's control plane one-to-one, so callers can drive
every function the client exposes without touching the vendor UI:

    auth      POST /v1/auth/ticket, GET /v1/me
    devices   GET  /v1/devices, GET /v1/devices/{id}/lan
              POST /v1/devices/{id}/{rpc,wol,shutdown,reboot-bios}
    sessions  POST /v1/sessions, GET /v1/sessions, GET /v1/sessions/{id}
              POST /v1/sessions/{id}/join, DELETE /v1/sessions/{id}
    meta      GET  /v1/health, /v1/capabilities, /v1/constants
    events    WS   /v1/events
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import Config
from .constants import ALPN_MIX_KCP, ALPN_QUIC, PRODUCT_CODE, ROLES, SIGNAL_EVENTS
from .features import AuthApi, DeviceApi
from .sessions import SessionError, SessionManager
from .transport.quic import quic_status, selftest
from .upstream import UpstreamClient, UpstreamError


class RpcBody(BaseModel):
    p: str = Field(..., description="check_router_wol | shutdown | reboot_bios")
    data: dict[str, Any] | None = None
    needResponse: bool = False


class CreateSessionBody(BaseModel):
    role: str = ROLES["controlled"]
    roomNumber: str | None = None
    extra: dict[str, Any] | None = None


class JoinSessionBody(BaseModel):
    roomId: str | None = None
    extra: dict[str, Any] | None = None


class TicketBody(BaseModel):
    """Passthrough for the web ticket; the schema is not confirmed."""

    model_config = {"extra": "allow"}


def create_app(config: Config | None = None) -> FastAPI:
    config = (config or Config.from_env()).validate()
    upstream = UpstreamClient(config)
    auth_api = AuthApi(upstream)
    device_api = DeviceApi(upstream)
    manager = SessionManager(
        signal_url=config.signal_url, token=config.token, reconnect_key=None
    )

    subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    async def publish(message: dict[str, Any]) -> None:
        for queue in list(subscribers):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:  # pragma: no cover - defensive
                pass

    manager.subscribe(publish)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await manager.close()
        await upstream.aclose()

    app = FastAPI(
        title="uuremote-py",
        version=__version__,
        description="Control-plane API for UU远程 (nrd / GameViewer)",
        lifespan=lifespan,
    )
    app.state.config = config
    app.state.upstream = upstream
    app.state.sessions = manager

    async def require_auth(request: Request) -> None:
        if not config.api_key:
            return
        header = request.headers.get("authorization", "")
        if header != f"Bearer {config.api_key}":
            raise HTTPException(status_code=401, detail="unauthorized")

    def handle_upstream_error(exc: UpstreamError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status or 502,
            content={
                "error": {
                    "message": str(exc),
                    "path": exc.path,
                    "upstreamStatus": exc.status,
                }
            },
        )

    @app.exception_handler(UpstreamError)
    async def _upstream_handler(_: Request, exc: UpstreamError) -> JSONResponse:
        return handle_upstream_error(exc)

    # -- meta --------------------------------------------------------------

    @app.get("/v1/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "productCode": PRODUCT_CODE, "version": __version__}

    @app.get("/v1/constants")
    async def constants() -> dict[str, Any]:
        return {
            "alpnQuic": ALPN_QUIC,
            "alpnMixKcp": ALPN_MIX_KCP,
            "signalEvents": SIGNAL_EVENTS,
            "roles": ROLES,
        }

    @app.get("/v1/capabilities")
    async def capabilities() -> dict[str, Any]:
        quic = quic_status()
        return {
            "quic": quic,
            "features": [
                {"name": "auth.loginByTicket", "status": "implemented", "evidence": "web bundle path"},
                {"name": "auth.userInfo", "status": "implemented", "evidence": "web bundle path"},
                {"name": "devices.list", "status": "implemented", "evidence": "web bundle path"},
                {"name": "devices.onLan", "status": "implemented", "evidence": "web bundle path"},
                {"name": "devices.rpc", "status": "implemented", "evidence": "web bundle path"},
                {"name": "devices.wol", "status": "implemented", "evidence": "rpc check_router_wol"},
                {"name": "devices.shutdown", "status": "implemented", "evidence": "rpc shutdown"},
                {"name": "devices.rebootBios", "status": "implemented", "evidence": "rpc reboot_bios"},
                {"name": "session.lifecycle", "status": "implemented", "evidence": "signal event names"},
                {
                    "name": "session.payloadSchema",
                    "status": "unverified",
                    "note": "event names known, field names not confirmed",
                },
                {"name": "media.rtp", "status": "implemented", "evidence": "RTP extension URIs"},
                {"name": "media.twcc", "status": "implemented", "evidence": "transport-wide-cc URIs"},
                {"name": "media.transport.quic", "status": "implemented", "note": "aioquic + ALPN"},
                {
                    "name": "media.transport.quic.appFraming",
                    "status": "unverified",
                    "note": "vendor framing on top of QUIC still unknown",
                },
                {"name": "media.transport.srtp", "status": "not-implemented"},
                {"name": "capture.encode", "status": "not-implemented", "note": "needs native DXGI/NVENC"},
                {"name": "input.injection", "status": "not-implemented", "note": "needs native SendInput"},
            ],
        }

    # -- account -----------------------------------------------------------

    @app.post("/v1/auth/ticket", dependencies=[Depends(require_auth)])
    async def login_ticket(body: dict[str, Any]) -> dict[str, Any]:
        result = await auth_api.login_by_ticket(body)
        token = None
        if isinstance(result, dict):
            data = result.get("data") if isinstance(result.get("data"), dict) else {}
            token = data.get("token") or data.get("access_token") or result.get("token")
        if token:
            config.token = str(token)
            manager.token = str(token)
        return {"upstream": result, "tokenCaptured": bool(token)}

    @app.get("/v1/me", dependencies=[Depends(require_auth)])
    async def me() -> Any:
        return await auth_api.user_info()

    # -- devices -----------------------------------------------------------

    @app.get("/v1/devices", dependencies=[Depends(require_auth)])
    async def devices() -> Any:
        return await device_api.list()

    @app.get("/v1/devices/{device_id}/lan", dependencies=[Depends(require_auth)])
    async def device_lan(device_id: str, ignore_router: bool = False) -> Any:
        return await device_api.on_lan(device_id, ignore_router=ignore_router)

    @app.post("/v1/devices/{device_id}/rpc", dependencies=[Depends(require_auth)])
    async def device_rpc(device_id: str, body: RpcBody) -> Any:
        return await device_api.rpc(
            device_id, body.p, data=body.data, need_response=body.needResponse
        )

    @app.post("/v1/devices/{device_id}/wol", dependencies=[Depends(require_auth)])
    async def device_wol(device_id: str) -> Any:
        return await device_api.check_wol(device_id)

    @app.post("/v1/devices/{device_id}/shutdown", dependencies=[Depends(require_auth)])
    async def device_shutdown(device_id: str) -> Any:
        return await device_api.shutdown(device_id)

    @app.post("/v1/devices/{device_id}/reboot-bios", dependencies=[Depends(require_auth)])
    async def device_reboot_bios(device_id: str) -> Any:
        return await device_api.reboot_to_bios(device_id)

    # -- sessions ----------------------------------------------------------

    @app.post("/v1/sessions", dependencies=[Depends(require_auth)])
    async def create_session(body: CreateSessionBody) -> dict[str, Any]:
        try:
            record = await manager.create(
                role=body.role, room_number=body.roomNumber, extra=body.extra
            )
        except SessionError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return record.to_dict()

    @app.get("/v1/sessions", dependencies=[Depends(require_auth)])
    async def list_sessions() -> list[dict[str, Any]]:
        return [r.to_dict() for r in manager.list()]

    @app.get("/v1/sessions/{session_id}", dependencies=[Depends(require_auth)])
    async def get_session(session_id: str) -> dict[str, Any]:
        record = manager.get(session_id)
        if record is None:
            raise HTTPException(status_code=404, detail="session not found")
        return record.to_dict()

    @app.post("/v1/sessions/{session_id}/join", dependencies=[Depends(require_auth)])
    async def join_session(session_id: str, body: JoinSessionBody) -> dict[str, Any]:
        try:
            record = await manager.join(session_id, room_id=body.roomId, extra=body.extra)
        except SessionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return record.to_dict()

    @app.delete("/v1/sessions/{session_id}", dependencies=[Depends(require_auth)])
    async def leave_session(session_id: str) -> dict[str, Any]:
        try:
            record = await manager.leave(session_id)
        except SessionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return record.to_dict()

    # -- diagnostics -------------------------------------------------------

    @app.get("/v1/quic/selftest")
    async def quic_selftest() -> dict[str, Any]:
        return await selftest()

    # -- events ------------------------------------------------------------

    @app.websocket("/v1/events")
    async def events(websocket: WebSocket) -> None:
        await websocket.accept()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        subscribers.add(queue)
        try:
            while True:
                message = await queue.get()
                await websocket.send_json(message)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            subscribers.discard(queue)

    return app


app = None  # populated by __main__ / uvicorn factory


def get_app() -> FastAPI:
    """Factory used by ``uvicorn --factory``."""
    return create_app()

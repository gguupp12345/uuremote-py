"""Device inventory and out-of-band device control.

All paths are verified from the front-end bundle. The RPC envelope
``{p, need_response, data}`` is also taken from that bundle verbatim.
"""

from __future__ import annotations

from typing import Any

from ..constants import RPC_OPS, WEB_API
from ..upstream import UpstreamClient


class DeviceApi:
    def __init__(self, client: UpstreamClient) -> None:
        self._client = client

    async def list(self, params: dict[str, Any] | None = None) -> Any:
        return await self._client.request(WEB_API["devices"], params=params)

    async def on_lan(self, device_id: str, *, ignore_router: bool = False) -> Any:
        params = {"ignore_router": "true"} if ignore_router else None
        return await self._client.request(
            WEB_API["device_on_lan"].format(device_id=device_id), params=params
        )

    async def rpc(
        self,
        device_id: str,
        op: str,
        *,
        data: dict[str, Any] | None = None,
        need_response: bool = False,
    ) -> Any:
        return await self._client.request(
            WEB_API["rpc"].format(device_id=device_id),
            method="POST",
            json_body={"p": op, "need_response": need_response, "data": data or {}},
        )

    async def check_wol(self, device_id: str) -> Any:
        return await self.rpc(device_id, RPC_OPS["wol_check"], need_response=True)

    async def shutdown(self, device_id: str) -> Any:
        return await self.rpc(device_id, RPC_OPS["shutdown"])

    async def reboot_to_bios(self, device_id: str) -> Any:
        return await self.rpc(device_id, RPC_OPS["reboot_bios"])

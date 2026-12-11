"""Account-level operations.

``login_by_ticket`` and ``user_info`` are verified paths from the front-end
bundle. The request body for ``login_by_ticket`` is passed through unchanged
because its schema is not confirmed.
"""

from __future__ import annotations

from typing import Any

from ..constants import WEB_API
from ..upstream import UpstreamClient


class AuthApi:
    def __init__(self, client: UpstreamClient) -> None:
        self._client = client

    async def login_by_ticket(self, ticket_body: dict[str, Any]) -> Any:
        """Exchange a web ticket for a session token."""
        return await self._client.request(
            WEB_API["login_by_ticket"], method="POST", json_body=ticket_body, auth=False
        )

    async def user_info(self) -> Any:
        return await self._client.request(WEB_API["user_info"])

    async def qrcode_info(self, qrcode_id: str) -> Any:
        return await self._client.request(
            WEB_API["qrcode"].format(qrcode_id=qrcode_id), auth=False
        )

    async def message_summary(self) -> Any:
        return await self._client.request(WEB_API["message_summary"])

    async def messages(self, params: dict[str, Any] | None = None) -> Any:
        return await self._client.request(WEB_API["messages"], params=params)

    async def report_events(self, batch: Any) -> Any:
        return await self._client.request(
            WEB_API["event_report"], method="POST", json_body=batch
        )

"""Async client for the upstream web API (``uuyc.webapp.163.com``).

The host and paths are verified (recovered from the ``uu_yc_service`` bundle).
The exact authentication carrier for these REST calls is **not** verified, so it
is configurable instead of hard-coded.
"""

from __future__ import annotations

from typing import Any

import httpx

from .config import Config
from .constants import HEADERS


class UpstreamError(Exception):
    """An upstream call failed or returned a non-2xx status."""

    def __init__(self, message: str, *, status: int | None = None, body: Any = None, path: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body
        self.path = path


class UpstreamClient:
    def __init__(self, config: Config, client: httpx.AsyncClient | None = None) -> None:
        self.config = config
        self._client = client or httpx.AsyncClient(
            base_url=config.web_base.rstrip("/"),
            timeout=config.request_timeout_s,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(self, auth: bool) -> dict[str, str]:
        headers = {"accept": "application/json"}
        if auth and self.config.token:
            value = (
                f"{self.config.auth_scheme} {self.config.token}"
                if self.config.auth_scheme
                else self.config.token
            )
            headers[self.config.auth_header] = value
        if self.config.user_id:
            headers[HEADERS["user_id"]] = self.config.user_id
        return headers

    async def request(
        self,
        path: str,
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        auth: bool = True,
        headers: dict[str, str] | None = None,
    ) -> Any:
        merged = self._headers(auth)
        if headers:
            merged.update(headers)

        try:
            response = await self._client.request(
                method,
                path,
                params=params,
                json=json_body,
                headers=merged,
            )
        except httpx.HTTPError as exc:  # network, DNS, timeout
            raise UpstreamError(f"upstream request failed: {exc}", path=path) from exc

        try:
            body = response.json()
        except ValueError:
            body = response.text

        if response.status_code >= 400:
            message = ""
            if isinstance(body, dict):
                message = str(body.get("msg") or body.get("message") or "")
            raise UpstreamError(
                message or f"upstream {response.status_code} {response.reason_phrase}",
                status=response.status_code,
                body=body,
                path=path,
            )
        return body

"""Runtime configuration and validation."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .constants import WEB_BASE


class ConfigError(ValueError):
    """Raised when the configuration cannot be used as given."""


@dataclass
class Config:
    """Configuration for the API surface and the upstream client."""

    web_base: str = WEB_BASE
    signal_url: str | None = None
    token: str | None = None
    user_id: str | None = None
    #: Header carrying the token to the *web* API. The exact carrier is not
    #: confirmed, so it stays configurable.
    auth_header: str = "Authorization"
    auth_scheme: str | None = "Bearer"
    request_timeout_s: float = 15.0
    allow_http: bool = False
    api_key: str | None = None

    def validate(self) -> "Config":
        parsed = urlparse(self.web_base)
        if parsed.scheme not in ("http", "https"):
            raise ConfigError(f"web_base must be an absolute URL, got {self.web_base!r}")
        if parsed.scheme != "https" and not self.allow_http:
            raise ConfigError(
                f"web_base must be https (got {parsed.scheme}); set UU_ALLOW_HTTP=1 for tests"
            )
        if self.signal_url:
            s = urlparse(self.signal_url)
            if s.scheme not in ("ws", "wss") or not s.netloc:
                raise ConfigError(f"signal_url must be ws:// or wss://, got {self.signal_url!r}")
        return self

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Config":
        env = env or os.environ
        return cls(
            web_base=env.get("UU_WEB_BASE", WEB_BASE),
            signal_url=env.get("UU_SIGNAL_URL") or None,
            token=env.get("UU_TOKEN") or None,
            user_id=env.get("UU_USER_ID") or None,
            auth_header=env.get("UU_AUTH_HEADER", "Authorization"),
            auth_scheme=env.get("UU_AUTH_SCHEME", "Bearer") or None,
            request_timeout_s=float(env.get("UU_TIMEOUT_S", "15")),
            allow_http=env.get("UU_ALLOW_HTTP") == "1",
            api_key=env.get("UU_API_KEY") or None,
        )

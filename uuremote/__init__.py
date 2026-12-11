"""uuremote-py — a Python API surface for UU远程 (internal name ``nrd``)."""

from __future__ import annotations

__version__ = "0.1.0"

from .config import Config, ConfigError
from .constants import (
    ALPN_MIX_KCP,
    ALPN_QUIC,
    HEADERS,
    PRODUCT_CODE,
    ROLES,
    RPC_OPS,
    SIGNAL_EVENTS,
    SDP_TRANSPORT_ATTRS,
    URL_SCHEME,
    WEB_API,
    WEB_BASE,
)
from .sessions import SessionManager, SessionRecord
from .signal import SignalChannel, SignalError
from .upstream import UpstreamClient, UpstreamError

__all__ = [
    "__version__",
    "ALPN_QUIC",
    "ALPN_MIX_KCP",
    "HEADERS",
    "PRODUCT_CODE",
    "URL_SCHEME",
    "ROLES",
    "RPC_OPS",
    "SIGNAL_EVENTS",
    "SDP_TRANSPORT_ATTRS",
    "WEB_API",
    "WEB_BASE",
    "Config",
    "ConfigError",
    "UpstreamClient",
    "UpstreamError",
    "SignalChannel",
    "SignalError",
    "SessionManager",
    "SessionRecord",
]

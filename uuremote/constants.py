"""Protocol constants for UU远程 (internal name ``nrd``, product ``GameViewer``).

Every value is copied from evidence collected on the shipped client
(v4.48.4.6020). Each group records where it came from.
"""

from __future__ import annotations

#: QUIC ALPN. Source: literal in ``streamer.dll``.
ALPN_QUIC = "x-uuremote-quic"

#: KCP-mixed transport selector. Source: literal + SDP attribute.
ALPN_MIX_KCP = "x-uuremote-mix-kcp"

#: Signal / HTTP header names. Source: literals in ``streamer.dll``.
HEADERS = {
    "auth": "X-NRD-AUTH",
    "reconnect_key": "X-NRD-RECONN-KEY",
    "controlling": "X-NRD-CONTROLLING",
    "trace_id": "ntes-trace-id",
    "user_id": "X-Param-user-id",
}

#: Signal message names. Source: literals in ``streamer.dll``.
SIGNAL_EVENTS = [
    "signal_connect",
    "session_create",
    "session_connect",
    "room",
    "room_info",
    "be-controlled",
    "leave",
    "released",
    "refresh_reconnect_key",
    "signal_token_refresh",
    "network_probe",
    "forward_setting",
    "event_listener",
    "streamer_version",
    "streamer_flag",
    "streamer_push",
    "room_geo_query",
]

#: Web API surface. Source: the ``uu_yc_service`` front-end bundle.
WEB_BASE = "https://uuyc.webapp.163.com"
WEB_API = {
    "login_by_ticket": "/api/v1/web/login/by_ticket",
    "user_info": "/api/v1/web/user/info",
    "devices": "/api/v1/web/device/",
    "device_on_lan": "/api/v1/web/device/on_lan/{device_id}",
    "rpc": "/api/v1/web/rpc/{device_id}/request",
    "qrcode": "/api/v1/web/qrcode/info/{qrcode_id}",
    "messages": "/api/v1/web/message/list",
    "message_summary": "/api/v1/web/message/summary",
    "event_report": "/api/v1/web/event/report/batch",
}

#: Device RPC operations. Source: front-end bundle.
RPC_OPS = {
    "wol_check": "check_router_wol",
    "shutdown": "shutdown",
    "reboot_bios": "reboot_bios",
}

#: SDP attributes used to select the transport. Source: SDP parser strings.
SDP_TRANSPORT_ATTRS = {
    "quic": "x-uuremote-quic",
    "mix_kcp": "x-uuremote-mix-kcp",
}

PRODUCT_CODE = "uuremote"
URL_SCHEME = "uuremote"

#: Session roles, matching the vendor's log naming (controller = 主控端).
ROLES = {
    "controller": "controller",
    "controlled": "controlled",
}

"""SDP helpers for the vendor's transport-selection attributes.

``streamer.dll``'s SDP serialiser knows ``x-uuremote-quic`` and
``x-uuremote-mix-kcp`` alongside standard WebRTC attributes.
"""

from __future__ import annotations

from ..constants import SDP_TRANSPORT_ATTRS

TRANSPORT_SRTP = "srtp"
TRANSPORT_QUIC = "quic"
TRANSPORT_MIX_KCP = "mix-kcp"


class SdpError(ValueError):
    pass


def looks_like_sdp(text: str) -> bool:
    return isinstance(text, str) and text.startswith("v=0")


def apply_transport(sdp: str, kind: str) -> str:
    """Insert ``a=<attr>`` at session level (before the first ``m=`` line)."""
    if not looks_like_sdp(sdp):
        raise SdpError("not an SDP body")

    attr = {
        TRANSPORT_QUIC: SDP_TRANSPORT_ATTRS["quic"],
        TRANSPORT_MIX_KCP: SDP_TRANSPORT_ATTRS["mix_kcp"],
    }.get(kind)
    if attr is None:
        return sdp

    line = f"a={attr}"
    lines = [l for l in sdp.splitlines() if l != ""]

    if any(l.strip() == line for l in lines):
        return "\r\n".join(lines) + "\r\n"

    out: list[str] = []
    inserted = False
    for l in lines:
        if not inserted and l.startswith("m="):
            out.append(line)
            inserted = True
        out.append(l)
    if not inserted:
        out.append(line)
    return "\r\n".join(out) + "\r\n"


def detect_transport(sdp: str) -> str:
    if not looks_like_sdp(sdp):
        raise SdpError("not an SDP body")
    for raw in sdp.splitlines():
        l = raw.strip()
        if l == f"a={SDP_TRANSPORT_ATTRS['quic']}":
            return TRANSPORT_QUIC
        if l == f"a={SDP_TRANSPORT_ATTRS['mix_kcp']}":
            return TRANSPORT_MIX_KCP
    return TRANSPORT_SRTP


def attribute_value(sdp: str, name: str) -> str | None:
    if not looks_like_sdp(sdp):
        raise SdpError("not an SDP body")
    prefix = f"a={name}:"
    for raw in sdp.splitlines():
        l = raw.strip()
        if l.startswith(prefix):
            return l[len(prefix) :]
    return None

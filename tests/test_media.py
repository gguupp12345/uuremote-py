"""RTP / RTCP / SDP primitives."""

from __future__ import annotations

import struct

import pytest

from uuremote.media import (
    EXT_ONE_BYTE,
    RtpError,
    RtpHeader,
    apply_transport,
    detect_transport,
    encode_rtp,
    parse_rtp,
    parse_twcc,
)
from uuremote.media.rtcp import LARGE_DELTA, NOT_RECEIVED, SMALL_DELTA, RtcpError
from uuremote.media.sdp import TRANSPORT_MIX_KCP, TRANSPORT_QUIC, TRANSPORT_SRTP, SdpError

BASE_SDP = "\r\n".join(
    [
        "v=0",
        "o=- 0 0 IN IP4 127.0.0.1",
        "s=-",
        "t=0 0",
        "m=video 9 UDP/TLS/RTP/SAVPF 96",
        "a=rtpmap:96 H264/90000",
        "",
    ]
)


def test_rtp_roundtrip() -> None:
    header = RtpHeader(marker=True, payload_type=96, sequence=42, timestamp=1234, ssrc=0xDEADBEEF)
    buf = encode_rtp(header, b"payload")
    parsed, payload = parse_rtp(buf)
    assert parsed.marker is True
    assert parsed.payload_type == 96
    assert parsed.sequence == 42
    assert parsed.timestamp == 1234
    assert parsed.ssrc == 0xDEADBEEF
    assert payload == b"payload"


def test_rtp_extension() -> None:
    ext = b"\x10\x02\xca\xfe"
    buf = encode_rtp(RtpHeader(extension=True, extensions=ext), b"")
    parsed, _ = parse_rtp(buf)
    assert parsed.extension is True
    assert parsed.extension_profile == EXT_ONE_BYTE
    assert parsed.extensions == ext


def test_rtp_rejects_truncated_and_bad_version() -> None:
    with pytest.raises(RtpError):
        parse_rtp(b"\x80\x60")
    bad = bytearray(12)
    bad[0] = 0x40  # version 1
    with pytest.raises(RtpError):
        parse_rtp(bytes(bad))


def build_twcc(statuses: list[int], base: int = 0) -> bytes:
    chunks = bytearray()
    for status in statuses:
        if status == 0:
            chunks.append(0x00)  # kind 0, run of 1
        else:
            chunks.append(0b0100_0000)  # kind 1, n = 1
            chunks.append((status & 0b11) << 6)
    body_len = 2 + 2 + 3 + 1 + len(chunks)
    words = (body_len + 3) // 4
    buf = bytearray((words + 1) * 4)
    buf[0] = (2 << 6) | 15  # V=2, FMT=15
    buf[1] = 205
    struct.pack_into("!H", buf, 2, words)
    struct.pack_into("!HH", buf, 4, base, len(statuses))
    buf[8:11] = b"\x00\x00\x00"
    buf[11] = 0
    buf[12 : 12 + len(chunks)] = chunks
    return bytes(buf)


def test_twcc_statuses_and_loss() -> None:
    feedback = parse_twcc(build_twcc([0, 1, 0, 2], base=100))
    assert feedback.base_sequence == 100
    assert feedback.statuses == [NOT_RECEIVED, SMALL_DELTA, NOT_RECEIVED, LARGE_DELTA]
    assert feedback.loss_ratio == 0.5


def test_twcc_rejects_non_feedback() -> None:
    buf = bytearray(12)
    buf[0] = 0x80
    buf[1] = 200
    with pytest.raises(RtcpError):
        parse_twcc(bytes(buf))


def test_sdp_transport_helpers() -> None:
    assert detect_transport(BASE_SDP) == TRANSPORT_SRTP

    with_quic = apply_transport(BASE_SDP, TRANSPORT_QUIC)
    assert "a=x-uuremote-quic" in with_quic
    assert with_quic.index("a=x-uuremote-quic") < with_quic.index("m=video")
    assert detect_transport(with_quic) == TRANSPORT_QUIC

    once = apply_transport(BASE_SDP, TRANSPORT_MIX_KCP)
    twice = apply_transport(once, TRANSPORT_MIX_KCP)
    assert twice.count("a=x-uuremote-mix-kcp") == 1

    with pytest.raises(SdpError):
        apply_transport("hello", TRANSPORT_QUIC)

"""RTP (RFC 3550) header handling."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

RTP_VERSION = 2
HEADER_LEN = 12
EXT_ONE_BYTE = 0xBEDE


class RtpError(ValueError):
    pass


@dataclass
class RtpHeader:
    padding: bool = False
    extension: bool = False
    marker: bool = False
    payload_type: int = 96
    sequence: int = 0
    timestamp: int = 0
    ssrc: int = 0
    csrc: list[int] = field(default_factory=list)
    extension_profile: int = 0
    extensions: bytes = b""

    @property
    def version(self) -> int:
        return RTP_VERSION


def parse_rtp(buf: bytes) -> tuple[RtpHeader, bytes]:
    """Return ``(header, payload)``."""
    if len(buf) < HEADER_LEN:
        raise RtpError(f"rtp: truncated ({len(buf)} < {HEADER_LEN})")

    version = buf[0] >> 6
    if version != RTP_VERSION:
        raise RtpError(f"rtp: bad version {version}")

    header = RtpHeader(
        padding=bool(buf[0] & 0x20),
        extension=bool(buf[0] & 0x10),
        marker=bool(buf[1] & 0x80),
        payload_type=buf[1] & 0x7F,
        sequence=(buf[2] << 8) | buf[3],
        timestamp=struct.unpack_from("!I", buf, 4)[0],
        ssrc=struct.unpack_from("!I", buf, 8)[0],
    )

    cc = buf[0] & 0x0F
    off = HEADER_LEN
    if len(buf) < off + cc * 4:
        raise RtpError("rtp: truncated CSRC list")
    header.csrc = [struct.unpack_from("!I", buf, off + i * 4)[0] for i in range(cc)]
    off += cc * 4

    if header.extension:
        if len(buf) < off + 4:
            raise RtpError("rtp: truncated extension preamble")
        header.extension_profile, words = struct.unpack_from("!HH", buf, off)
        off += 4
        ext_len = words * 4
        if len(buf) < off + ext_len:
            raise RtpError("rtp: truncated extension")
        header.extensions = buf[off : off + ext_len]
        off += ext_len

    end = len(buf)
    if header.padding:
        pad = buf[-1]
        if pad == 0 or pad > end - off:
            raise RtpError("rtp: bad padding")
        end -= pad

    return header, buf[off:end]


def encode_rtp(header: RtpHeader, payload: bytes = b"") -> bytes:
    if len(header.csrc) > 15:
        raise RtpError("rtp: at most 15 CSRC entries")

    ext = header.extensions
    ext_padded = b""
    if header.extension:
        pad = (-len(ext)) % 4
        ext_padded = ext + b"\x00" * pad

    first = (
        (RTP_VERSION << 6)
        | (int(header.padding) << 5)
        | (int(header.extension) << 4)
        | len(header.csrc)
    )
    second = (int(header.marker) << 7) | (header.payload_type & 0x7F)

    out = bytearray()
    out.append(first)
    out.append(second)
    out += struct.pack("!HII", header.sequence & 0xFFFF, header.timestamp & 0xFFFFFFFF, header.ssrc & 0xFFFFFFFF)
    for c in header.csrc:
        out += struct.pack("!I", c & 0xFFFFFFFF)
    if header.extension:
        out += struct.pack("!HH", header.extension_profile or EXT_ONE_BYTE, len(ext_padded) // 4)
        out += ext_padded
    out += payload
    return bytes(out)

"""RTCP transport-wide congestion control (TWCC) feedback parsing.

Evidence: ``streamer.dll`` carries the ``transport-wide-cc-02`` and
draft-holmer extension URIs and logs bitrate headroom probing.

Only the widely deployed draft-01 status-chunk layout is decoded; unknown chunk
forms raise instead of being guessed.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

RTCP_PT_TRANSPORT_CC = 205
RTCP_FMT_TWCC = 15

NOT_RECEIVED = "not_received"
SMALL_DELTA = "small_delta"
LARGE_DELTA = "large_delta"


class RtcpError(ValueError):
    pass


@dataclass
class TwccFeedback:
    base_sequence: int
    reference_time: int
    feedback_packet_count: int
    statuses: list[str]
    deltas_us: list[int]

    @property
    def loss_ratio(self) -> float:
        if not self.statuses:
            return 0.0
        lost = sum(1 for s in self.statuses if s == NOT_RECEIVED)
        return lost / len(self.statuses)

    def __len__(self) -> int:
        return len(self.statuses)


def _decode_statuses(buf: bytes, want: int, offset: int) -> tuple[list[str], int]:
    statuses: list[str] = []
    i = offset
    while len(statuses) < want:
        if i >= len(buf):
            raise RtcpError("twcc: status chunk truncated")
        b = buf[i]
        i += 1
        kind = b >> 6
        if kind == 0:
            run = (b & 0x3F) + 1
            for _ in range(run):
                if len(statuses) >= want:
                    break
                statuses.append(NOT_RECEIVED)
        elif kind == 1:
            n = (b & 0x3F) + 1
            nbytes = (n + 3) // 4
            if i + nbytes > len(buf):
                raise RtcpError("twcc: 2-bit vector truncated")
            chunk = buf[i : i + nbytes]
            i += nbytes
            for k in range(n):
                if len(statuses) >= want:
                    break
                v = (chunk[k >> 2] >> (6 - 2 * (k & 3))) & 0b11
                statuses.append(NOT_RECEIVED if v == 0 else SMALL_DELTA if v == 1 else LARGE_DELTA)
        elif kind == 2:
            n = (b & 0x3F) + 1
            nbytes = (n + 1) // 2
            if i + nbytes > len(buf):
                raise RtcpError("twcc: 4-bit vector truncated")
            chunk = buf[i : i + nbytes]
            i += nbytes
            for k in range(n):
                if len(statuses) >= want:
                    break
                v = (chunk[k >> 1] >> (4 * (1 - (k & 1)))) & 0x0F
                statuses.append(NOT_RECEIVED if v == 0 else SMALL_DELTA if v == 1 else LARGE_DELTA)
        else:
            raise RtcpError("twcc: unsupported status chunk")
    return statuses, i - offset


def parse_twcc(buf: bytes) -> TwccFeedback:
    if len(buf) < 8:
        raise RtcpError("rtcp: truncated")

    version = buf[0] >> 6
    if version != 2:
        raise RtcpError(f"rtcp: bad version {version}")
    fmt = buf[0] & 0x1F
    pt = buf[1]
    if pt != RTCP_PT_TRANSPORT_CC or fmt != RTCP_FMT_TWCC:
        raise RtcpError("rtcp: not a transport-cc feedback packet")

    length_words = struct.unpack_from("!H", buf, 2)[0]
    total = (length_words + 1) * 4
    if len(buf) < total:
        raise RtcpError("rtcp: truncated compound")

    base_sequence, status_count = struct.unpack_from("!HH", buf, 4)
    reference_time = (buf[8] << 16) | (buf[9] << 8) | buf[10]
    feedback_packet_count = buf[11]

    statuses, consumed = _decode_statuses(buf, status_count, 12)
    off = 12 + consumed

    deltas: list[int] = []
    while off + 2 <= total:
        deltas.append(struct.unpack_from("!h", buf, off)[0] * 250)
        off += 2

    return TwccFeedback(
        base_sequence=base_sequence,
        reference_time=reference_time,
        feedback_packet_count=feedback_packet_count,
        statuses=statuses,
        deltas_us=deltas,
    )

"""QUIC transport: ALPN negotiation and stream I/O against a loopback server."""

from __future__ import annotations

from uuremote.constants import ALPN_QUIC
from uuremote.transport.quic import quic_connect, selftest, serve_echo


async def test_selftest_roundtrip() -> None:
    result = await selftest()
    assert result["echo"] == "ping"
    assert result["alpn"] == ALPN_QUIC


async def test_explicit_connect_negotiates_vendor_alpn() -> None:
    async with serve_echo() as (_, port):
        async with quic_connect("127.0.0.1", port, verify=False) as client:
            assert client.alpn == ALPN_QUIC
            assert await client.request(b"hello") == b"hello"

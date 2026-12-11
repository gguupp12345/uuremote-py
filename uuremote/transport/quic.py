"""QUIC transport for the ``x-uuremote-quic`` channel.

The vendor client links ngtcp2 1.10.0 + quictls, i.e. plain QUIC v1 with TLS 1.3
(``verified``: build paths and ngtcp2 error strings in ``streamer.dll``).

Unlike Node, Python has a usable pure-Python QUIC stack: **aioquic** supports
custom ALPN, so this module can actually offer ``x-uuremote-quic`` and complete
a handshake. What it cannot do is speak the vendor's *application* layer on top
of QUIC yet — that framing is still unknown.
"""

from __future__ import annotations

import asyncio
import datetime
import os
import socket
import ssl
import tempfile
from contextlib import asynccontextmanager
from typing import Any

from aioquic.asyncio import connect, serve
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import StreamDataReceived

from ..constants import ALPN_QUIC

try:  # pragma: no cover - version discovery only
    import aioquic as _aioquic

    AIOQUIC_VERSION = getattr(_aioquic, "__version__", "unknown")
except Exception:  # pragma: no cover
    AIOQUIC_VERSION = "unknown"


def quic_status() -> dict[str, Any]:
    """Capability report used by ``GET /v1/capabilities``."""
    return {
        "available": True,
        "implementation": "aioquic",
        "version": AIOQUIC_VERSION,
        "alpn": ALPN_QUIC,
        "note": "ALPN negotiation works; vendor application framing on top of QUIC is still unknown",
    }


class UuQuicClient(QuicConnectionProtocol):
    """QUIC client that maps request/response onto a bidirectional stream."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._buffers: dict[int, bytearray] = {}
        self._waiters: dict[int, asyncio.Future[bytes]] = {}

    def quic_event_received(self, event: Any) -> None:
        if isinstance(event, StreamDataReceived):
            buf = self._buffers.setdefault(event.stream_id, bytearray())
            buf.extend(event.data)
            if event.end_stream:
                data = bytes(self._buffers.pop(event.stream_id, bytearray()))
                waiter = self._waiters.pop(event.stream_id, None)
                if waiter is not None and not waiter.done():
                    waiter.set_result(data)

    async def request(self, payload: bytes, *, timeout: float = 10.0) -> bytes:
        """Send ``payload`` on a fresh stream and return the peer's response."""
        stream_id = self._quic.get_next_available_stream_id()
        waiter: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._waiters[stream_id] = waiter
        self._quic.send_stream_data(stream_id, payload, end_stream=True)
        self.transmit()
        return await asyncio.wait_for(waiter, timeout=timeout)

    @property
    def alpn(self) -> str | None:
        return self._quic.tls.alpn_negotiated


class EchoServer(QuicConnectionProtocol):
    """Minimal echo protocol used by the self-test and the ``quic-serve`` path."""

    def quic_event_received(self, event: Any) -> None:
        if isinstance(event, StreamDataReceived):
            self._quic.send_stream_data(
                event.stream_id, event.data, end_stream=event.end_stream
            )
            self.transmit()


def free_udp_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def _make_self_signed(directory: str) -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    cert_path = os.path.join(directory, "cert.pem")
    key_path = os.path.join(directory, "key.pem")
    with open(cert_path, "wb") as fh:
        fh.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(key_path, "wb") as fh:
        fh.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
    return cert_path, key_path


@asynccontextmanager
async def quic_connect(
    host: str,
    port: int,
    *,
    server_name: str | None = None,
    alpn: str = ALPN_QUIC,
    verify: bool = True,
    ca_file: str | None = None,
    timeout: float = 10.0,
):
    """Open a QUIC connection offering ``alpn``.

    Yields a :class:`UuQuicClient` with ``request()`` and ``alpn``.
    """
    configuration = QuicConfiguration(is_client=True, alpn_protocols=[alpn])
    configuration.verify_mode = ssl.CERT_REQUIRED if verify else ssl.CERT_NONE
    if ca_file:
        configuration.load_verify_locations(ca_file)
    if server_name:
        configuration.server_name = server_name

    async with connect(
        host,
        port,
        configuration=configuration,
        create_protocol=UuQuicClient,
        wait_connected=True,
    ) as protocol:
        assert isinstance(protocol, UuQuicClient)
        yield protocol


@asynccontextmanager
async def serve_echo(host: str = "127.0.0.1", port: int = 0, *, alpn: str = ALPN_QUIC):
    """Run a loopback echo server; yields ``(server, port)``."""
    directory = tempfile.mkdtemp(prefix="uuremote-quic-")
    cert_path, key_path = _make_self_signed(directory)

    bound_port = port or free_udp_port(host)
    configuration = QuicConfiguration(is_client=False, alpn_protocols=[alpn])
    configuration.load_cert_chain(cert_path, key_path)

    server = await serve(
        host,
        bound_port,
        configuration=configuration,
        create_protocol=EchoServer,
    )
    try:
        yield server, bound_port
    finally:
        server.close()


async def selftest() -> dict[str, Any]:
    """Loopback round-trip proving ALPN negotiation and stream I/O."""
    async with serve_echo() as (_, port):
        async with quic_connect("127.0.0.1", port, alpn=ALPN_QUIC, verify=False) as client:
            response = await client.request(b"ping")
            return {
                "echo": response.decode(errors="replace"),
                "alpn": client.alpn,
                "port": port,
            }

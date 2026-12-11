"""HTTP surface."""

from __future__ import annotations

from fastapi.testclient import TestClient

from uuremote.api import create_app
from uuremote.config import Config


def client() -> TestClient:
    return TestClient(create_app(Config(web_base="https://example.invalid")))


def test_health_and_constants() -> None:
    with client() as c:
        health = c.get("/v1/health").json()
        assert health["ok"] is True
        assert health["productCode"] == "uuremote"

        constants = c.get("/v1/constants").json()
        assert constants["alpnQuic"] == "x-uuremote-quic"
        assert constants["alpnMixKcp"] == "x-uuremote-mix-kcp"
        assert "session_create" in constants["signalEvents"]


def test_capabilities_reports_quic_available() -> None:
    with client() as c:
        caps = c.get("/v1/capabilities").json()
        assert caps["quic"]["available"] is True
        assert caps["quic"]["alpn"] == "x-uuremote-quic"

        statuses = {f["name"]: f["status"] for f in caps["features"]}
        assert statuses["media.transport.quic"] == "implemented"
        assert statuses["session.payloadSchema"] == "unverified"
        assert statuses["capture.encode"] == "not-implemented"


def test_sessions_start_empty_and_require_signal_config() -> None:
    with client() as c:
        assert c.get("/v1/sessions").json() == []

        response = c.post("/v1/sessions", json={"role": "controlled"})
        assert response.status_code == 500
        assert "signal channel not configured" in response.json()["detail"]


def test_unknown_route_returns_404() -> None:
    with client() as c:
        assert c.get("/v1/nope").status_code == 404

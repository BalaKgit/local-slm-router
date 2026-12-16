"""Pytest fixtures."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from local_slm_router.config import AppSettings, RoutingPolicy
from local_slm_router.server import create_app
from local_slm_router.telemetry import TelemetryStore


@pytest.fixture(autouse=True)
def _mock_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ROUTER_MODE", "mock")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture
def policy() -> RoutingPolicy:
    return RoutingPolicy.load()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    store = TelemetryStore()
    monkeypatch.setattr("local_slm_router.telemetry.telemetry", store, raising=False)
    monkeypatch.setattr("local_slm_router.server.telemetry", store, raising=False)
    settings = AppSettings()
    os.environ["ROUTER_MODE"] = "mock"
    app = create_app(settings=settings)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fresh_telemetry(monkeypatch: pytest.MonkeyPatch) -> TelemetryStore:
    store = TelemetryStore()
    monkeypatch.setattr("local_slm_router.server.telemetry", store, raising=False)
    return store
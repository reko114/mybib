from __future__ import annotations

import os

os.environ.setdefault("MYBIB_ADMIN_PASSWORD", "test-password")

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

CSRF = {"X-Requested-With": "mybib"}


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        admin_password="test-password",
        public_url="http://localhost:8000",
        data_dir=tmp_path / "data",
        static_dir=tmp_path / "static",
    )
    app = create_app(settings)

    def offline(request):
        raise httpx.ConnectError("Tests must not use the network", request=request)

    with TestClient(app) as test_client:
        app.state.http_client_factory = lambda timeout: httpx.AsyncClient(
            transport=httpx.MockTransport(offline)
        )
        yield test_client


def login(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"password": "test-password"},
        headers=CSRF,
    )
    assert response.status_code == 200
    assert response.json()["authenticated"] is True

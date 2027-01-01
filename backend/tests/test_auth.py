from __future__ import annotations

from conftest import CSRF, login


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_required_for_items(client):
    assert client.get("/api/items").status_code == 401


def test_wrong_password(client):
    response = client.post("/api/auth/login", json={"password": "nope"}, headers=CSRF)
    assert response.status_code == 401


def test_login_status_logout(client):
    login(client)
    status = client.get("/api/auth/status").json()
    assert status["authenticated"] is True
    assert status["has_passkeys"] is False

    response = client.post("/api/auth/logout", headers=CSRF)
    assert response.status_code == 200
    assert client.get("/api/auth/status").json()["authenticated"] is False
    assert client.get("/api/items").status_code == 401


def test_csrf_header_required(client):
    response = client.post("/api/auth/login", json={"password": "test-password"})
    assert response.status_code == 403


def test_passkey_login_without_passkeys(client):
    response = client.post("/api/auth/passkeys/login/options", headers=CSRF)
    assert response.status_code == 400


def test_passkey_endpoints_require_login(client):
    assert client.post("/api/auth/passkeys/register/options", headers=CSRF).status_code == 401
    assert client.get("/api/auth/passkeys").status_code == 401

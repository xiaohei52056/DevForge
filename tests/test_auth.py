"""Login gate tests. Uses a throwaway database and dummy credentials only."""
import os
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

with TemporaryDirectory() as bootstrap, patch.dict(
    os.environ, {"DEVFORGE_DATA": bootstrap, "DEVFORGE_USERNAME": "", "DEVFORGE_PASSWORD": "",
                 "DEVFORGE_SECRET": "", "DEEPSEEK_API_KEY": ""}
):
    from backend import auth, db
    from backend.main import app


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "auth-test.sqlite3")
    db.init()
    monkeypatch.setenv("DEVFORGE_USERNAME", "")
    monkeypatch.setenv("DEVFORGE_PASSWORD", "")
    monkeypatch.setenv("DEVFORGE_SECRET", "")
    auth._failures.clear()
    yield
    auth._failures.clear()


@pytest.fixture
def client():
    with TestClient(app) as session:
        yield session


def configure(monkeypatch, username="xiaohei", password="unit-test-pass"):
    monkeypatch.setenv("DEVFORGE_USERNAME", username)
    monkeypatch.setenv("DEVFORGE_PASSWORD", password)
    monkeypatch.setenv("DEVFORGE_SECRET", "unit-test-session-secret")


def test_auth_disabled_without_env(client):
    assert client.get("/api/auth/session").json() == {"enabled": False, "authenticated": True, "user": ""}
    assert client.get("/api/state").status_code == 200
    assert client.post("/api/auth/login", json={"username": "xiaohei", "password": "x"}).status_code == 400


def test_unauthenticated_requests_are_blocked(client, monkeypatch):
    configure(monkeypatch)
    session = client.get("/api/auth/session").json()
    assert session == {"enabled": True, "authenticated": False, "user": ""}
    assert client.get("/api/health").status_code == 200
    blocked = [
        lambda: client.get("/api/state"),
        lambda: client.get("/api/export"),
        lambda: client.get("/api/projects/labs"),
        lambda: client.post("/api/state", json={"current": "A01"}),
        lambda: client.post("/api/time", json={"seconds": 1}),
        lambda: client.post("/api/ai", json={"prompt": "hi"}),
        lambda: client.post("/api/chat", json={"prompt": "hi"}),
        lambda: client.post("/api/key", json={"key": "sk-not-a-real-key-0000"}),
    ]
    for call in blocked:
        response = call()
        assert response.status_code == 401, response.text
        assert response.json()["detail"] == "请先登录。"


def test_login_logout_flow(client, monkeypatch):
    configure(monkeypatch)
    wrong = client.post("/api/auth/login", json={"username": "xiaohei", "password": "wrong"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "账号或密码不正确。"
    wrong_user = client.post("/api/auth/login", json={"username": "other", "password": "unit-test-pass"})
    assert wrong_user.status_code == 401

    ok = client.post("/api/auth/login", json={"username": "xiaohei", "password": "unit-test-pass"})
    assert ok.status_code == 200 and ok.json() == {"ok": True, "user": "xiaohei"}
    cookie = ok.headers.get("set-cookie", "").lower()
    assert "devforge_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie

    assert client.get("/api/state").status_code == 200
    assert client.post("/api/state", json={"current": "A01"}, headers={"Origin": "http://testserver"}).status_code == 200
    me = client.get("/api/auth/session").json()
    assert me == {"enabled": True, "authenticated": True, "user": "xiaohei"}

    out = client.post("/api/auth/logout", json={})
    assert out.status_code == 200 and out.json() == {"ok": True}
    assert client.get("/api/state").status_code == 401


def test_tampered_and_expired_cookie_rejected(client, monkeypatch):
    configure(monkeypatch)
    client.cookies.set(auth.COOKIE, "tampered.value")
    assert client.get("/api/state").status_code == 401

    token = auth.make_token("xiaohei")
    client.cookies.set(auth.COOKIE, token[:-2] + "xx")
    assert client.get("/api/state").status_code == 401

    client.cookies.set(auth.COOKIE, token)
    assert client.get("/api/state").status_code == 200

    expired = auth.make_token("xiaohei", now=time.time() - auth.TTL - 5)
    client.cookies.set(auth.COOKIE, expired)
    assert client.get("/api/state").status_code == 401


def test_password_change_revokes_old_sessions(client, monkeypatch):
    configure(monkeypatch)
    assert client.post("/api/auth/login", json={"username": "xiaohei", "password": "unit-test-pass"}).status_code == 200
    assert client.get("/api/state").status_code == 200
    monkeypatch.setenv("DEVFORGE_PASSWORD", "a-new-password")
    assert client.get("/api/state").status_code == 401


def test_cross_origin_login_blocked(client, monkeypatch):
    configure(monkeypatch)
    response = client.post("/api/auth/login", json={"username": "xiaohei", "password": "unit-test-pass"},
                           headers={"Origin": "http://evil.example"})
    assert response.status_code == 403


def test_login_rate_limited(client, monkeypatch):
    configure(monkeypatch)
    for _ in range(auth.FAIL_LIMIT):
        assert client.post("/api/auth/login", json={"username": "xiaohei", "password": "wrong"}).status_code == 401
    limited = client.post("/api/auth/login", json={"username": "xiaohei", "password": "unit-test-pass"})
    assert limited.status_code == 429
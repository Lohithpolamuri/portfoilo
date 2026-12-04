import pytest
from fastapi.testclient import TestClient

from app import main

GOOD = {"name": "Asha", "email": "asha@example.com", "message": "Let's work together."}
AUTH = {"Authorization": "Bearer secret"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "m.db"))
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    main._hits.clear()
    with TestClient(main.app) as c:
        yield c


def test_site_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Lohith" in r.text


def test_message_is_stored_and_listed(client):
    assert client.post("/api/contact", json=GOOD).status_code == 201
    rows = client.get("/api/messages", headers=AUTH).json()
    assert rows[0]["email"] == "asha@example.com"


def test_honeypot_is_not_stored(client):
    assert client.post("/api/contact", json={**GOOD, "website": "http://spam"}).status_code == 201
    assert client.get("/api/messages", headers=AUTH).json() == []


def test_validation(client):
    assert client.post("/api/contact", json={**GOOD, "email": "nope"}).status_code == 422
    assert client.post("/api/contact", json={**GOOD, "message": "hi"}).status_code == 422


def test_admin_requires_token(client):
    assert client.get("/api/messages").status_code == 401
    assert client.get("/api/messages", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_rate_limit(client):
    codes = [client.post("/api/contact", json=GOOD).status_code for _ in range(6)]
    assert codes == [201] * 5 + [429]

from fastapi.testclient import TestClient

from app import main

FAKE = [
    {
        "name": "statuspulse",
        "services": [
            {"name": "statuspulse-web", "version": "abc1234", "ready": 2,
             "desired": 2, "healthy": True, "last_change": "5m"},
        ],
    }
]


def make_client(monkeypatch):
    monkeypatch.setattr(main, "load_config", lambda: None)
    monkeypatch.setattr(main, "list_environments", lambda: FAKE)
    return TestClient(main.app)


def test_health(monkeypatch):
    with make_client(monkeypatch) as client:
        assert client.get("/health").json() == {"status": "ok"}


def test_api_environments(monkeypatch):
    with make_client(monkeypatch) as client:
        assert client.get("/api/environments").json() == FAKE


def test_index_shows_services(monkeypatch):
    with make_client(monkeypatch) as client:
        page = client.get("/").text
        assert "statuspulse-web" in page
        assert "abc1234" in page
        assert "Healthy" in page

from urllib.parse import unquote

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


def test_api_environments_needs_token(monkeypatch):
    monkeypatch.setenv("TOKENS_FILE", "/nonexistent")
    with make_client(monkeypatch) as client:
        assert client.get("/api/environments").status_code == 401


def test_index_shows_services(monkeypatch):
    with make_client(monkeypatch) as client:
        page = client.get("/").text
        assert "statuspulse-web" in page
        assert "abc1234" in page
        assert "Healthy" in page


def test_deploy_redirects_with_message(monkeypatch):
    monkeypatch.setattr(main, "is_managed", lambda namespace: True)
    monkeypatch.setattr(main, "trigger", lambda *args: "Deploy queued")
    with make_client(monkeypatch) as client:
        response = client.post(
            "/services/statuspulse/statuspulse-web/deploy",
            data={"tag": "bdda094"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "Deploy queued" in unquote(response.headers["location"])


def test_unmanaged_namespace_is_refused(monkeypatch):
    monkeypatch.setattr(main, "is_managed", lambda namespace: False)
    with make_client(monkeypatch) as client:
        response = client.post("/services/kube-system/coredns/rollback")
        assert response.status_code == 404


def test_index_shows_preview(monkeypatch):
    preview_env = [
        {
            "name": "preview-feature-x",
            "services": [],
            "preview": {"branch": "feature/x", "url": "http://feature-x.test", "expires_in": "5h"},
        }
    ]
    monkeypatch.setattr(main, "load_config", lambda: None)
    monkeypatch.setattr(main, "list_environments", lambda: preview_env)
    with TestClient(main.app) as client:
        page = client.get("/").text
        assert "feature/x" in page
        assert "http://feature-x.test" in page
        assert "expires in 5h" in page


def test_create_preview_redirects(monkeypatch):
    monkeypatch.setattr(main, "preview", lambda action, branch: f"Preview {action} queued")
    with make_client(monkeypatch) as client:
        response = client.post(
            "/previews/create", data={"branch": "feature/x"}, follow_redirects=False
        )
        assert response.status_code == 303
        assert "Preview create queued" in unquote(response.headers["location"])

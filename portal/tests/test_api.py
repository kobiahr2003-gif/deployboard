import hashlib

import pytest
from fastapi.testclient import TestClient

from app import main
from app.auth import find_user, load_tokens


def sha(token):
    return hashlib.sha256(token.encode()).hexdigest()


@pytest.fixture
def client(monkeypatch, tmp_path):
    tokens = tmp_path / "tokens"
    tokens.write_text(
        "# name role sha256\n"
        f"kobi deployer {sha('deploy-secret')}\n"
        f"grafana viewer {sha('view-secret')}\n"
    )
    monkeypatch.setenv("TOKENS_FILE", str(tokens))
    monkeypatch.setattr(main, "load_config", lambda: None)
    monkeypatch.setattr(main, "list_environments", lambda: [{"name": "statuspulse"}])
    monkeypatch.setattr(main, "is_managed", lambda namespace: namespace == "statuspulse")
    monkeypatch.setattr(main, "history", lambda ns, dep: [{"revision": 3}])
    with TestClient(main.app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_load_tokens_skips_bad_lines(tmp_path):
    path = tmp_path / "tokens"
    path.write_text(f"# comment\nbad line\nx admin {sha('a')}\nok viewer {sha('b')}\n")
    users = load_tokens(str(path))
    assert [user["name"] for user in users] == ["ok"]
    assert find_user("b", users)["name"] == "ok"
    assert find_user("wrong", users) is None


def test_missing_and_invalid_token(client):
    assert client.get("/api/whoami").status_code == 401
    assert client.get("/api/whoami", headers=auth("nope")).status_code == 401


def test_whoami(client):
    response = client.get("/api/whoami", headers=auth("view-secret"))
    assert response.json() == {"name": "grafana", "role": "viewer"}


def test_viewer_can_read_but_not_deploy(client):
    assert client.get("/api/environments", headers=auth("view-secret")).status_code == 200
    response = client.post(
        "/api/services/statuspulse/statuspulse-web/deploy",
        json={"tag": "abc1234"},
        headers=auth("view-secret"),
    )
    assert response.status_code == 403


def test_deployer_deploy_records_user(client, monkeypatch):
    calls = []
    monkeypatch.setattr(main, "trigger", lambda *args: calls.append(args) or "Deploy queued")
    response = client.post(
        "/api/services/statuspulse/statuspulse-web/deploy",
        json={"tag": "abc1234"},
        headers=auth("deploy-secret"),
    )
    assert response.json() == {"message": "Deploy queued"}
    assert calls == [("deploy", "statuspulse", "statuspulse-web", "abc1234", "kobi")]


def test_unmanaged_namespace_404(client):
    response = client.post(
        "/api/services/kube-system/coredns/rollback", headers=auth("deploy-secret")
    )
    assert response.status_code == 404


def test_history(client):
    response = client.get(
        "/api/services/statuspulse/statuspulse-web/history", headers=auth("view-secret")
    )
    assert response.json() == [{"revision": 3}]


def test_bad_tag_is_400(client):
    response = client.post(
        "/api/services/statuspulse/statuspulse-web/deploy",
        json={"tag": "bad;tag"},
        headers=auth("deploy-secret"),
    )
    assert response.status_code == 400
    assert "Invalid image tag" in response.json()["detail"]


def test_preview_action_checked(client):
    response = client.post(
        "/api/previews", json={"action": "explode", "branch": "x"}, headers=auth("deploy-secret")
    )
    assert response.status_code == 400

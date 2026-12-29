import json

import httpx
import pytest

from opsctl import main as opsctl


def fake_client(routes: dict) -> httpx.Client:
    """A client whose answers come from a dict: (method, path) -> (status, json)."""
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        status, body = routes[(request.method, request.url.path)]
        return httpx.Response(status, json=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    client.seen = seen
    return client


@pytest.fixture(autouse=True)
def token(monkeypatch, tmp_path):
    monkeypatch.setenv("OPSCTL_TOKEN", "t0ken")
    monkeypatch.setenv("OPSCTL_URL", "http://portal.test")
    monkeypatch.setattr(opsctl, "TOKEN_FILE", tmp_path / "none")


def args(*argv):
    return opsctl.parser().parse_args(list(argv))


def test_whoami_sends_bearer_token():
    client = fake_client({("GET", "/api/whoami"): (200, {"name": "kobi", "role": "deployer"})})
    assert opsctl.cmd_whoami(args("whoami"), client) == "kobi (deployer)"
    assert client.seen[0].headers["Authorization"] == "Bearer t0ken"


def test_envs_table():
    envs = [
        {"name": "statuspulse", "preview": None, "services": [
            {"name": "statuspulse-web", "version": "abc1234", "ready": 2,
             "desired": 2, "healthy": True}]},
        {"name": "preview-x", "services": [],
         "preview": {"branch": "feature/x", "expires_in": "3h"}},
    ]
    client = fake_client({("GET", "/api/environments"): (200, envs)})
    out = opsctl.cmd_envs(args("envs"), client)
    assert "statuspulse-web" in out and "2/2" in out and "Healthy" in out
    assert "feature/x, 3h left" in out


def test_deploy_posts_tag():
    client = fake_client({
        ("POST", "/api/services/statuspulse/statuspulse-web/deploy"): (200, {"message": "queued"})
    })
    out = opsctl.cmd_deploy(args("deploy", "statuspulse", "statuspulse-web", "abc1234"), client)
    assert out == "queued"
    assert json.loads(client.seen[0].content) == {"tag": "abc1234"}


def test_error_detail_is_shown():
    client = fake_client({("POST", "/api/previews"): (403, {"detail": "Role deployer required"})})
    with pytest.raises(opsctl.OpsError, match="403: Role deployer required"):
        opsctl.cmd_preview(args("preview", "create", "feature/x"), client)


def test_no_token(monkeypatch):
    monkeypatch.delenv("OPSCTL_TOKEN")
    with pytest.raises(opsctl.OpsError, match="No token"):
        opsctl.settings()


def test_main_returns_1_on_error(monkeypatch, capsys):
    monkeypatch.delenv("OPSCTL_TOKEN")
    assert opsctl.main(["whoami"]) == 1
    assert "No token" in capsys.readouterr().err

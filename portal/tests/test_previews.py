from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from app import jenkins
from app.janitor import expired
from app.kube import expires_in, preview_info

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def namespace(name, labels=None, annotations=None):
    return SimpleNamespace(
        metadata=SimpleNamespace(name=name, labels=labels, annotations=annotations)
    )


def test_expires_in():
    now = int(NOW.timestamp())
    assert expires_in(str(now + 5 * 3600), NOW) == "5h"
    assert expires_in(str(now + 600), NOW) == "10m"
    assert expires_in(str(now - 1), NOW) == "expired"
    assert expires_in(None, NOW) == "-"


def test_preview_info_only_for_previews():
    assert preview_info(namespace("statuspulse", {"deployboard.io/managed": "true"})) is None
    info = preview_info(
        namespace(
            "preview-feature-x",
            {"deployboard.io/preview": "true"},
            {"deployboard.io/branch": "feature/x", "deployboard.io/url": "http://x.test"},
        )
    )
    assert info["branch"] == "feature/x"
    assert info["url"] == "http://x.test"


def test_janitor_deletes_only_expired_previews():
    past = str(int(NOW.timestamp()) - 60)
    future = str(int(NOW.timestamp()) + 3600)
    preview = {"deployboard.io/preview": "true"}
    namespaces = [
        namespace("preview-old", preview, {"deployboard.io/expires-at": past}),
        namespace("preview-new", preview, {"deployboard.io/expires-at": future}),
        namespace("statuspulse", preview, {"deployboard.io/expires-at": past}),
        namespace("preview-no-label", {}, {"deployboard.io/expires-at": past}),
    ]
    assert expired(namespaces, NOW) == ["preview-old"]


def test_preview_rejects_bad_branch():
    with pytest.raises(jenkins.DeployError):
        jenkins.preview("create", "feature; rm -rf /")
    with pytest.raises(jenkins.DeployError):
        jenkins.preview("create", "../main")


def test_preview_sends_branch(monkeypatch):
    monkeypatch.setenv("JENKINS_USER", "bot")
    monkeypatch.setenv("JENKINS_TOKEN", "secret")
    sent = {}

    def fake_post(url, data, auth, timeout):
        sent.update(url=url, data=data)
        return httpx.Response(201)

    monkeypatch.setattr(jenkins.httpx, "post", fake_post)
    jenkins.preview("create", "feature/login")
    assert sent["url"].endswith("/job/preview/buildWithParameters")
    assert sent["data"]["BRANCH"] == "feature/login"
    assert sent["data"]["REQUESTED_BY"] == "deployboard-portal"

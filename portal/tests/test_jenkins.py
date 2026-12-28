import httpx
import pytest

from app import jenkins


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("JENKINS_URL", "http://jenkins.test")
    monkeypatch.setenv("JENKINS_USER", "bot")
    monkeypatch.setenv("JENKINS_TOKEN", "secret")


def test_rejects_bad_names():
    with pytest.raises(jenkins.DeployError):
        jenkins.validate("Bad_Namespace", "web")
    with pytest.raises(jenkins.DeployError):
        jenkins.validate("statuspulse", "web; rm -rf /")


def test_rejects_bad_tag():
    with pytest.raises(jenkins.DeployError):
        jenkins.validate("statuspulse", "web", "abc $(whoami)")


def test_accepts_good_values():
    jenkins.validate("statuspulse", "statuspulse-web", "bdda094")


def test_trigger_sends_parameters(configured, monkeypatch):
    sent = {}

    def fake_post(url, data, auth, timeout):
        sent.update(url=url, data=data, auth=auth)
        return httpx.Response(201)

    monkeypatch.setattr(jenkins.httpx, "post", fake_post)
    message = jenkins.trigger("deploy", "statuspulse", "statuspulse-web", "bdda094")
    assert sent["url"] == "http://jenkins.test/job/deploy/buildWithParameters"
    assert sent["data"]["IMAGE_TAG"] == "bdda094"
    assert sent["auth"] == ("bot", "secret")
    assert "queued" in message


def test_trigger_without_credentials(monkeypatch):
    monkeypatch.delenv("JENKINS_USER", raising=False)
    monkeypatch.delenv("JENKINS_TOKEN", raising=False)
    with pytest.raises(jenkins.DeployError):
        jenkins.trigger("rollback", "statuspulse", "statuspulse-web")

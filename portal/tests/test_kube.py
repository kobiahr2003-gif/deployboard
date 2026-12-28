from datetime import UTC, datetime, timedelta

from app.kube import age, image_tag


def test_image_tag_with_registry_and_tag():
    assert image_tag("ghcr.io/kobi/statuspulse-web:abc1234") == "abc1234"


def test_image_tag_without_tag_is_latest():
    assert image_tag("nginx") == "latest"


def test_image_tag_with_registry_port_and_no_tag():
    assert image_tag("localhost:5000/portal") == "latest"


def test_image_tag_shortens_full_git_sha():
    sha = "bdda09419dd84e18c4454ea8b99de57f595d9d73"
    assert image_tag(f"ghcr.io/kobi/statuspulse-web:{sha}") == "bdda094"


def test_image_tag_with_digest():
    assert image_tag("nginx@sha256:0123456789abcdef") == "sha256:0123456"


def test_age():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert age(now - timedelta(minutes=5), now) == "5m"
    assert age(now - timedelta(hours=3), now) == "3h"
    assert age(now - timedelta(days=2), now) == "2d"
    assert age(None, now) == "-"

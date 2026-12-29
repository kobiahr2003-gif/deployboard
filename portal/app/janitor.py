"""Delete preview environments whose time is up. Runs as a Kubernetes CronJob."""

from datetime import UTC, datetime

from kubernetes import client

from app.kube import PREVIEW_LABEL, load_config


def expired(namespaces, now: datetime) -> list[str]:
    """Names of preview namespaces whose deployboard.io/expires-at has passed."""
    names = []
    for namespace in namespaces:
        name = namespace.metadata.name
        labels = namespace.metadata.labels or {}
        annotations = namespace.metadata.annotations or {}
        expires_at = annotations.get("deployboard.io/expires-at", "")
        if not name.startswith("preview-") or labels.get(PREVIEW_LABEL) != "true":
            continue
        if expires_at.isdigit() and int(expires_at) <= now.timestamp():
            names.append(name)
    return names


def main() -> None:
    load_config()
    core = client.CoreV1Api()
    namespaces = core.list_namespace(label_selector=f"{PREVIEW_LABEL}=true").items
    names = expired(namespaces, datetime.now(UTC))
    for name in names:
        print(f"Deleting expired preview environment {name}")
        core.delete_namespace(name)
    print(f"Checked {len(namespaces)} preview environments, deleted {len(names)}")


if __name__ == "__main__":
    main()

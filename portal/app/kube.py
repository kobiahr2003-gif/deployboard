"""Read what is running in the cluster, using the Kubernetes API."""

from datetime import UTC, datetime

from kubernetes import client, config

MANAGED_LABEL = "deployboard.io/managed=true"
PREVIEW_LABEL = "deployboard.io/preview"


def load_config() -> None:
    """Inside a pod use the ServiceAccount; on a laptop use ~/.kube/config."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()


def image_tag(image: str) -> str:
    """ghcr.io/me/web:abc123 -> abc123, nginx -> latest, x@sha256:... -> sha256:1234567"""
    if "@" in image:
        return image.split("@", 1)[1][:14]
    last_part = image.rsplit("/", 1)[-1]
    if ":" in last_part:
        tag = last_part.split(":", 1)[1]
        if len(tag) == 40 and all(ch in "0123456789abcdef" for ch in tag):
            return tag[:7]  # a full git SHA is too long to read; 7 chars, like GitHub
        return tag
    return "latest"


def age(timestamp, now=None) -> str:
    """Turn a timestamp into a short age like 5m, 3h or 2d."""
    if timestamp is None:
        return "-"
    now = now or datetime.now(UTC)
    seconds = int((now - timestamp).total_seconds())
    if seconds < 3600:
        return f"{max(seconds // 60, 0)}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def last_change(deployment):
    """When the last rollout of this deployment made progress."""
    for condition in deployment.status.conditions or []:
        if condition.type == "Progressing":
            return condition.last_update_time
    return deployment.metadata.creation_timestamp


def expires_in(expires_at: str | None, now=None) -> str:
    """'1767225600' (Unix time) -> '5h' left, or 'expired'."""
    if not expires_at or not expires_at.isdigit():
        return "-"
    now = now or datetime.now(UTC)
    seconds = int(expires_at) - int(now.timestamp())
    if seconds <= 0:
        return "expired"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h"


def preview_info(namespace) -> dict | None:
    """Branch, URL and time left, for preview namespaces only."""
    labels = namespace.metadata.labels or {}
    if labels.get(PREVIEW_LABEL) != "true":
        return None
    annotations = namespace.metadata.annotations or {}
    return {
        "branch": annotations.get("deployboard.io/branch", "?"),
        "url": annotations.get("deployboard.io/url", ""),
        "expires_in": expires_in(annotations.get("deployboard.io/expires-at")),
    }


def list_environments() -> list[dict]:
    """Every managed namespace, with its deployments, versions and health."""
    core = client.CoreV1Api()
    apps = client.AppsV1Api()
    environments = []
    for namespace in core.list_namespace(label_selector=MANAGED_LABEL).items:
        name = namespace.metadata.name
        services = []
        for deployment in apps.list_namespaced_deployment(name).items:
            desired = deployment.spec.replicas or 0
            ready = deployment.status.ready_replicas or 0
            containers = deployment.spec.template.spec.containers
            services.append(
                {
                    "name": deployment.metadata.name,
                    "version": ", ".join(image_tag(c.image) for c in containers),
                    "ready": ready,
                    "desired": desired,
                    "healthy": desired > 0 and ready == desired,
                    "last_change": age(last_change(deployment)),
                }
            )
        services.sort(key=lambda service: service["name"])
        environments.append(
            {"name": name, "services": services, "preview": preview_info(namespace)}
        )
    environments.sort(key=lambda environment: environment["name"])
    return environments


def is_managed(namespace: str) -> bool:
    """Only namespaces with the DeployBoard label may be deployed to."""
    labels = client.CoreV1Api().read_namespace(namespace).metadata.labels or {}
    key, value = MANAGED_LABEL.split("=")
    return labels.get(key) == value


def history(namespace: str, deployment: str) -> list[dict]:
    """Every revision of a deployment, newest first, from its ReplicaSets."""
    apps = client.AppsV1Api()
    current = apps.read_namespaced_deployment(deployment, namespace)
    selector = ",".join(
        f"{key}={value}" for key, value in current.spec.selector.match_labels.items()
    )
    revisions = []
    for replica_set in apps.list_namespaced_replica_set(
        namespace, label_selector=selector
    ).items:
        owners = replica_set.metadata.owner_references or []
        if not any(owner.name == deployment for owner in owners):
            continue
        annotations = replica_set.metadata.annotations or {}
        containers = replica_set.spec.template.spec.containers
        revisions.append(
            {
                "revision": int(annotations.get("deployment.kubernetes.io/revision", 0)),
                "version": ", ".join(image_tag(c.image) for c in containers),
                "cause": annotations.get("kubernetes.io/change-cause", "-"),
                "age": age(replica_set.metadata.creation_timestamp),
                "active": (replica_set.spec.replicas or 0) > 0,
            }
        )
    revisions.sort(key=lambda revision: revision["revision"], reverse=True)
    return revisions

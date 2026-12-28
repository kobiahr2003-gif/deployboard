"""Read what is running in the cluster, using the Kubernetes API."""

from datetime import UTC, datetime

from kubernetes import client, config

MANAGED_LABEL = "deployboard.io/managed=true"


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
        environments.append({"name": name, "services": services})
    environments.sort(key=lambda environment: environment["name"])
    return environments

"""Ask Jenkins to run the deploy job."""

import os
import re

import httpx

NAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$")


class DeployError(Exception):
    """Raised when a deploy or rollback request cannot be sent."""


def validate(namespace: str, deployment: str, tag: str | None = None) -> None:
    """Refuse anything that is not a plain Kubernetes name or image tag."""
    if not NAME.match(namespace) or not NAME.match(deployment):
        raise DeployError("Invalid namespace or deployment name")
    if tag is not None and not TAG.match(tag):
        raise DeployError("Invalid image tag")


def trigger(action: str, namespace: str, deployment: str, tag: str = "") -> str:
    """Queue the Jenkins deploy job and return a short message for the page."""
    validate(namespace, deployment, tag if action == "deploy" else None)
    url = os.environ.get("JENKINS_URL", "http://localhost:8090")
    job = os.environ.get("JENKINS_DEPLOY_JOB", "deploy")
    user = os.environ.get("JENKINS_USER", "")
    token = os.environ.get("JENKINS_TOKEN", "")
    if not user or not token:
        raise DeployError("Jenkins credentials are not configured")
    params = {
        "ACTION": action,
        "NAMESPACE": namespace,
        "DEPLOYMENT": deployment,
        "IMAGE_TAG": tag,
        "REQUESTED_BY": "deployboard-portal",
    }
    try:
        response = httpx.post(
            f"{url}/job/{job}/buildWithParameters",
            data=params,
            auth=(user, token),
            timeout=10,
        )
    except httpx.HTTPError as error:
        raise DeployError(f"Cannot reach Jenkins: {error}") from error
    if response.status_code != 201:
        raise DeployError(f"Jenkins answered {response.status_code}")
    return f"{action.capitalize()} of {deployment} in {namespace} queued in Jenkins"

"""Ask Jenkins to run the deploy and preview jobs."""

import os
import re

import httpx

NAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$")
BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")


class DeployError(Exception):
    """Raised when a deploy or rollback request cannot be sent."""


def validate(namespace: str, deployment: str, tag: str | None = None) -> None:
    """Refuse anything that is not a plain Kubernetes name or image tag."""
    if not NAME.match(namespace) or not NAME.match(deployment):
        raise DeployError("Invalid namespace or deployment name")
    if tag is not None and not TAG.match(tag):
        raise DeployError("Invalid image tag")


def run_job(job: str, params: dict, requested_by: str = "deployboard-portal") -> None:
    """Queue a Jenkins job with parameters, using the API token."""
    url = os.environ.get("JENKINS_URL", "http://localhost:8090")
    user = os.environ.get("JENKINS_USER", "")
    token = os.environ.get("JENKINS_TOKEN", "")
    if not user or not token:
        raise DeployError("Jenkins credentials are not configured")
    try:
        response = httpx.post(
            f"{url}/job/{job}/buildWithParameters",
            data={**params, "REQUESTED_BY": requested_by},
            auth=(user, token),
            timeout=10,
        )
    except httpx.HTTPError as error:
        raise DeployError(f"Cannot reach Jenkins: {error}") from error
    if response.status_code != 201:
        raise DeployError(f"Jenkins answered {response.status_code}")


def trigger(
    action: str,
    namespace: str,
    deployment: str,
    tag: str = "",
    requested_by: str = "deployboard-portal",
) -> str:
    """Queue a deploy or rollback and return a short message for the page."""
    validate(namespace, deployment, tag if action == "deploy" else None)
    run_job(
        os.environ.get("JENKINS_DEPLOY_JOB", "deploy"),
        {"ACTION": action, "NAMESPACE": namespace, "DEPLOYMENT": deployment, "IMAGE_TAG": tag},
        requested_by,
    )
    return f"{action.capitalize()} of {deployment} in {namespace} queued in Jenkins"


def preview(action: str, branch: str, requested_by: str = "deployboard-portal") -> str:
    """Queue creating or deleting the preview environment of a branch."""
    if not BRANCH.match(branch) or ".." in branch:
        raise DeployError("Invalid branch name")
    run_job(
        os.environ.get("JENKINS_PREVIEW_JOB", "preview"),
        {"ACTION": action, "BRANCH": branch},
        requested_by,
    )
    return f"Preview {action} for branch {branch} queued in Jenkins"

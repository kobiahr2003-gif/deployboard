"""opsctl - DeployBoard from the terminal.

Settings (environment variables):
  OPSCTL_URL    portal address, default http://localhost:8080
  OPSCTL_TOKEN  API token; if empty, read from ~/.config/opsctl/token
"""

import argparse
import os
import sys
from pathlib import Path

import httpx

TOKEN_FILE = Path.home() / ".config" / "opsctl" / "token"


class OpsError(Exception):
    """A problem to show the user, without a Python traceback."""


def settings() -> tuple[str, str]:
    url = os.environ.get("OPSCTL_URL", "http://localhost:8080").rstrip("/")
    token = os.environ.get("OPSCTL_TOKEN", "")
    if not token and TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text().strip()
    if not token:
        raise OpsError(f"No token. Set OPSCTL_TOKEN or put it in {TOKEN_FILE}")
    return url, token


def call(method: str, path: str, body: dict | None = None, client: httpx.Client | None = None):
    url, token = settings()
    client = client or httpx.Client(timeout=15)
    try:
        response = client.request(
            method, f"{url}{path}", json=body, headers={"Authorization": f"Bearer {token}"}
        )
    except httpx.HTTPError as error:
        raise OpsError(f"Cannot reach the portal at {url}: {error}") from error
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise OpsError(f"{response.status_code}: {detail}")
    return response.json()


def table(rows: list[list[str]]) -> str:
    """Plain aligned columns, like kubectl get."""
    widths = [max(len(str(row[i])) for row in rows) for i in range(len(rows[0]))]
    return "\n".join(
        "  ".join(str(cell).ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def cmd_whoami(args, client=None) -> str:
    user = call("GET", "/api/whoami", client=client)
    return f"{user['name']} ({user['role']})"


def cmd_envs(args, client=None) -> str:
    rows = [["ENVIRONMENT", "SERVICE", "VERSION", "READY", "STATUS", "PREVIEW"]]
    for env in call("GET", "/api/environments", client=client):
        preview = env.get("preview")
        note = f"{preview['branch']}, {preview['expires_in']} left" if preview else ""
        for service in env["services"] or [{}]:
            rows.append(
                [
                    env["name"],
                    service.get("name", "-"),
                    service.get("version", "-"),
                    f"{service['ready']}/{service['desired']}" if service else "-",
                    ("Healthy" if service.get("healthy") else "Degraded") if service else "-",
                    note,
                ]
            )
    return table(rows)


def cmd_history(args, client=None) -> str:
    path = f"/api/services/{args.namespace}/{args.deployment}/history"
    rows = [["REVISION", "VERSION", "AGE", "CAUSE"]]
    for rev in call("GET", path, client=client):
        mark = " *" if rev.get("active") else ""
        rows.append([f"{rev['revision']}{mark}", rev["version"], rev["age"], rev.get("cause", "")])
    return table(rows)


def cmd_deploy(args, client=None) -> str:
    path = f"/api/services/{args.namespace}/{args.deployment}/deploy"
    return call("POST", path, {"tag": args.tag}, client=client)["message"]


def cmd_rollback(args, client=None) -> str:
    path = f"/api/services/{args.namespace}/{args.deployment}/rollback"
    return call("POST", path, client=client)["message"]


def cmd_preview(args, client=None) -> str:
    body = {"action": args.action, "branch": args.branch}
    return call("POST", "/api/previews", body, client=client)["message"]


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="opsctl", description="DeployBoard from the terminal")
    sub = root.add_subparsers(dest="command", required=True)

    sub.add_parser("whoami", help="show who the token belongs to").set_defaults(run=cmd_whoami)
    sub.add_parser("envs", help="list environments and versions").set_defaults(run=cmd_envs)

    for name, run, help_text in [
        ("history", cmd_history, "revision history of a service"),
        ("rollback", cmd_rollback, "roll back to the previous revision"),
        ("deploy", cmd_deploy, "deploy an image tag"),
    ]:
        command = sub.add_parser(name, help=help_text)
        command.add_argument("namespace")
        command.add_argument("deployment")
        if name == "deploy":
            command.add_argument("tag")
        command.set_defaults(run=run)

    preview = sub.add_parser("preview", help="create or delete a preview environment")
    preview.add_argument("action", choices=["create", "delete"])
    preview.add_argument("branch")
    preview.set_defaults(run=cmd_preview)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        print(args.run(args))
    except OpsError as error:
        print(f"opsctl: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

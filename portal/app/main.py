"""DeployBoard portal: what is running in each environment, deploy and roll back.

The HTML pages are for people. The /api routes are for opsctl and need a token.
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.auth import require
from app.jenkins import DeployError, preview, trigger
from app.kube import history, is_managed, list_environments, load_config

Viewer = Annotated[dict, Depends(require("viewer"))]
Deployer = Annotated[dict, Depends(require("deployer"))]

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_config()
    yield


app = FastAPI(title="DeployBoard", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


class DeployRequest(BaseModel):
    tag: str


class PreviewRequest(BaseModel):
    action: str
    branch: str


def managed_or_404(namespace: str) -> None:
    if not is_managed(namespace):
        raise HTTPException(status_code=404, detail="Not a managed environment")


def queued(call) -> dict:
    """Run a Jenkins call and turn validation errors into HTTP 400."""
    try:
        return {"message": call()}
    except DeployError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/whoami")
def whoami(user: Viewer) -> dict:
    return {"name": user["name"], "role": user["role"]}


@app.get("/api/environments")
def environments(_user: Viewer) -> list[dict]:
    return list_environments()


@app.get("/api/services/{namespace}/{deployment}/history")
def api_history(namespace: str, deployment: str, _user: Viewer) -> list[dict]:
    managed_or_404(namespace)
    return history(namespace, deployment)


@app.post("/api/services/{namespace}/{deployment}/deploy")
def api_deploy(namespace: str, deployment: str, body: DeployRequest, user: Deployer) -> dict:
    managed_or_404(namespace)
    return queued(lambda: trigger("deploy", namespace, deployment, body.tag, user["name"]))


@app.post("/api/services/{namespace}/{deployment}/rollback")
def api_rollback(namespace: str, deployment: str, user: Deployer) -> dict:
    managed_or_404(namespace)
    return queued(lambda: trigger("rollback", namespace, deployment, "", user["name"]))


@app.post("/api/previews")
def api_preview(body: PreviewRequest, user: Deployer) -> dict:
    if body.action not in ("create", "delete"):
        raise HTTPException(status_code=400, detail="action must be create or delete")
    return queued(lambda: preview(body.action, body.branch.strip(), user["name"]))


@app.get("/", response_class=HTMLResponse)
def index(request: Request, message: str = ""):
    return templates.TemplateResponse(
        request, "index.html", {"environments": list_environments(), "message": message}
    )


@app.post("/previews/{action}")
def previews(action: str, branch: str = Form("")):
    if action not in ("create", "delete"):
        raise HTTPException(status_code=404, detail="Unknown action")
    try:
        message = preview(action, branch.strip())
    except DeployError as error:
        message = f"Error: {error}"
    return RedirectResponse(f"/?message={quote(message)}", status_code=303)


@app.get("/services/{namespace}/{deployment}", response_class=HTMLResponse)
def service(request: Request, namespace: str, deployment: str, message: str = ""):
    if not is_managed(namespace):
        raise HTTPException(status_code=404, detail="Not a managed environment")
    return templates.TemplateResponse(
        request,
        "service.html",
        {
            "namespace": namespace,
            "deployment": deployment,
            "revisions": history(namespace, deployment),
            "message": message,
        },
    )


@app.post("/services/{namespace}/{deployment}/{action}")
def act(namespace: str, deployment: str, action: str, tag: str = Form("")):
    if action not in ("deploy", "rollback"):
        raise HTTPException(status_code=404, detail="Unknown action")
    if not is_managed(namespace):
        raise HTTPException(status_code=404, detail="Not a managed environment")
    try:
        message = trigger(action, namespace, deployment, tag.strip())
    except DeployError as error:
        message = f"Error: {error}"
    return RedirectResponse(
        f"/services/{namespace}/{deployment}?message={quote(message)}", status_code=303
    )

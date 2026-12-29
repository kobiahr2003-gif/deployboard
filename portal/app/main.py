"""DeployBoard portal: what is running in each environment, deploy and roll back."""

from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.jenkins import DeployError, preview, trigger
from app.kube import history, is_managed, list_environments, load_config

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_config()
    yield


app = FastAPI(title="DeployBoard", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/environments")
def environments() -> list[dict]:
    return list_environments()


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

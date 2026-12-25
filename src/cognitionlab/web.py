"""Local-only control surface. Never accept paths, commands or endpoint URLs."""

import json
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .design import Study, estimate, schedule, templates
from .runs import Run, authorize


def application(root: Path, allowed: set[str]) -> FastAPI:
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    active: dict[str, subprocess.Popen] = {}
    guard = threading.Lock()

    @app.middleware("http")
    async def local(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if (
                request.headers.get("X-Lab") != "1"
                or request.headers.get("content-type", "").split(";")[0] != "application/json"
                or (origin and origin != "http://" + request.headers.get("host", ""))
            ):
                return JSONResponse({"detail": "local JSON requests only"}, 403)
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 6 or int(length) > 131072:
                return JSONResponse({"detail": "invalid request length"}, 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
            "object-src 'none'; base-uri 'none'; form-action 'none'"
        )
        return response

    @app.exception_handler(RequestValidationError)
    def bad_request(request: Request, exc: RequestValidationError):
        return JSONResponse(
            {"detail": "Invalid study. Check model names, costs, options and limits."}, 422
        )

    @app.exception_handler(ValueError)
    def invalid(request: Request, exc: ValueError):
        return JSONResponse({"detail": "Invalid configuration, budget or checkpoint."}, 422)

    @app.exception_handler(PermissionError)
    def denied(request: Request, exc: PermissionError):
        return JSONResponse({"detail": "Model not authorized by launcher."}, 403)

    def lookup(uid: str) -> Run:
        try:
            run = Run(root, uid)
            if run.db.is_file():
                return run
        except ValueError:
            pass
        raise HTTPException(404, "Unknown run")

    def status(run: Run) -> dict:
        state = run.status()
        child = active.get(run.uid)
        if child is not None and state["state"] != "complete":
            code = child.poll()
            if code is None:
                state.update(state="running", error=None)
            elif code:
                state.update(state="failed", error=state["error"] or "worker_failed")
        return state

    def launch(run: Run) -> dict:
        if status(run)["state"] in ("running", "complete"):
            raise HTTPException(409, "Run already active or complete")
        study, external, _ = run.plan()
        authorize(study, schedule(study, external), allowed)
        cmd = [sys.executable, "-m", "cognitionlab", "resume", run.uid, "--root", str(root)]
        for name in allowed:
            cmd.extend(["--allow-model", name])
        active[run.uid] = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        return status(run)

    @app.get("/api/templates")
    def catalog() -> dict:
        return {"templates": templates(), "live_models": sorted(allowed)}

    @app.post("/api/estimate")
    def forecast(study: Study) -> dict:
        return estimate(study, schedule(study))

    @app.post("/api/runs")
    def start(study: Study) -> dict:
        with guard:
            if sum(p.poll() is None for p in active.values()) >= 2:
                raise HTTPException(409, "Two workers already active")
            return launch(Run.create(root, study, allowed))

    @app.get("/api/runs")
    def history() -> list:
        result = []
        for db in sorted(
            root.glob("*/checkpoints.sqlite"), key=lambda p: p.stat().st_mtime, reverse=True
        ):
            try:
                result.append(status(Run(root, db.parent.name)))
            except (ValueError, sqlite3.Error, TypeError):
                continue
        return result

    @app.get("/api/runs/{uid}")
    def progress(uid: str) -> dict:
        return status(lookup(uid))

    @app.post("/api/runs/{uid}/stop")
    def stop(uid: str) -> dict:
        run = lookup(uid)
        if status(run)["state"] == "running":
            run.stop()
        return status(run)

    @app.post("/api/runs/{uid}/resume")
    def resume(uid: str) -> dict:
        with guard:
            if sum(p.poll() is None for p in active.values()) >= 2:
                raise HTTPException(409, "Two workers already active")
            return launch(lookup(uid))

    @app.get("/api/runs/{uid}/{kind}")
    def download(uid: str, kind: str) -> JSONResponse:
        run = lookup(uid)
        data: dict | list
        if kind == "config":
            data = run.plan()[0].model_dump(mode="json")
        elif kind == "rows":
            data = run.rows()
        elif kind in ("summary", "manifest"):
            path = run.path / f"{kind}.json"
            if not path.is_file() or path.is_symlink():
                raise HTTPException(409, "Export unavailable")
            data = json.loads(path.read_text())
        else:
            raise HTTPException(404, "Unknown export")
        return JSONResponse(
            data, headers={"Content-Disposition": f'attachment; filename="{uid}-{kind}.json"'}
        )

    static = Path(__file__).parent / "static"
    if static.is_dir():
        app.mount("/static", StaticFiles(directory=static))

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(static / "index.html")

    return app

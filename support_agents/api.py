from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4
import json
import logging
import os
import time

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from redis.exceptions import RedisError
from typing_extensions import Annotated

from .auth import Auth
from .memory import Memory
from .tools import ToolClient
from .workflow import Router, build_graph


WEB = Path(__file__).parent / "web"
log = logging.getLogger(__name__)


class Credentials(BaseModel):
    user: Annotated[str, StringConstraints(max_length=32)]
    password: Annotated[str, StringConstraints(max_length=256)]


class RunRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=600)]
    session_id: UUID


class RunStream(StreamingResponse):
    def __init__(self, stream, release):
        super().__init__(stream, media_type="text/event-stream", headers={
            "Cache-Control": "no-store", "X-Accel-Buffering": "no",
        })
        self.release = release

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.release()


def create_app():
    auth = Auth("SUPPORT", {"alice": "alice", "bob": "bob"})
    memory = Memory(os.getenv("SUPPORT_REDIS_URL"))
    graph = build_graph(Router(), ToolClient(float(os.getenv("SUPPORT_TOOL_TIMEOUT", "8"))))
    audit = logging.Logger("support.audit", level=logging.INFO)
    active_runs = set()

    @asynccontextmanager
    async def lifespan(app):
        path = Path(os.getenv("SUPPORT_DATA_DIR", "data")) / "audit.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=2, encoding="utf-8")
        audit.addHandler(handler)
        try:
            yield
        finally:
            await memory.close()
            audit.removeHandler(handler)
            handler.close()

    app = FastAPI(title="Harbour Support Agents", lifespan=lifespan)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html")

    @app.get("/api/config")
    def config():
        return {"demo": auth.demo, "memory": "redis" if memory.redis is not None else "in-process"}

    @app.post("/api/login")
    def login(body: Credentials):
        return auth.login(body.user, body.password)

    @app.post("/api/runs")
    async def run(body: RunRequest, account: str = Depends(auth.require)):
        session_id = str(body.session_id)
        run_key = (account, session_id)
        if run_key in active_runs:
            raise HTTPException(409, "This session already has an active run.")
        if len(active_runs) >= 4:
            raise HTTPException(429, "All run slots are busy. Retry shortly.", headers={"Retry-After": "2"})
        active_runs.add(run_key)
        run_id = str(uuid4())

        def event(kind, **data):
            payload = {"type": kind, "run_id": run_id, **data}
            audit.info(json.dumps({
                "type": kind, "run_id": run_id, "node": data.get("node"), "status": data.get("status"),
                "elapsed_ms": data.get("elapsed_ms"), "time_unix": time.time(),
            }))
            return f"event: {kind}\ndata: {json.dumps(payload)}\n\n"

        async def stream():
            start = perf_counter()
            yield event("started", status="running")
            complete = False
            try:
                try:
                    previous = await memory.get(account, session_id)
                except RedisError:
                    previous = None
                    yield event("warning", node="memory", status="unavailable", note="Session memory is unavailable.")
                review = None
                async for update in graph.astream({
                    "account": account, "message": body.message, "previous_order": previous,
                }, stream_mode="updates"):
                    for node, output in update.items():
                        if node == "router":
                            routes = [name for name, enabled in (
                                ("orders", output["wants_orders"]), ("policy", output["topic"])
                            ) if enabled]
                            yield event("routed", node=node, routes=routes, status="routed", source=output["route_source"])
                        elif node in ("orders", "policy") and output:
                            if confirmed := output.get("confirmed_order"):
                                try:
                                    await memory.remember(account, session_id, confirmed)
                                except RedisError:
                                    yield event("warning", node="memory", status="unavailable",
                                                note="The order was verified but this turn could not be saved.")
                            yield event("receipt", node=node, **output[f"{node}_receipt"])
                        elif node == "review":
                            review = output
                            yield event("reviewed", node=node, status=output["outcome"], handoff=output["handoff"])
                complete = True
                yield event(
                    "done", status=review["outcome"], answer=review["answer"], handoff=review["handoff"],
                    elapsed_ms=round((perf_counter() - start) * 1000),
                )
            except Exception:
                log.exception("Support workflow failed for run %s", run_id)
                complete = True
                yield event("error", status="failed", note="The run stopped unexpectedly. Retry or share the run ID.")
            finally:
                if not complete:
                    audit.info(json.dumps({"type": "interrupted", "run_id": run_id, "time_unix": time.time()}))

        return RunStream(stream(), lambda: active_runs.discard(run_key))

    app.mount("/static", StaticFiles(directory=WEB, check_dir=False), name="static")
    return app

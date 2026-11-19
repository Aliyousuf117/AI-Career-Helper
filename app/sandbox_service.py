"""Code-check service: runs learners' code for stage checks in its own container.

In Docker this runs with no network, no secrets and a read-only file system, and listens on a
Unix socket shared with the web container (docker-compose.yml). The web app calls it when
SANDBOX_SOCKET is set. Start: uvicorn app.sandbox_service:app --uds /run/sandbox/sandbox.sock
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from app.services import sandbox

app = FastAPI(
    title="AI Career Helper code checker", docs_url=None, redoc_url=None, openapi_url=None
)


class RunRequest(BaseModel):
    task: dict[str, Any]
    code: str
    include_hidden: bool = False


@app.post("/run")
async def run(req: RunRequest) -> dict[str, Any]:
    result = await sandbox.run_local(req.task, req.code, include_hidden=req.include_hidden)
    return asdict(result)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}

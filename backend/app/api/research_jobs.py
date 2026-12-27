"""Local historical evidence only. Never dispatch a simulation during lookup."""
import asyncio
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request
from starlette.responses import JSONResponse

from app.simulation.executor import completion

router = APIRouter(prefix="/research-jobs", tags=["research-jobs"])
JobId = Annotated[str, Path(pattern="^[0-9a-f]{32}$", max_length=32)]
HEADERS = {"Cache-Control": "no-store"}
JOB_HEADER = "X-Research-Job-Id"


class CompletionHeader:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        accepted = []
        token = completion.set(accepted)

        async def respond(message):
            if message["type"] == "http.response.start" and message["status"] == 200 and accepted:
                message["headers"].append((b"x-research-job-id", accepted[0].encode()))
            await send(message)
        try:
            await self.app(scope, receive, respond)
        finally:
            completion.reset(token)


def response(data, status=200):
    return JSONResponse(data, status_code=status, headers=HEADERS)


def evidence(event):
    return dict(**event.model_dump(mode="json"), historical=True, read_only=True,
                authority="NONE", execution_eligible=False)


def read(store, job_id=None, result=False, limit=10, offset=0):
    if job_id is None:
        jobs = store.recent(limit, offset)
        return response(dict(jobs=[evidence(e) for e in jobs], unindexed_files=store.orphans))
    event, body = store.lookup(job_id)
    if event is None:
        return response({"code": "JOB_NOT_FOUND"}, 404)
    if not result:
        return response(evidence(event))
    if body is None:
        return response({"code": "RECEIPT_" + event.state}, 409)
    return response({"job": evidence(event), **body})


async def lookup(request, *args, **kwargs):
    state = request.app.state
    if getattr(state, "recovery_draining", False):
        return response({"code": "DRAINING"}, 503)
    if state.research_journal is None:
        return response({"code": "STORE_DISABLED"}, 503)
    # Shield actual reads so a disconnected client cannot grow the executor queue.
    if len(state.research_reads) >= 4:
        return response({"code": "STORE_BUSY"}, 429)
    task = asyncio.create_task(asyncio.to_thread(read, state.research_journal, *args, **kwargs))
    state.research_reads.add(task)

    def finished(done):
        state.research_reads.discard(done)
        if not done.cancelled():
            done.exception()
    task.add_done_callback(finished)
    try:
        return await asyncio.wait_for(asyncio.shield(task), 15)
    except Exception:
        return response({"code": "STORE_UNAVAILABLE"}, 503)


@router.get("")
async def recent(request: Request, limit: int = Query(10, ge=1, le=25), offset: int = Query(0, ge=0, le=255)):
    return await lookup(request, limit=limit, offset=offset)


@router.get("/{job_id}")
async def detail(request: Request, job_id: JobId):
    return await lookup(request, job_id)


@router.get("/{job_id}/result")
async def result(request: Request, job_id: JobId):
    return await lookup(request, job_id, True)

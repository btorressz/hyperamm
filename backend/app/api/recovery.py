"""Read-only operator diagnostics. No caller-supplied paths or maintenance actions."""
import asyncio

from fastapi import APIRouter, Request
from starlette.responses import JSONResponse

from app.recovery.status import runtime_status

router = APIRouter(prefix="/recovery", tags=["recovery"])
HEADERS = {"Cache-Control": "no-store"}


class RecoveredReadOnly:
    def __init__(self, app, *, kill_path):
        self.app = app
        self.kill_path = kill_path

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and getattr(scope["app"].state, "recovery_read_only", False):
            if scope["method"] not in {"GET", "HEAD", "OPTIONS"} and (
                    scope["method"], scope["path"]) != ("POST", self.kill_path):
                return await JSONResponse({"code": "RESTORE_REVIEW_REQUIRED"}, 403, headers=HEADERS)(
                    scope, receive, send)
        await self.app(scope, receive, send)


@router.get("/status")
async def status(request: Request):
    state = request.app.state
    if state.recovery_draining:
        return JSONResponse({"code": "DRAINING"}, 503, headers=HEADERS)
    task = state.recovery_task
    if task is None or task.done():
        task = asyncio.create_task(asyncio.to_thread(runtime_status, state, state.recovery_settings))
        state.recovery_task = task
        task.add_done_callback(lambda done: done.exception() if not done.cancelled() else None)
    try:
        data = await asyncio.wait_for(asyncio.shield(task), timeout=20)
        return JSONResponse(data, headers=HEADERS)
    except TimeoutError:
        return JSONResponse({"code": "RECOVERY_SCAN_IN_PROGRESS"}, 503, headers=HEADERS)
    except Exception:
        return JSONResponse({"code": "RECOVERY_STATUS_UNAVAILABLE"}, 503, headers=HEADERS)

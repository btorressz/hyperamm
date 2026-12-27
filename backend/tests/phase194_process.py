"""Subprocess fixture for loopback restart and process-death maintenance checks."""
import os
import signal
import sys
from pathlib import Path

from phase192_process import forbid_private_transport


def killed(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)


def main():
    forbid_private_transport()
    action, *args = sys.argv[1:]
    if action in {"serve", "serve:review-cleanup"}:
        import uvicorn
        if action == "serve:review-cleanup":
            from app import main as backend

            stop_runtime = backend.stop_runtime

            async def stop_then_kill(*args):
                await stop_runtime(*args)
                killed()

            backend.stop_runtime = stop_then_kill
        uvicorn.run("app.main:app", host="127.0.0.1", port=int(args[0]), workers=1, proxy_headers=False)
        return

    from app.recovery import backup
    from app.recovery.__main__ import main as cli

    action, boundary = action.split(":")
    if boundary == "during-copy":
        backup._sync = killed
    elif boundary == "before-publish":
        backup._publish = killed
    elif boundary == "after-publish":
        publish = backup._publish

        def publish_then_kill(*args):
            publish(*args)
            killed()

        backup._publish = publish_then_kill
    elif boundary in {"before-leases", "partial-leases"}:
        from app.config import get_settings

        settings = get_settings()
        target = Path(settings.recovery_backup_root if boundary == "before-leases" else settings.venue_intent_store_root)
        lease = backup.lease

        def fault(path, **kwargs):
            if path == target:
                killed()
            return lease(path, **kwargs)

        backup.lease = fault
    elif boundary == "during-inventory":
        names = backup._store_names

        def fault(domain, *args):
            if domain == "venue":
                killed()
            return names(domain, *args)

        backup._store_names = fault
    elif boundary == "during-verification":
        stream = backup._stream

        def fault(*args, **kwargs):
            stream(*args, **kwargs)
            killed()

        backup._stream = fault
    elif boundary == "during-staged-validation":
        describe = backup._describe

        def fault(domain, path, *args):
            evidence = describe(domain, path, *args)
            if path.parent.name.startswith(".stage-"):
                killed()
            return evidence

        backup._describe = fault
    elif boundary == "during-rollback-comparison":
        from app.config import get_settings

        venue = Path(get_settings().venue_intent_store_root)
        open_store = backup.open_store

        def fault(domain, path, *args, **kwargs):
            owner = open_store(domain, path, *args, **kwargs)
            if domain == "venue" and path == venue:
                killed()
            return owner

        backup.open_store = fault
    else:
        raise ValueError(f"unknown fixture boundary: {boundary}")
    sys.argv[1:] = [action, *args]
    raise SystemExit(cli())


if __name__ == "__main__":
    main()

"""Subprocess fixture for loopback restart and process-death maintenance checks."""
import os
import signal
import sys

from phase192_process import forbid_private_transport


def killed(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)


def main():
    forbid_private_transport()
    action, *args = sys.argv[1:]
    if action == "serve":
        import uvicorn
        uvicorn.run("app.main:app", host="127.0.0.1", port=int(args[0]), workers=1, proxy_headers=False)
        return

    from app.recovery import backup
    from app.recovery.__main__ import main as cli

    action, boundary = action.split(":")
    if boundary == "during-copy":
        backup._sync = killed
    else:
        backup._publish = killed
    sys.argv[1:] = [action, *args]
    raise SystemExit(cli())


if __name__ == "__main__":
    main()

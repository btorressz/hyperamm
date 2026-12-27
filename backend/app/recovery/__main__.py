"""Trusted local operator entry point. All output uses fixed redacted fields."""
import argparse
import json
from pathlib import Path

from app.config import get_settings
from app.deployment import validate_local_deployment

from . import backup, status
from .backup_contract import APPLICATION_VERSION


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="action", required=True)
    commands.add_parser("preflight", help="Check configured domains without writing or initializing them")
    commands.add_parser("backup", help="Capture all configured domains after clean backend shutdown")
    verify = commands.add_parser("verify", help="Fully verify a sealed backup, restore or rehearsal")
    verify.add_argument("generation")
    for action in ("restore", "rehearse", "rollback-review"):
        command = commands.add_parser(action, help="Verify and copy into an empty owner-only parent")
        command.add_argument("backup")
        command.add_argument("destination")
        if action == "rehearse":
            command.add_argument("--target-version", required=True, help="Version of the installed candidate")
    return root


def summarize(seal):
    manifest = seal.manifest
    return dict(backup_id=manifest.backup_id, application_version=manifest.application_version,
                snapshot=manifest.state, authority=manifest.authority, file_count=manifest.file_count,
                total_bytes=manifest.total_bytes, verified_at=manifest.verified_at.isoformat(),
                stores=[{"domain": item.domain, "schema": item.schema_version, "identity": item.identity,
                         "count": item.count, "sequence": item.sequence} for item in manifest.stores])


def main():
    args = parser().parse_args()
    try:
        validate_local_deployment()
        settings = get_settings()
        if args.action == "preflight":
            stores = status.preflight(settings)
            failed = any(info["state"] in {"UNAVAILABLE", "DEGRADED", "INCOMPATIBLE"} for info in stores.values())
            print(json.dumps(dict(state="BLOCKED" if failed else "INSPECTED",
                                  application_version=APPLICATION_VERSION, stores=stores), sort_keys=True))
            return int(failed)
        if args.action == "backup":
            seal = backup.create_backup(settings)
            result = summarize(seal) | dict(state="VERIFIED", generation="backup-" + seal.manifest.backup_id)
        elif args.action == "verify":
            with backup.verified_generation(args.generation, settings) as (seal, _):
                result = summarize(seal) | dict(state="VERIFIED", generation=Path(args.generation).name)
        else:
            if args.action == "rehearse":
                backup.require(args.target_version == APPLICATION_VERSION, "APPLICATION_VERSION_INCOMPATIBLE")
            kind = "rehearsal" if args.action == "rehearse" else "restore"
            seal = backup.stage_restore(args.backup, args.destination, settings, kind=kind)
            result = summarize(seal) | dict(state="RESTORE_REVIEW_REQUIRED", promotion="MANUAL_OFFLINE_REVIEW",
                                            generation=kind + "-" + seal.manifest.backup_id)
            if args.action == "rehearse":
                result.update(state="COMPATIBLE_COPY_VERIFIED", migrations=[])
            if args.action == "rollback-review":
                result.update(backup.rollback_evidence(settings, seal))
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps(dict(state="BLOCKED", code=backup.error_code(exc), authority="NONE")))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

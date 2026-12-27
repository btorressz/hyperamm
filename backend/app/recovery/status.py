"""Redacted diagnostics built from existing store owners or offline readers."""
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
from time import monotonic

from app.research_replay import recovery as vault_recovery

from . import backup
from .backup_contract import APPLICATION_VERSION


def component(domain, state, *, code=None, counts=None):
    checked = state in {"VERIFIED", "QUARANTINED"}
    return dict(state=state, configured=state != "UNCONFIGURED", schema=backup.SCHEMAS[domain],
                integrity="VERIFIED" if checked else state,
                verified_at=backup.now().isoformat() if checked else None,
                code=code, counts=counts or {}, authority="NONE")


def failure(domain, exc):
    code = backup.error_code(exc)
    state = ("INCOMPATIBLE" if code == "SCHEMA_INCOMPATIBLE" else
             "DEGRADED" if code in ("OWNER_BUSY", "WAL_CHECKPOINT_REQUIRED") else "UNAVAILABLE")
    return component(domain, state, code=code)


def venue_counts(owner):
    with owner.lock:
        owner._check_storage()
        evidence = owner.diagnostics()
    fields = ("unresolved_intent_count", "unknown_exposure_count", "cancel_uncertainty_count",
              "pending_accounting_count", "unmanaged_order_count")
    return {name: evidence[name] for name in fields}


def inspect_domain(domain, root, settings, deadline, *, owner=None, active=False):
    if root is None:
        return component(domain, "UNCONFIGURED")
    try:
        if domain == "historical":
            with backup.lease(root, exclusive=False) as fd:
                groups, stages = vault_recovery.inventory(fd)
                pending = len(groups["required"] - groups["manifest"])
                if groups["required"] != groups["manifest"] or not groups["required"] <= groups["json"]:
                    return component(domain, "DEGRADED", code="HISTORICAL_BUNDLE_INCOMPLETE",
                                     counts=dict(pending_manifests=pending))
                if stages:
                    return component(domain, "DEGRADED", code="UNEXPECTED_STORE_ENTRY")
                counts = vault_recovery.validated_counts(root, fd, groups, lambda: backup.budget(deadline))
            return component(domain, "VERIFIED", counts=counts)
        with ExitStack() as stack:
            if not active:
                fd = stack.enter_context(backup.lease(root, exclusive=False))
                owner = backup.open_store(domain, root, fd, settings, deadline=deadline)
                stack.callback(owner.close)
            if owner is None or not owner.ready:
                return component(domain, "UNAVAILABLE", code="STORE_OWNER_UNAVAILABLE")
            if domain == "research":
                return component(domain, "VERIFIED", counts=owner.recovery_counts())
            return component(domain, "QUARANTINED", code="INDEPENDENT_RECONCILIATION_REQUIRED",
                             counts=venue_counts(owner))
    except Exception as exc:
        return failure(domain, exc)


def preflight(settings, *, deadline=None):
    deadline = deadline if deadline is not None else monotonic() + backup.WORK_SECONDS
    roots = backup.configured(settings)
    extra = [Path(path) for path in (settings.recovery_backup_root, settings.recovery_restore_root) if path]
    backup.disjoint([*roots.values(), *extra])
    report = {}
    for domain in backup.DOMAINS:
        root = roots.get(domain)
        try:
            if root is not None:
                backup.require_active_path(root)
            report[domain] = inspect_domain(domain, root, settings, deadline)
        except backup.RecoveryError as exc:
            report[domain] = failure(domain, exc)
    for path in extra:
        with backup.lease(path, exclusive=False):
            pass
    return report


def last_backup(settings, deadline):
    if settings.recovery_backup_root is None:
        return dict(state="UNCONFIGURED")
    parent = Path(settings.recovery_backup_root)
    try:
        with backup.lease(parent, exclusive=False) as fd:
            names = backup._entries(fd, backup.MAX_GENERATIONS)
            candidates = [name for name in names if backup.GENERATION.fullmatch(name) and name.startswith("backup-")]
            stages = sum(name.startswith(".stage-backup-") for name in names if backup.STAGE.fullmatch(name))
            if not candidates:
                return dict(state="MISSING", incomplete_stages=stages)
            name = max(candidates, key=lambda n: (os.stat(n, dir_fd=fd, follow_symlinks=False).st_mtime_ns, n))
            with backup.verified_generation(parent / name, settings, kind="backup", deadline=deadline) as (seal, _):
                return dict(state="VERIFIED", captured_at=seal.manifest.verified_at.isoformat(),
                            verified_at=backup.now().isoformat(), stores=[s.domain for s in seal.manifest.stores],
                            file_count=seal.manifest.file_count, total_bytes=seal.manifest.total_bytes,
                            scope=seal.manifest.state, incomplete_stages=stages)
    except Exception as exc:
        code = backup.error_code(exc)
        return dict(state="INCOMPATIBLE" if "INCOMPATIBLE" in code else "UNAVAILABLE", code=code)


@contextmanager
def retained_research(root, settings):
    """Preserve verified receipt reads while overlapping configuration blocks writers."""
    with backup.lease(root, exclusive=False) as fd:
        owner = backup.open_store("research", root, fd, settings, deadline=monotonic() + backup.WORK_SECONDS)
        try:
            yield owner
        finally:
            owner.close()


def recovered_open(settings):
    """Hold shared generation leases throughout a recovered API lifespan."""
    resources = ExitStack()
    try:
        root = Path(settings.recovery_restore_root)
        backup.disjoint((root, *backup.configured(settings).values()))
        seal, sources = resources.enter_context(backup.verified_generation(root, settings, kind="restore"))
        readers = {}
        for domain in ("research", "venue"):
            if domain in sources:
                path, fd = sources[domain]
                owner = backup.open_store(domain, path, fd, settings)
                resources.callback(owner.close)
                readers[domain] = owner
        return resources.pop_all(), seal, {name: path for name, (path, _) in sources.items()}, readers
    finally:
        resources.close()


def runtime_status(state, settings):
    deadline = monotonic() + backup.WORK_SECONDS
    recovered = settings.recovery_restore_root is not None
    roots = state.recovery_roots if recovered else backup.configured(settings)
    owners = {"research": state.research_journal, "venue": state.runtime.venue_intent_journal}
    stores = {}
    for domain in backup.DOMAINS:
        code = state.recovery_startup_errors.get(domain)
        if code:
            stores[domain] = component(domain, "INCOMPATIBLE" if "INCOMPATIBLE" in code else "UNAVAILABLE", code=code)
        else:
            stores[domain] = inspect_domain(domain, roots.get(domain), settings, deadline,
                                            owner=owners.get(domain), active=True)
    latest = last_backup(settings, deadline)
    store_states = {store["state"] for store in stores.values()}
    if recovered:
        overall = "BLOCKED" if state.recovery_error else "RESTORE_REVIEW_REQUIRED"
    elif state.recovery_draining:
        overall = "DRAINING"
    elif "INCOMPATIBLE" in store_states or latest["state"] == "INCOMPATIBLE":
        overall = "INCOMPATIBLE"
    elif store_states & {"UNAVAILABLE", "DEGRADED"} or latest["state"] == "UNAVAILABLE":
        overall = "DEGRADED"
    elif "QUARANTINED" in store_states:
        overall = "QUARANTINED"
    elif store_states == {"UNCONFIGURED"}:
        overall = "UNCONFIGURED"
    else:
        overall = "VERIFIED"
    return dict(contract_version="phase194-status-v1", application_version=APPLICATION_VERSION,
                state=overall, mode="RECOVERED_READ_ONLY" if recovered else "ORDINARY",
                verified_at=backup.now().isoformat(), stores=stores, backup=latest,
                compatibility="INCOMPATIBLE" if overall == "INCOMPATIBLE" else
                "UNKNOWN" if overall in {"BLOCKED", "DEGRADED", "UNCONFIGURED", "DRAINING"} else "SUPPORTED",
                recovery_code=state.recovery_error, signed_testnet="BLOCKED", authority="NONE")

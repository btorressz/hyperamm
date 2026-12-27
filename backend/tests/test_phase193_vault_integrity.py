"""Real Phase 16 bytes, local integrity, and process-death acceptance."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import threading

import pytest

from app.research_replay import storage
from app.research_replay.integrity import MANIFEST_VERSION, MAX_MANIFEST_BYTES, validate_manifest
from app.research_replay.provenance import describe_provenance
from app.research_replay.storage import (
    DuplicateIdentityError, HistoricalStorage, StorageCorruptionError, StorageError,
)
from app.research_replay.validation import ImportValidationError, canonical_bytes, validate_bytes
from test_phase161a_contracts import sample
from test_phase161b_importers import entry, vault
from test_phase162_replay import capture, request_for

FIXTURES = Path(__file__).with_name("fixtures")
FROZEN = (
    ("recorded", "btc-capture", "f5b6a9c52deec6f45565b1d79628ec445670b449f2d5a2977d258728f42cae47"),
    ("gap", "BTC-gap-fixture", "f8581b8d879ab08f1e53759781c2432b3dab2128ebd3b8d446c4d010ace43e2c"),
)


def write_private(path, raw):
    path.touch(mode=0o600)
    path.write_bytes(raw)


def wire(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def populate_legacy(vault):
    for label, identity, digest in FROZEN:
        raw = (FIXTURES / f"phase193-legacy-{label}.json").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        write_private(entry(vault, identity), raw)


def manifest_path(vault, dataset):
    return entry(vault, dataset.dataset_id).with_suffix(".manifest")


def test_legacy_bytes_and_component_fingerprints_survive_explicit_upgrade(vault):
    populate_legacy(vault)
    assert vault.list_ids() == tuple(sorted(item[1] for item in FROZEN))
    for _, identity, digest in FROZEN:
        path = entry(vault, identity)
        body = path.read_bytes()
        inode = path.stat().st_ino
        old = vault.read(identity)
        assert vault.integrity(identity).status == "LEGACY_VALIDATED"
        assert set(p.suffix for p in path.parent.iterdir()) <= {".json", ".manifest", ".required"}
        status = vault.upgrade_manifest(identity)
        assert status.status == "VERIFIED_MANIFEST" and status.manifest_version == MANIFEST_VERSION
        assert status.canonical_body_sha256 == digest
        manifest = manifest_path(vault, old)
        manifest_before = manifest.read_bytes()
        assert vault.upgrade_manifest(identity) == status
        assert manifest.read_bytes() == manifest_before
        assert path.read_bytes() == body and path.stat().st_ino == inode
        assert vault.read(identity) == old
        verified = validate_manifest(manifest_before)
        provenance = describe_provenance(old)
        for field in ("dataset_fingerprint", "source_fingerprint", "observations_fingerprint", "gaps_fingerprint"):
            assert getattr(verified, field) == getattr(provenance, field)
        assert verified.source == old.source and verified.source_event_time_policy == provenance.source_event_time_policy
        assert verified.authority == "NONE" and verified.read_only


def test_new_admission_validates_manifest_and_stays_idempotent_on_upgrade(vault):
    dataset = vault.save(sample(native=False))
    assert vault.read(dataset.dataset_id) == dataset
    manifest = manifest_path(vault, dataset)
    assert manifest.read_bytes() == manifest.with_suffix(".required").read_bytes()
    accepted = validate_manifest(manifest.read_bytes())
    assert accepted.source.use_attestation == "SYNTHETIC_LOCAL_ONLY"
    assert accepted.source.provider == "SYNTHETIC"
    assert not accepted.source.source_authenticated and not accepted.source.licensing_independently_verified
    assert accepted.verified_l2_event_time_count == 0 and not accepted.continuous_history_verified
    assert vault.upgrade_manifest(dataset.dataset_id).status == "VERIFIED_MANIFEST"
    with pytest.raises(DuplicateIdentityError, match="dataset identity"):
        vault.save(dataset)


@pytest.mark.parametrize("field,value", [
    ("dataset_id", "another-dataset"),
    ("canonical_body_sha256", "1" * 64),
    ("dataset_fingerprint", "1" * 64),
    ("source_fingerprint", "1" * 64),
    ("observations_fingerprint", "1" * 64),
    ("gaps_fingerprint", "1" * 64),
    ("observation_count", 3),
    ("gap_count", 2),
    ("coverage_start", "2025-01-01T00:00:00Z"),
    ("coverage_end", "2027-01-01T00:00:00Z"),
    ("coverage_status", "PARTIAL"),
    ("market", "ETH"),
    ("source_event_time_policy", "SYNTHETIC_TIMES_NOT_EXCHANGE_VERIFIED"),
    ("verified_l2_event_time_count", 0),
    ("dataset_schema_version", "phase16-replay-v2"),
    ("timestamp_convention", "PROVIDER_TIMES"),
    ("created_at", "2026-10-01"),
    ("read_only", False),
    ("authority", "TRADE"),
    ("source.source_id", "different-capture"),
    ("source.collection_method", "OFFICIAL_SDK_REST"),
    ("source.provider", "UNKNOWN"),
    ("source.source_kind", "UNKNOWN"),
    ("source.use_attestation", "LICENSE_APPROVED"),
    ("source.source_authenticated", True),
    ("source.licensing_independently_verified", True),
    ("credential", "fixture-secret"),
])
def test_valid_shape_or_repeated_bytes_cannot_override_dataset_bindings(vault, field, value):
    dataset = vault.save(sample())
    path = manifest_path(vault, dataset)
    altered = json.loads(path.read_bytes())
    if field.startswith("source."):
        altered["source"][field.split(".")[1]] = value
    else:
        altered[field] = value
    # Even when both artifacts agree, every supported field is checked against the body.
    path.write_bytes(wire(altered))
    path.with_suffix(".required").write_bytes(wire(altered))
    with pytest.raises(StorageCorruptionError):
        vault.read(dataset.dataset_id)


@pytest.mark.parametrize("damage,status", [
    ("absent", "MANIFEST_MISSING"),
    ("truncated", "UNVERIFIABLE"),
    ("duplicate-key", "UNVERIFIABLE"),
    ("oversized", "UNVERIFIABLE"),
    ("future", "UNSUPPORTED_VERSION"),
    ("wrong-creation-time", "UNVERIFIABLE"),
    ("no-requirement", "UNVERIFIABLE"),
    ("extra-link", "UNVERIFIABLE"),
    ("missing-body", "DATASET_MISSING"),
    ("mode", "UNVERIFIABLE"),
    ("fifo", "UNVERIFIABLE"),
    ("symlink", "UNVERIFIABLE"),
])
def test_damaged_manifest_states(vault, tmp_path, damage, status):
    dataset = vault.save(sample())
    path = manifest_path(vault, dataset)
    if damage == "absent":
        path.unlink()
    elif damage == "truncated":
        path.write_bytes(b'{"contract_version":')
    elif damage == "duplicate-key":
        path.write_bytes(b'{"authority":"NONE",' + path.read_bytes()[1:])
    elif damage == "oversized":
        path.write_bytes(b" " * (MAX_MANIFEST_BYTES + 1))
    elif damage in ("future", "wrong-creation-time"):
        payload = json.loads(path.read_bytes())
        payload.update({"contract_version": "phase193-integrity-v2"} if damage == "future"
                       else {"created_at": "2024-01-01T00:00:00Z"})
        path.write_bytes(wire(payload))
    elif damage == "no-requirement":
        path.with_suffix(".required").unlink()
    elif damage == "extra-link":
        os.link(path, tmp_path / "another-manifest")
    elif damage == "missing-body":
        path.with_suffix(".json").unlink()
    elif damage == "mode":
        path.chmod(0o644)
    else:
        path.unlink()
        if damage == "fifo":
            os.mkfifo(path, 0o600)
        else:
            path.symlink_to(path.with_suffix(".required"))
    with pytest.raises(StorageCorruptionError) as exc:
        vault.integrity(dataset.dataset_id)
    assert exc.value.integrity_status == status
    with pytest.raises(StorageCorruptionError):
        vault.list_ids()


def test_permissive_dataset_fails_closed(vault):
    dataset = vault.save(sample())
    entry(vault, dataset.dataset_id).chmod(0o644)
    with pytest.raises(StorageCorruptionError):
        vault.read(dataset.dataset_id)


def test_recomputed_dataset_fingerprint_cannot_hide_a_body_replacement(vault):
    dataset = vault.save(sample())
    changed = sample(gaps=True)
    assert changed.dataset_id == dataset.dataset_id and changed.dataset_fingerprint != dataset.dataset_fingerprint
    entry(vault, dataset.dataset_id).write_bytes(canonical_bytes(changed))
    with pytest.raises(StorageCorruptionError, match="binding"):
        vault.read(dataset.dataset_id)


def test_changed_file_inode_detected_even_when_replacement_has_exact_bytes(vault, tmp_path, monkeypatch):
    dataset = vault.save(sample())
    path = entry(vault, dataset.dataset_id)
    replacement = tmp_path / "replacement"
    write_private(replacement, path.read_bytes())
    real_validate = storage.validate_bytes

    def replace_after_read(raw):
        parsed = real_validate(raw)
        if replacement.exists():
            replacement.replace(path)
        return parsed

    monkeypatch.setattr(storage, "validate_bytes", replace_after_read)
    with pytest.raises(StorageCorruptionError, match="changed"):
        vault.read(dataset.dataset_id)


def test_root_replaced_after_pinned_lookup_is_rejected(vault, tmp_path, monkeypatch):
    dataset = vault.save(sample())
    root = Path(vault.root)
    real_validate = storage.validate_bytes

    def replace_after_lookup(raw):
        parsed = real_validate(raw)
        root.rename(tmp_path / "displaced")
        root.mkdir(mode=0o700)
        return parsed

    monkeypatch.setattr(storage, "validate_bytes", replace_after_lookup)
    with pytest.raises(StorageCorruptionError, match="directory changed"):
        vault.read(dataset.dataset_id)
    assert not list(root.iterdir())
    assert entry(HistoricalStorage(tmp_path / "displaced"), dataset.dataset_id).is_file()


def test_orphan_named_manifest_cannot_break_or_upgrade_an_unrelated_legacy_vault(vault):
    populate_legacy(vault)
    orphan = entry(vault, "orphan").with_suffix(".manifest")
    write_private(orphan, b"invalid")
    assert vault.list_ids() == tuple(sorted(item[1] for item in FROZEN))
    assert vault.integrity("btc-capture").status == "LEGACY_VALIDATED"
    with pytest.raises(StorageCorruptionError, match="dataset missing"):
        vault.read("orphan")
    assert orphan.read_bytes() == b"invalid"


def with_identity(dataset, dataset_id, source_id, *, market=None):
    payload = dataset.model_dump(mode="json")
    payload.update(dataset_id=dataset_id, dataset_fingerprint=None)
    payload["source"]["source_id"] = source_id
    if market:
        payload["market"] = payload["source"]["market"] = market
        for observation in payload["observations"]:
            observation["market"] = market
    return validate_bytes(wire(payload))


def test_dedup_uses_capture_identity_not_observation_hash(vault):
    first = vault.save(sample())
    source_id = first.source.source_id
    same_content = with_identity(first, "distinct-provenance", "independent-capture")
    synthetic = with_identity(sample(native=False), "synthetic", source_id)
    other_market = with_identity(first, "eth-capture", source_id, market="ETH")
    vault.save(same_content)
    vault.save(synthetic)
    vault.save(other_market)
    assert describe_provenance(first).observations_fingerprint == describe_provenance(same_content).observations_fingerprint
    assert describe_provenance(first).source_fingerprint != describe_provenance(same_content).source_fingerprint
    with pytest.raises(DuplicateIdentityError, match="different canonical body"):
        vault.save(sample(gaps=True))
    with pytest.raises(DuplicateIdentityError, match="source identity"):
        vault.save(with_identity(sample(gaps=True), "colliding-capture", source_id))
    changed_generation = capture(times=(0, 1, 4, 5), gaps=((1, 4, "DISCONNECT"),), generations=[1, 1, 2, 2])
    conflicting = with_identity(changed_generation, "same-declared-capture", source_id)
    with pytest.raises(DuplicateIdentityError, match="source identity"):
        vault.save(conflicting)
    new_capture = with_identity(changed_generation, "new-declared-capture", "observer-restarted")
    vault.save(new_capture)
    assert vault.read(new_capture.dataset_id) == new_capture
    assert len(vault.list_ids()) == 5


def test_full_capacity_preserves_all_existing_evidence(vault):
    source = sample()
    for i in range(255):
        dataset = with_identity(source, f"legacy-{i}", f"old-capture-{i}")
        write_private(entry(vault, dataset.dataset_id), canonical_bytes(dataset))
    assert vault.save(source) == source
    root = Path(vault.root)
    before = {p.name: hashlib.sha256(p.read_bytes()).digest() for p in root.iterdir()}
    with pytest.raises(StorageError, match="capacity"):
        vault.save(with_identity(source, "overflow", "overflow-capture"))
    assert {p.name: hashlib.sha256(p.read_bytes()).digest() for p in root.iterdir()} == before
    assert len(vault.list_ids()) == 256


def test_concurrent_reads_and_writes_use_the_same_manifest_commit(vault, monkeypatch):
    dataset = sample()
    reached, resume = threading.Event(), threading.Event()
    link = os.link

    def pause(stage, name, **kwargs):
        if name.endswith(".manifest"):
            reached.set()
            assert resume.wait(5)
        return link(stage, name, **kwargs)

    monkeypatch.setattr(storage.os, "link", pause)
    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(vault.save, dataset)
        try:
            assert reached.wait(5)
            read = pool.submit(vault.integrity, dataset.dataset_id)
            duplicate = pool.submit(vault.save, dataset)
            assert not read.done() and not duplicate.done()
        finally:
            resume.set()
        assert first.result(timeout=5) == dataset
        assert read.result(timeout=5).status == "VERIFIED_MANIFEST"
        with pytest.raises(DuplicateIdentityError):
            duplicate.result(timeout=5)


def test_timeout_and_close_do_not_leak_directory_lock(vault, monkeypatch):
    with storage.open_directory(vault.root) as fd:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        monkeypatch.setattr(storage, "LOCK_TIMEOUT_SECONDS", 0.01)
        with pytest.raises(StorageError, match="timed out"):
            vault.list_ids()
    assert vault.save(sample()) == sample()


@pytest.mark.parametrize("fault", ["fsync", "unlink"])
def test_rollback_at_manifest_commit_preserves_existing_legacy_body(vault, monkeypatch, fault):
    populate_legacy(vault)
    identity = FROZEN[0][1]
    path = entry(vault, identity)
    body = path.read_bytes()
    publish = path.with_suffix(".manifest")
    fsync, unlink = os.fsync, os.unlink
    injected = False

    def bad_fsync(fd):
        nonlocal injected
        if fault == "fsync" and publish.exists() and stat.S_ISDIR(os.fstat(fd).st_mode) and not injected:
            injected = True
            raise OSError("fixture")
        return fsync(fd)

    def bad_unlink(name, **kwargs):
        nonlocal injected
        if fault == "unlink" and publish.exists() and name.startswith(".stage-") and not injected:
            injected = True
            raise OSError("fixture")
        return unlink(name, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(storage.os, "fsync", bad_fsync)
        patch.setattr(storage.os, "unlink", bad_unlink)
        with pytest.raises(StorageError):
            vault.upgrade_manifest(identity)
    assert injected and path.read_bytes() == body and not publish.exists()
    with pytest.raises(StorageCorruptionError, match="manifest missing"):
        vault.read(identity)
    assert vault.upgrade_manifest(identity).status == "VERIFIED_MANIFEST"


@pytest.mark.parametrize("invalid", [
    "future-dataset", "unknown-provider", "rights", "synthetic-event-time", "missing-gap",
    "generation-regression", "provider-time-regression", "duplicate-json-key", "decimal", "timestamp",
])
def test_invalid_inputs_never_receive_integrity_metadata(vault, invalid):
    dataset = (capture(times=(0, 1, 4, 5), gaps=((1, 4, "DISCONNECT"),), generations=[1, 1, 2, 2])
               if invalid in {"missing-gap", "generation-regression"}
               else capture(native=invalid != "synthetic-event-time"))
    bad = dataset.model_dump(mode="json")
    bad["dataset_fingerprint"] = None
    if invalid == "future-dataset":
        bad["contract_version"] = "phase16-replay-v2"
    elif invalid == "unknown-provider":
        bad["source"]["provider"] = "UNKNOWN"
    elif invalid == "rights":
        bad["source"]["use_attestation"] = "LICENSE_APPROVED"
    elif invalid == "synthetic-event-time":
        bad["observations"][0]["source_event_time_verified"] = True
    elif invalid == "missing-gap":
        bad["gaps"] = []
    elif invalid == "generation-regression":
        bad["observations"][-1]["connection_generation"] = 1
    elif invalid == "provider-time-regression":
        points = [point for point in bad["observations"] if point["kind"] == "L2"]
        points[1]["source_timestamp"] = points[0]["source_timestamp"]
    elif invalid == "decimal":
        point = next(point for point in bad["observations"] if point["order_book"])
        point["order_book"]["bids"][0]["price"] = "1e1000"
    elif invalid == "timestamp":
        bad["observations"][0]["received_at"] = "2026-05-01"
    raw = wire(bad)
    if invalid == "duplicate-json-key":
        raw = b'{"dataset_id":"duplicate",' + raw[1:]
    with pytest.raises(ImportValidationError):
        vault.save(validate_bytes(raw))
    assert not list(Path(vault.root).iterdir())


def child(vault, operation, identity, *, killed=False):
    process = subprocess.run([sys.executable, __file__, vault.root, operation, identity],
                             capture_output=True, text=True, timeout=35)
    if killed:
        assert process.returncode == -signal.SIGKILL, process.stderr
        return None
    assert process.returncode == 0, process.stderr
    return json.loads(process.stdout)


def test_frozen_vault_restarts_before_and_after_upgrade(vault):
    populate_legacy(vault)
    result = child(vault, "scan", "-")
    assert result == {identity: "LEGACY_VALIDATED" for _, identity, _ in FROZEN}
    for _, identity, digest in FROZEN:
        path = entry(vault, identity)
        before = path.read_bytes()
        assert child(vault, "upgrade", identity) == "VERIFIED_MANIFEST"
        assert child(vault, "inspect", identity) == ["VERIFIED_MANIFEST", digest]
        assert path.read_bytes() == before
        assert child(vault, "upgrade", identity) == "VERIFIED_MANIFEST"
    assert child(vault, "scan", "-") == {identity: "VERIFIED_MANIFEST" for _, identity, _ in FROZEN}


@pytest.mark.parametrize("boundary,status", [
    ("before-body-stage", "DATASET_MISSING"),
    ("before-body", "DATASET_MISSING"),
    ("after-body-sync", "MANIFEST_MISSING"),
    ("before-manifest-link", "MANIFEST_MISSING"),
    ("after-manifest-link", "UNVERIFIABLE"),
    ("after-manifest-sync", "VERIFIED_MANIFEST"),
])
def test_sigkill_publication_windows(vault, boundary, status):
    populate_legacy(vault)
    original = sample()
    new = with_identity(original, "interrupted", "new-source")
    new_path = entry(vault, new.dataset_id)
    child(vault, boundary, new.dataset_id, killed=True)
    assert child(vault, "inspect", "btc-capture")[0] == "LEGACY_VALIDATED"
    assert child(vault, "inspect", new.dataset_id)[0] == status
    assert new_path.with_suffix(".required").is_file()
    if status == "VERIFIED_MANIFEST":
        assert vault.read(new.dataset_id) == new
    elif status == "MANIFEST_MISSING":
        body = new_path.read_bytes()
        assert child(vault, "upgrade", new.dataset_id) == "VERIFIED_MANIFEST"
        assert new_path.read_bytes() == body


def test_sigkill_during_explicit_upgrade_preserves_legacy_bytes(vault):
    populate_legacy(vault)
    identity = "btc-capture"
    path = entry(vault, identity)
    body = path.read_bytes()
    child(vault, "upgrade-before-manifest-link", identity, killed=True)
    assert child(vault, "inspect", identity)[0] == "MANIFEST_MISSING"
    assert child(vault, "upgrade", identity) == "VERIFIED_MANIFEST"
    assert child(vault, "upgrade", identity) == "VERIFIED_MANIFEST"
    assert path.read_bytes() == body


@pytest.mark.parametrize("boundary", ["during-read", "during-catalog"])
def test_reader_death_preserves_both_vault_classes(vault, boundary):
    populate_legacy(vault)
    vault.upgrade_manifest("btc-capture")
    root = Path(vault.root)
    before = {path.name: path.read_bytes() for path in root.iterdir()}
    child(vault, boundary, "btc-capture", killed=True)
    assert child(vault, "scan", "btc-capture") == {
        "BTC-gap-fixture": "LEGACY_VALIDATED", "btc-capture": "VERIFIED_MANIFEST",
    }
    assert {path.name: path.read_bytes() for path in root.iterdir()} == before


@pytest.mark.parametrize("where,status", [
    ("manifest", "UNVERIFIABLE"), ("body", "UNVERIFIABLE"), ("unknown", "UNVERIFIABLE"),
    ("future", "UNSUPPORTED_VERSION"),
])
def test_offline_damage_fails_on_fresh_process(vault, where, status):
    dataset = vault.save(sample())
    body = entry(vault, dataset.dataset_id)
    if where == "unknown":
        write_private(body.parent / "foreign", b"foreign")
        assert child(vault, "scan", "-") == status
        return
    if where == "body":
        body.write_bytes(b'{"broken":')
    elif where == "manifest":
        body.with_suffix(".manifest").write_bytes(b'{"broken":')
    else:
        manifest = body.with_suffix(".manifest")
        manifest.write_bytes(manifest.read_bytes().replace(b"phase193-integrity-v1", b"phase193-integrity-v9"))
    assert child(vault, "inspect", dataset.dataset_id)[0] == status


def test_api_diagnostics_and_fresh_replay_fail_closed(vault, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app, settings

    populate_legacy(vault)
    dataset = vault.save(with_identity(capture(), "api-capture", "api-independent-source"))
    monkeypatch.setattr(settings, "historical_replay_root", vault.root)
    api = "/api/v1/historical-replay"
    request = request_for(dataset).model_dump(mode="json")
    with TestClient(app) as client:
        response = client.get(api + "/dataset-summaries")
        assert response.headers["cache-control"] == "no-store"
        summaries = {row["dataset_id"]: row for row in response.json()}
        assert summaries["btc-capture"]["integrity"]["status"] == "LEGACY_VALIDATED"
        assert summaries[dataset.dataset_id]["integrity"]["status"] == "VERIFIED_MANIFEST"
        provenance = client.get(api + "/provenance", params={"dataset_id": dataset.dataset_id}).json()
        assert provenance["integrity"] == summaries[dataset.dataset_id]["integrity"]
        accepted = client.post(api + "/run", json=request)
        assert accepted.status_code == 200 and "integrity" not in accepted.json()["provenance"]
        manifest_path(vault, dataset).unlink()
        for rejected in (client.get(api + "/dataset-summaries"),
                         client.get(api + "/provenance", params={"dataset_id": dataset.dataset_id}),
                         client.post(api + "/run", json=request)):
            assert rejected.status_code == 422 and rejected.headers["cache-control"] == "no-store"
            assert rejected.json() == {"detail": {"integrity_status": "MANIFEST_MISSING"}}


def process(root, operation, identity):
    vault = HistoricalStorage(root)

    def kill():
        os.kill(os.getpid(), signal.SIGKILL)

    if operation in {"during-read", "during-catalog"}:
        read = HistoricalStorage._read

        def read_then_kill(cls, *args, **kwargs):
            read(*args, **kwargs)
            kill()

        HistoricalStorage._read = classmethod(read_then_kill)
        if operation == "during-read":
            vault.read(identity)
        else:
            vault.summaries()
        raise AssertionError("read boundary was not reached")
    if operation == "scan":
        try:
            return {item.dataset_id: item.integrity.status for item in vault.summaries()}
        except StorageCorruptionError as exc:
            return exc.integrity_status
    if operation == "inspect":
        before = len(list(Path("/proc/self/fd").iterdir()))
        try:
            evidence = vault.integrity(identity)
            return [evidence.status, evidence.canonical_body_sha256]
        except StorageCorruptionError as exc:
            return [exc.integrity_status, None]
        finally:
            assert before == len(list(Path("/proc/self/fd").iterdir()))
    if operation == "upgrade":
        return vault.upgrade_manifest(identity).status

    body = entry(vault, identity)
    publish = body.with_suffix(".manifest")
    link, fsync = os.link, os.fsync
    if operation == "before-body-stage":
        original = vault._publish

        def before_stage(fd, name, raw, **kwargs):
            if name == body.name:
                kill()
            return original(fd, name, raw, **kwargs)

        vault._publish = before_stage

    def crash_link(stage, name, **kwargs):
        if name == body.name and operation == "before-body":
            kill()
        if name == publish.name and operation.endswith("before-manifest-link"):
            kill()
        link(stage, name, **kwargs)
        if name == publish.name and operation == "after-manifest-link":
            kill()

    def crash_sync(fd):
        fsync(fd)
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            if operation == "after-body-sync" and body.exists() and not publish.exists():
                kill()
            if operation == "after-manifest-sync" and publish.exists() and publish.stat().st_nlink == 1:
                kill()

    os.link, os.fsync = crash_link, crash_sync
    if operation.startswith("upgrade-"):
        vault.upgrade_manifest(identity)
    else:
        vault.save(with_identity(sample(), identity, "new-source"))
    raise AssertionError("fault boundary was not reached")


if __name__ == "__main__":
    print(json.dumps(process(*sys.argv[1:])))

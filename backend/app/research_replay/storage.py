"""Owner-only append-only local historical evidence on a POSIX filesystem."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import fcntl
import hashlib
import os
import re
import secrets
import stat
import time

from .importers import file_state, open_directory, read_local_file
from .integrity import (
    MAX_MANIFEST_BYTES, HistoricalDatasetIntegrity, HistoricalDatasetIntegrityManifest,
    StorageCorruptionError, StorageError, UnsupportedManifestVersion, manifest_bytes, validate_manifest,
)
from .models import HistoricalDataset
from .summary import HistoricalVaultSummary
from .validation import MAX_BYTES, ImportValidationError, canonical_bytes, validate_bytes

MAX_DATASETS = 256
MAX_STAGES = 16
LOCK_TIMEOUT_SECONDS = 30
_ENTRY = re.compile(r"([0-9a-f]{64})\.(json|required|manifest)")


class DuplicateIdentityError(StorageError):
    pass


class DatasetMissingError(StorageCorruptionError):
    integrity_status = "DATASET_MISSING"


class ManifestMissingError(StorageCorruptionError):
    integrity_status = "MANIFEST_MISSING"


class ManifestVersionError(StorageCorruptionError):
    integrity_status = "UNSUPPORTED_VERSION"


def _filename(dataset_id: str) -> str:
    if not isinstance(dataset_id, str) or not 1 <= len(dataset_id) <= 120:
        raise StorageError("invalid dataset identity")
    # Phase 16 identifiers may contain '/', ':' and '..'; only their digest is a filename.
    try:
        return hashlib.sha256(dataset_id.encode("utf-8")).hexdigest() + ".json"
    except UnicodeError:
        raise StorageError("invalid dataset identity") from None


def _source_identity(dataset):
    return dataset.market, dataset.source.source_kind, dataset.source.source_id


def _stat(fd, name):
    try:
        return os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _state(fd, name):
    info = _stat(fd, name)
    return file_state(info) if info is not None else None


def _inode(info):
    return info.st_dev, info.st_ino


def _integrity(raw, manifest):
    return HistoricalDatasetIntegrity(
        status="VERIFIED_MANIFEST" if manifest else "LEGACY_VALIDATED",
        manifest_version=manifest.contract_version if manifest else None,
        canonical_body_sha256=manifest.canonical_body_sha256 if manifest else hashlib.sha256(raw).hexdigest(),
    )


class HistoricalStorage:
    """Keep the Phase 16 body and basename; add a durable requirement before it.

    A matching final manifest commits the required evidence. The caller must
    control the root and ancestors. Local hashes cannot resist a coordinated
    rewrite or rollback by the OS owner.
    """

    def __init__(self, root):
        self.root = os.fspath(root)

    def _check_directory(self, fd):
        with open_directory(self.root) as current:
            info = os.fstat(current)
            if _inode(info) != _inode(os.fstat(fd)):
                raise StorageCorruptionError("storage directory changed")
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise StorageError("storage root must be owner-only")

    @contextmanager
    def _locked(self, *, exclusive):
        try:
            with open_directory(self.root) as fd:
                mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
                deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
                while True:
                    try:
                        fcntl.flock(fd, mode | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise StorageError("historical vault lock timed out") from None
                        time.sleep(min(remaining, 0.025))
                try:
                    self._check_directory(fd)
                    yield fd
                    self._check_directory(fd)
                finally:
                    fcntl.flock(fd, fcntl.LOCK_UN)
        except (OSError, ImportValidationError):
            raise StorageError("local storage operation failed") from None

    @staticmethod
    def _entries(fd):
        entries: dict[str, set[str]] = {"json": set(), "required": set(), "manifest": set()}
        stages = 0
        with os.scandir(fd) as iterator:
            for entry in iterator:
                if entry.name.startswith(".stage-"):
                    stages += 1
                    if stages > MAX_STAGES:
                        raise StorageCorruptionError("too many abandoned storage stages")
                    info = entry.stat(follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_size > MAX_BYTES:
                        raise StorageCorruptionError("unsafe abandoned storage stage")
                    continue
                match = _ENTRY.fullmatch(entry.name)
                if not match:
                    raise StorageCorruptionError("unexpected storage entry")
                stem, kind = match.groups()
                entries[kind].add(stem)
                if len(entries[kind]) > MAX_DATASETS:
                    raise StorageCorruptionError("storage capacity exceeded")
        if (entries["required"] & entries["manifest"]) - entries["json"]:
            raise DatasetMissingError("stored dataset missing for committed manifest")
        return entries, stages

    @staticmethod
    def _manifest(raw, dataset, body):
        try:
            manifest = validate_manifest(raw)
            expected = HistoricalDatasetIntegrityManifest.from_dataset(dataset, body, manifest.created_at)
            if manifest_bytes(expected) != raw:
                raise StorageCorruptionError("historical manifest binding mismatch")
            return manifest
        except UnsupportedManifestVersion:
            raise ManifestVersionError("unsupported historical manifest version") from None

    @classmethod
    def _read(cls, fd, name, *, allow_pending=False):
        stem = name.removesuffix(".json")
        required_name, manifest_name = stem + ".required", stem + ".manifest"
        names = (name, required_name, manifest_name)
        try:
            states = {entry: _state(fd, entry) for entry in names}
            if states[name] is None:
                raise DatasetMissingError("stored dataset missing")
            raw = read_local_file(fd, name, owner_only=True)
            dataset = validate_bytes(raw)
            if canonical_bytes(dataset) != raw or _filename(dataset.dataset_id) != name:
                raise StorageCorruptionError("storage identity or canonical content mismatch")
            required = None
            expected = None
            if states[required_name] is not None:
                required = read_local_file(fd, required_name, max_bytes=MAX_MANIFEST_BYTES, owner_only=True)
                expected = cls._manifest(required, dataset, raw)
            manifest = None
            if states[manifest_name] is not None:
                published = read_local_file(fd, manifest_name, max_bytes=MAX_MANIFEST_BYTES, owner_only=True)
                if published != required:
                    cls._manifest(published, dataset, raw)
                    raise StorageCorruptionError("historical manifest requirement mismatch")
                manifest = expected
            elif required is not None and not allow_pending:
                raise ManifestMissingError("required historical manifest missing")
            if any(_state(fd, entry) != states[entry] for entry in names):
                raise StorageCorruptionError("historical evidence changed during verification")
            return dataset, raw, required, manifest
        except (OSError, ImportValidationError):
            raise StorageCorruptionError("stored historical evidence corrupt or unsafe") from None

    @classmethod
    def _read_id(cls, fd, dataset_id, *, allow_pending=False):
        evidence = cls._read(fd, _filename(dataset_id), allow_pending=allow_pending)
        if evidence[0].dataset_id != dataset_id:
            raise StorageCorruptionError("dataset identity hash collision")
        return evidence

    def read(self, dataset_id: str) -> HistoricalDataset:
        with self._locked(exclusive=False) as fd:
            return self._read_id(fd, dataset_id)[0]

    def inspect(self, dataset_id: str) -> tuple[HistoricalDataset, HistoricalDatasetIntegrity]:
        with self._locked(exclusive=False) as fd:
            dataset, raw, _, manifest = self._read_id(fd, dataset_id)
            return dataset, _integrity(raw, manifest)

    def integrity(self, dataset_id: str) -> HistoricalDatasetIntegrity:
        return self.inspect(dataset_id)[1]

    def _datasets(self, fd, stems, *, allow_pending=False):
        identities = set()
        for stem in sorted(stems):
            evidence = self._read(fd, stem + ".json", allow_pending=allow_pending)
            identity = _source_identity(evidence[0])
            if identity in identities:
                raise StorageCorruptionError("duplicate stored source identity")
            identities.add(identity)
            yield evidence

    def list_ids(self) -> tuple[str, ...]:
        with self._locked(exclusive=False) as fd:
            entries, _ = self._entries(fd)
            return tuple(sorted(dataset.dataset_id for dataset, *_ in self._datasets(fd, entries["json"])))

    def summaries(self) -> tuple[HistoricalVaultSummary, ...]:
        with self._locked(exclusive=False) as fd:
            entries, _ = self._entries(fd)
            summaries = (HistoricalVaultSummary.for_vault(dataset, _integrity(raw, manifest))
                         for dataset, raw, _, manifest in self._datasets(fd, entries["json"]))
            return tuple(sorted(summaries, key=lambda item: item.dataset_id))

    @staticmethod
    @contextmanager
    def _publish(fd, name, raw, *, max_bytes, preserve=None):
        stage = ".stage-" + secrets.token_hex(16)
        stage_info = None
        try:
            stage_fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            try:
                stage_info = os.fstat(stage_fd)
                with os.fdopen(stage_fd, "wb", closefd=False) as stream:
                    if stream.write(raw) != len(raw):
                        raise StorageError("short staged write")
                    stream.flush()
                    os.fsync(stage_fd)
            finally:
                os.close(stage_fd)
            if read_local_file(fd, stage, max_bytes=max_bytes, owner_only=True) != raw:
                raise StorageCorruptionError("staged content mismatch")
            os.link(stage, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            os.unlink(stage, dir_fd=fd)
            os.fsync(fd)
            yield
        except BaseException:
            # A syscall can succeed just before an exception is observed. Remove
            # only this stage's inode, including after a no-clobber link error.
            if stage_info is not None:
                for candidate in (stage, name):
                    info = _stat(fd, candidate)
                    if info is not None and _inode(info) == _inode(stage_info):
                        if candidate == name and preserve is not None and preserve():
                            continue
                        os.unlink(candidate, dir_fd=fd)
                os.fsync(fd)
            raise

    @staticmethod
    def _check_write_capacity(entries, stages, stem):
        if stages >= MAX_STAGES:
            raise StorageError("abandoned stage capacity reached")
        if any(len(stems) >= MAX_DATASETS and stem not in stems for stems in entries.values()):
            raise StorageError("storage capacity reached")

    @staticmethod
    def _new_manifest(dataset, raw):
        manifest = HistoricalDatasetIntegrityManifest.from_dataset(dataset, raw, datetime.now(timezone.utc))
        wire = manifest_bytes(manifest)
        validate_manifest(wire)
        return wire

    def save(self, dataset: HistoricalDataset) -> HistoricalDataset:
        # Canonical serialization forces full revalidation of nested frozen models.
        raw = canonical_bytes(dataset)
        admitted = validate_bytes(raw)
        name = _filename(admitted.dataset_id)
        stem = name.removesuffix(".json")
        required_name, manifest_name = stem + ".required", stem + ".manifest"
        with self._locked(exclusive=True) as fd:
            entries, stages = self._entries(fd)
            for existing, body, _, _ in self._datasets(fd, entries["json"]):
                if _filename(existing.dataset_id) == name:
                    if existing.dataset_id != admitted.dataset_id:
                        raise StorageCorruptionError("dataset identity hash collision")
                    if body != raw:
                        raise DuplicateIdentityError("dataset identity already stored with different canonical body")
                    raise DuplicateIdentityError("dataset identity already stored")
                if _source_identity(existing) == _source_identity(admitted):
                    raise DuplicateIdentityError("source identity already stored")
            self._check_write_capacity(entries, stages, stem)
            if stem in entries["manifest"]:
                raise StorageCorruptionError("historical manifest already exists without dataset")
            if stem in entries["required"]:
                prepared = read_local_file(fd, required_name, max_bytes=MAX_MANIFEST_BYTES, owner_only=True)
                self._manifest(prepared, admitted, raw)
                requirement = nullcontext()
            else:
                prepared = self._new_manifest(admitted, raw)

                def preserve_requirement():
                    if _stat(fd, name) is not None or _stat(fd, manifest_name) is not None:
                        return True
                    # The absence of the body must be durable before removing its fence.
                    os.fsync(fd)
                    return False

                requirement = self._publish(fd, required_name, prepared, max_bytes=MAX_MANIFEST_BYTES,
                                            preserve=preserve_requirement)
            with requirement:
                with self._publish(fd, name, raw, max_bytes=MAX_BYTES):
                    with self._publish(fd, manifest_name, prepared, max_bytes=MAX_MANIFEST_BYTES):
                        stored, body, _, _ = self._read_id(fd, admitted.dataset_id)
                        if body != raw:
                            raise StorageCorruptionError("dataset read-back mismatch")
                        self._check_directory(fd)
            return stored

    def upgrade_manifest(self, dataset_id: str) -> HistoricalDatasetIntegrity:
        """Explicitly attach v1 metadata to an unchanged, validated Phase 16 body."""
        name = _filename(dataset_id)
        stem = name.removesuffix(".json")
        with self._locked(exclusive=True) as fd:
            entries, stages = self._entries(fd)
            dataset, raw, required, manifest = self._read_id(fd, dataset_id, allow_pending=True)
            if manifest is not None:
                return _integrity(raw, manifest)
            self._check_write_capacity(entries, stages, stem)
            for existing, *_ in self._datasets(fd, entries["json"] - {stem}, allow_pending=True):
                if _source_identity(existing) == _source_identity(dataset):
                    raise StorageCorruptionError("duplicate stored source identity")
            prepared = required if required is not None else self._new_manifest(dataset, raw)
            if required is None:
                # The original body stays published. Any durable fence remains
                # required if upgrade stops before committing the final manifest.
                with self._publish(fd, stem + ".required", prepared, max_bytes=MAX_MANIFEST_BYTES,
                                   preserve=lambda: True):
                    pass
            with self._publish(fd, stem + ".manifest", prepared, max_bytes=MAX_MANIFEST_BYTES):
                _, body, _, verified = self._read_id(fd, dataset_id)
                if body != raw:
                    raise StorageCorruptionError("dataset changed during manifest upgrade")
                self._check_directory(fd)
            return _integrity(body, verified)

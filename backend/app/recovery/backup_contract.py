"""Canonical, versioned identity of a locally verified maintenance snapshot."""
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictInt, model_validator

from .contracts import Digest, RecoveryContract

try:
    APPLICATION_VERSION = version("hyperamm")
except PackageNotFoundError:
    APPLICATION_VERSION = "uninstalled"

MAX_FILES = 1100
MAX_BYTES = 5 * 1024**3
MAX_MANIFEST = 384 * 1024
Store = Literal["research", "venue", "historical"]
Token = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Count = Annotated[StrictInt, Field(ge=0, le=4096)]
Bytes = Annotated[StrictInt, Field(ge=0, le=MAX_BYTES)]


def canonical(value: RecoveryContract) -> bytes:
    return json.dumps(value.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


class BackupFile(RecoveryContract):
    name: Annotated[str, Field(pattern=r"^(research\.sqlite|venue\.sqlite|head|[0-9a-f]{64}\.(json|required|manifest))$")]
    size: Bytes
    sha256: Digest


class StoreSnapshot(RecoveryContract):
    domain: Store
    schema_version: Literal["research-sqlite-v1", "venue-sqlite-v1", "phase16-replay-v1+phase193-integrity-v1"]
    identity: Digest
    count: Count
    sequence: Count | None = None
    venue_journal_id: Token | None = None
    venue_binding_digest: Digest | None = None
    files: Annotated[tuple[BackupFile, ...], Field(max_length=MAX_FILES)]

    @model_validator(mode="after")
    def check_store(self):
        names = [item.name for item in self.files]
        if names != sorted(set(names)):
            raise ValueError("noncanonical store inventory")
        schemas = {"research": "research-sqlite-v1", "venue": "venue-sqlite-v1",
                   "historical": "phase16-replay-v1+phase193-integrity-v1"}
        if self.schema_version != schemas[self.domain]:
            raise ValueError("incompatible store snapshot")
        venue = self.domain == "venue"
        if venue != (self.venue_journal_id is not None) or venue != (self.venue_binding_digest is not None):
            raise ValueError("invalid venue binding")
        if (self.domain == "historical") != (self.sequence is None):
            raise ValueError("invalid journal sequence")
        return self


class Phase19BackupManifest(RecoveryContract):
    contract_version: Literal["phase194-backup-v1"] = "phase194-backup-v1"
    backup_id: Token
    application_version: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$", max_length=24)]
    created_at: AwareDatetime
    verified_at: AwareDatetime
    scope: Literal["ALL_CONFIGURED_STORES"] = "ALL_CONFIGURED_STORES"
    barrier: Literal["EXCLUSIVE_STORE_LEASES"] = "EXCLUSIVE_STORE_LEASES"
    state: Literal["COMPLETE_COORDINATED"] = "COMPLETE_COORDINATED"
    limitations: Literal["LOCAL_EVIDENCE_ONLY"] = "LOCAL_EVIDENCE_ONLY"
    authority: Literal["NONE"] = "NONE"
    read_only: Literal[True] = True
    stores: Annotated[tuple[StoreSnapshot, ...], Field(min_length=1, max_length=3)]
    file_count: Annotated[StrictInt, Field(ge=0, le=MAX_FILES)]
    total_bytes: Bytes

    @model_validator(mode="after")
    def check_inventory(self):
        domains = [item.domain for item in self.stores]
        if domains != sorted(set(domains)):
            raise ValueError("noncanonical backup scope")
        inventory = [file for store in self.stores for file in store.files]
        if self.file_count != len(inventory) or self.total_bytes != sum(file.size for file in inventory):
            raise ValueError("invalid backup inventory totals")
        if self.verified_at < self.created_at:
            raise ValueError("invalid backup chronology")
        return self


class BackupSeal(RecoveryContract):
    manifest: Phase19BackupManifest
    sha256: Digest

    @classmethod
    def for_manifest(cls, manifest):
        return cls(manifest=manifest, sha256=sha256(canonical(manifest)).hexdigest())

    @model_validator(mode="after")
    def check_digest(self):
        if self.sha256 != sha256(canonical(self.manifest)).hexdigest():
            raise ValueError("invalid manifest digest")
        return self

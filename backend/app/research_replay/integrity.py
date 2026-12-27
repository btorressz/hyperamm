"""Versioned local integrity evidence over unchanged Phase 16 dataset bytes."""
from datetime import datetime, timezone
import hashlib
import json
from typing import Literal

from pydantic import AwareDatetime, Field, StrictInt

from app.market_data.live_models import Evidence
from app.simulation.market_profiles import ResearchPerpMarketId
from .models import Fingerprint, HistoricalSource, Identifier
from .provenance import HistoricalDatasetProvenance, SourceEventTimePolicy, describe_provenance
from .validation import ImportValidationError, decode_payload

MANIFEST_VERSION = "phase193-integrity-v1"
MAX_MANIFEST_BYTES = 4096


class StorageError(ValueError):
    pass


class StorageCorruptionError(StorageError):
    integrity_status = "UNVERIFIABLE"


class UnsupportedManifestVersion(ImportValidationError):
    pass


class HistoricalDatasetIntegrityManifest(Evidence):
    contract_version: Literal["phase193-integrity-v1"] = MANIFEST_VERSION
    dataset_id: Identifier
    dataset_schema_version: Literal["phase16-replay-v1"]
    canonical_body_sha256: Fingerprint
    dataset_fingerprint: Fingerprint
    source_fingerprint: Fingerprint
    observations_fingerprint: Fingerprint
    gaps_fingerprint: Fingerprint
    market: ResearchPerpMarketId
    source: HistoricalSource
    observation_count: StrictInt = Field(ge=2, le=5000)
    gap_count: StrictInt = Field(ge=0, le=1024)
    coverage_start: AwareDatetime
    coverage_end: AwareDatetime
    coverage_status: Literal["PARTIAL", "UNKNOWN"]
    continuous_history_verified: Literal[False] = False
    timestamp_convention: Literal["UTC_RFC3339_RECEIPT_COVERAGE"] = "UTC_RFC3339_RECEIPT_COVERAGE"
    source_event_time_policy: SourceEventTimePolicy
    verified_l2_event_time_count: StrictInt = Field(ge=0, le=5000)
    created_at: AwareDatetime
    read_only: Literal[True] = True
    authority: Literal["NONE"] = "NONE"

    @classmethod
    def from_dataset(cls, dataset, raw, created_at):
        provenance = describe_provenance(dataset)
        return cls(
            dataset_id=dataset.dataset_id,
            dataset_schema_version=dataset.contract_version,
            canonical_body_sha256=hashlib.sha256(raw).hexdigest(),
            dataset_fingerprint=provenance.dataset_fingerprint,
            source_fingerprint=provenance.source_fingerprint,
            observations_fingerprint=provenance.observations_fingerprint,
            gaps_fingerprint=provenance.gaps_fingerprint,
            market=dataset.market,
            source=dataset.source,
            observation_count=provenance.observation_count,
            gap_count=provenance.gap_count,
            coverage_start=dataset.coverage_start,
            coverage_end=dataset.coverage_end,
            coverage_status=dataset.coverage_status,
            source_event_time_policy=provenance.source_event_time_policy,
            verified_l2_event_time_count=provenance.verified_l2_event_time_count,
            created_at=created_at.astimezone(timezone.utc),
        )


def manifest_bytes(manifest: HistoricalDatasetIntegrityManifest) -> bytes:
    return json.dumps(manifest.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def validate_manifest(raw: bytes) -> HistoricalDatasetIntegrityManifest:
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ImportValidationError("manifest byte limit exceeded")
    payload = decode_payload(raw)
    version = payload.get("contract_version")
    if isinstance(version, str) and version != MANIFEST_VERSION:
        raise UnsupportedManifestVersion("unsupported historical manifest version")
    try:
        manifest = HistoricalDatasetIntegrityManifest.model_validate(payload)
        if manifest_bytes(manifest) != raw:
            raise ImportValidationError("manifest is not canonical")
    except (ValueError, OverflowError):
        raise ImportValidationError("invalid historical manifest") from None
    return manifest


class HistoricalDatasetIntegrity(Evidence):
    status: Literal["LEGACY_VALIDATED", "VERIFIED_MANIFEST"]
    manifest_version: Literal["phase193-integrity-v1"] | None
    canonical_body_sha256: Fingerprint


class HistoricalVaultProvenance(HistoricalDatasetProvenance):
    """Catalog diagnostic only. The Phase 16 replay receipt keeps its own model."""

    integrity: HistoricalDatasetIntegrity

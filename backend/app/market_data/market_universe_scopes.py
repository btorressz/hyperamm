"""Read-only Phase 20 discovery evidence and continuation tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field, TypeAdapter, field_validator

from app.market_data.live_models import Evidence
from app.market_data.market_risk_metadata import ObservedMarginPolicy, TokenIndex
from app.market_data.market_universe_contracts import (
    MAX_CATALOG_RECORDS, FailureCode, InstrumentType, MarketUniverseMetadata, Network, UtcDatetime, _strict_bool,
)
from app.simulation.models import stable_fingerprint

SCOPED_SCHEMA_VERSION = "phase2001-v1"
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100
MAX_CURSOR_LENGTH = 512
MAX_INVENTORY_NAMESPACES = 8192
MAX_SCOPED_GENERATIONS = 16
MAX_SCOPED_RECORDS = 3 * MAX_CATALOG_RECORDS

GenerationId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Fingerprint = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
DexName = Annotated[str, Field(pattern=r"^(?:[A-Za-z0-9][A-Za-z0-9._-]{0,31})?$")]
InstrumentName = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
NamespaceScope = Literal["NAMESPACE_INVENTORY", "NAMESPACE_METADATA"]
Scope = NamespaceScope | Literal["RETAINED_MARKETS"]
ScopedStatus = Literal["AVAILABLE", "PARTIAL", "UNAVAILABLE", "RESTART_REQUIRED"]
ScopedFailure = FailureCode | Literal[
    "BUSY", "INVALID_CURSOR", "GENERATION_EXPIRED", "NAMESPACE_UNAVAILABLE", "MARKET_NOT_FOUND",
]
TradingState = Literal["UNKNOWN", "DELISTED", "HALTED", "PAUSED"]
MetadataChange = Literal[
    "NEWLY_LISTED", "DELISTED", "ASSET_INDEX_CHANGED", "PRECISION_CHANGED", "COLLATERAL_CHANGED",
    "MARGIN_CHANGED", "HALTED", "PAUSED", "TRADING_STATE_CHANGED",
]
ResearchPayoff = Literal["LINEAR_HYPOTHETICAL", "UNSUPPORTED"]
SearchText = Annotated[
    str, Field(max_length=128, pattern=r"^[A-Za-z0-9:._ \-]*$"), AfterValidator(lambda text: text.strip().casefold()),
]
CanonicalIdentity = Annotated[str, Field(max_length=128, pattern=(
    r"^HYPERLIQUID:(MAINNET|TESTNET):(CORE_PERP::|HIP3_PERP:[A-Za-z0-9][A-Za-z0-9._-]{0,31}:)"
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
))]


class ScopedEvidence(Evidence):
    model_config = ConfigDict(strict=True, validate_default=True)


class DiscoveryGeneration(ScopedEvidence):
    schema_version: Literal["phase2001-v1"] = SCOPED_SCHEMA_VERSION
    generation_id: GenerationId
    inventory_generation_id: GenerationId | None
    inventory_fingerprint: Fingerprint | None
    inventory_observed_at: UtcDatetime | None
    source_fingerprint: Fingerprint | None
    network: Network
    scope: Scope
    dex: DexName | None
    created_at: UtcDatetime
    expires_at: UtcDatetime
    observed_at: UtcDatetime | None
    lifecycle: Literal["ACTIVE", "INCOMPLETE"]
    inventory_complete: bool
    namespace_metadata_complete: bool | None
    records_complete: bool


class NamespaceInventoryRecord(ScopedEvidence):
    dex: DexName
    instrument_type: InstrumentType
    provider_index: int = Field(ge=0, lt=MAX_INVENTORY_NAMESPACES)
    status: Literal["AWAITING_QUALIFICATION", "CONFLICT"]


class InventoryIssues(ScopedEvidence):
    malformed: int = Field(default=0, ge=0, le=MAX_INVENTORY_NAMESPACES)
    duplicate: int = Field(default=0, ge=0, le=MAX_INVENTORY_NAMESPACES)


class ScopedFinancialMetadata(ScopedEvidence):
    """Normalized meta fields. A collateral index cannot resolve a spot token by itself."""

    collateral_token_index: TokenIndex | None
    collateral_status: Literal["UNRESOLVED", "UNAVAILABLE", "UNSUPPORTED"]
    margin: ObservedMarginPolicy
    margin_status: Literal["SOURCE_OBSERVED", "UNAVAILABLE", "UNSUPPORTED"]


class ScopedMarketRecord(ScopedEvidence):
    metadata: MarketUniverseMetadata
    metadata_fingerprint: Fingerprint
    financial: ScopedFinancialMetadata
    trading_state: TradingState
    changes: tuple[MetadataChange, ...] = ()
    research_payoff: ResearchPayoff = "LINEAR_HYPOTHETICAL"


class MarketPageQuery(Evidence):
    search: SearchText = ""
    exact_identity: CanonicalIdentity | None = None
    instrument_type: InstrumentType | None = None
    listing: Literal["LISTED", "DELISTED"] | None = None
    metadata_status: Literal["CURRENT", "UNAVAILABLE"] | None = None
    trading_state: TradingState | Literal["RESTRICTED"] | None = None
    research_payoff: ResearchPayoff | None = None
    lifecycle: MetadataChange | Literal["CHANGED"] | None = None
    sort: Literal["CANONICAL", "ASSET_INDEX", "SIZE_DECIMALS"] = "CANONICAL"
    direction: Literal["ASC", "DESC"] = "ASC"
    coverage: Literal["NAMESPACE", "RETAINED"] = "NAMESPACE"

    def fingerprint(self) -> str | None:
        active = self.model_dump(include=set(MarketPageQuery.model_fields), exclude_defaults=True)
        return stable_fingerprint(active) if active else None

    def matches(self, record: ScopedMarketRecord) -> bool:
        metadata = record.metadata
        identity = metadata.identity
        return (
            (not self.search or self.search in identity.instrument_name.casefold()
             or self.search in (metadata.source_coin or "").casefold())
            and (self.exact_identity is None or self.exact_identity == identity.stable_key)
            and (self.instrument_type is None or self.instrument_type == identity.instrument_type)
            and (self.listing is None or metadata.listed is (self.listing == "LISTED"))
            and (self.metadata_status is None or (metadata.metadata_status == "EXCHANGE_VERIFIED")
                 == (self.metadata_status == "CURRENT"))
            and (self.trading_state is None or self.trading_state == record.trading_state
                 or (self.trading_state == "RESTRICTED" and record.trading_state in {"HALTED", "PAUSED"}))
            and (self.research_payoff is None or self.research_payoff == record.research_payoff)
            and (self.lifecycle is None or self.lifecycle in record.changes
                 or (self.lifecycle == "CHANGED" and bool(record.changes)))
        )

    def select(self, canonical: tuple[ScopedMarketRecord, ...]) -> tuple[ScopedMarketRecord, ...]:
        matches = tuple(record for record in canonical if self.matches(record))
        if self.sort == "CANONICAL":
            return matches if self.direction == "ASC" else matches[::-1]
        field = "universe_index" if self.sort == "ASSET_INDEX" else "sz_decimals"

        def key(record):
            value = getattr(record.metadata, field)
            return (value is None, (value or 0) * (-1 if self.direction == "DESC" else 1),
                    record.metadata.identity.stable_key)

        return tuple(sorted(matches, key=key))


class ScopedResponse(ScopedEvidence):
    schema_version: Literal["phase2001-v1"] = SCOPED_SCHEMA_VERSION
    network: Network
    generation: DiscoveryGeneration | None = None
    status: ScopedStatus
    error: ScopedFailure | None = None
    read_only: Literal[True] = True
    authority: Literal["NONE"] = "NONE"
    paper_research_eligible: Literal[False] = False
    execution_eligible: Literal[False] = False

    _validate_flags = field_validator(
        "read_only", "paper_research_eligible", "execution_eligible", mode="before"
    )(_strict_bool)


class ScopedPage(ScopedResponse):
    next_cursor: str | None = Field(default=None, max_length=MAX_CURSOR_LENGTH)
    total_count: int | None = Field(default=None, ge=0)
    qualified_count: int = Field(default=0, ge=0)
    retained_count: int | None = Field(default=None, ge=0)
    match_count: int | None = Field(default=None, ge=0)
    page_complete: bool = False


class NamespaceInventoryPage(ScopedPage):
    records: tuple[NamespaceInventoryRecord, ...] = Field(default=(), max_length=MAX_PAGE_SIZE)
    inventory_issues: InventoryIssues = Field(default_factory=InventoryIssues)


class ScopedMarketPage(ScopedPage):
    records: tuple[ScopedMarketRecord, ...] = Field(default=(), max_length=MAX_PAGE_SIZE)
    searched_scopes: tuple[DiscoveryGeneration, ...] = Field(default=(), max_length=MAX_SCOPED_GENERATIONS)


class ScopedMarketLookup(ScopedResponse):
    record: ScopedMarketRecord | None = None


class Cursor(ScopedEvidence):
    version: Literal[1] = 1
    network: Network
    scope: NamespaceScope
    dex: DexName | None
    generation: GenerationId
    inventory: GenerationId | None
    order: Literal["CANONICAL_ASC"] = "CANONICAL_ASC"
    page_size: int = Field(ge=1, le=MAX_PAGE_SIZE)
    offset: int = Field(gt=0, lt=MAX_INVENTORY_NAMESPACES)


class QueryCursor(Cursor):
    version: Literal[2] = 2
    scope: Scope
    offset: int = Field(gt=0, lt=MAX_SCOPED_RECORDS)
    query: Fingerprint


CursorToken = Cursor | QueryCursor
_cursor_adapter = TypeAdapter(Annotated[CursorToken, Field(discriminator="version")])


def encode_cursor(value: CursorToken, secret: bytes) -> str:
    body = value.model_dump_json().encode()
    signed = body + hmac.digest(secret, body, hashlib.sha256)
    return base64.urlsafe_b64encode(signed).rstrip(b"=").decode("ascii")


def decode_cursor(value: str, secret: bytes) -> CursorToken | None:
    if len(value) > MAX_CURSOR_LENGTH or re.fullmatch(r"[A-Za-z0-9_-]+", value) is None:
        return None
    try:
        signed = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        # Reject alternative encodings of the same final character.
        if base64.urlsafe_b64encode(signed).rstrip(b"=").decode("ascii") != value:
            return None
        body, tag = signed[:-32], signed[-32:]
        if not hmac.compare_digest(hmac.digest(secret, body, hashlib.sha256), tag):
            return None
        return _cursor_adapter.validate_json(body)
    except ValueError:
        return None

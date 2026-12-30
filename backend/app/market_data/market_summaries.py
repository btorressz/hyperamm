"""On-demand, read-only snapshots of official perpetual asset contexts."""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
from collections import OrderedDict, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field, StrictBool, field_validator, model_validator

from app.accounting.config import bounded_exact_decimal
from app.risk.market_risk_engine import RISK_CONTEXT
from app.simulation.models import stable_fingerprint
from app.simulation.generalized_market_profiles import PaperProposal

from .live_models import Evidence
from .market_capabilities import (
    CAPABILITY_VERSION, CapabilityObservation, FieldQuality, MarketCapability, evaluate_market_capability,
)
from .market_universe_scopes import DexName, GenerationId, InstrumentName
from .market_universe_contracts import MarketInstrumentIdentity, Network, UtcDatetime, _utc
from .market_universe_discovery import (
    RATE_LIMIT_BACKOFF, DiscoveryFailure, FailureCode, OfficialMetadataClient,
    _failure_code, _scope_metadata, normalize_metadata,
)
from .models import utcnow
from .provider_budget import ProviderWaiters
from .public_perp_financials import (
    HYPERLIQUID_INTERVAL_SECONDS, collateral_matches, context_binding, context_row_error,
    has_quote_unit_claim, hourly_funding_rate, public_decimal, public_price, TopOfBookObservation, normalize_top_of_book,
)

MAX_SELECTION = 13  # Explorer page + previously selected Details card.
MAX_ACTIVE = 3
CACHE_CAPACITY = 24
# metaAndAssetCtxs has weight 20. Budget at most 480 weight per minute.
MAX_REQUESTS_PER_MINUTE = 24
REQUEST_SECONDS = 6
CACHE_SECONDS = 15
MIN_REFRESH_SECONDS = 5
MAX_AGE = timedelta(seconds=30)
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Status = Literal["CURRENT", "STALE", "UNAVAILABLE", "UNSUPPORTED", "ERROR"]
SummaryFailure = FailureCode | Literal["CAPACITY", "CATALOG_CHANGED", "METADATA_CHANGED", "QUOTE_UNIT_MISMATCH"]


class MarketSummaryRequest(Evidence):
    network: Network
    catalog_fingerprint: Fingerprint
    market_keys: tuple[Annotated[str, Field(min_length=1, max_length=150)], ...] = Field(
        min_length=1, max_length=MAX_SELECTION,
    )
    refresh: StrictBool = False

    @field_validator("market_keys")
    @classmethod
    def unique_keys(cls, keys):
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate market key")
        return keys


class MarketSummary(Evidence):
    identity: MarketInstrumentIdentity
    universe_index: int
    metadata_fingerprint: Fingerprint
    status: Status
    error: SummaryFailure | None = None
    mark_price: str | None = None
    oracle_price: str | None = None
    previous_day_price: str | None = None
    funding_rate: str | None = None
    funding_interval_seconds: Literal[3600] = HYPERLIQUID_INTERVAL_SECONDS
    day_notional_volume: str | None = None
    open_interest_base: str | None = None
    mark_change_vs_previous_day_percent: str | None = None
    price_unit: Literal["PROVIDER_QUOTE_PER_BASE"] = "PROVIDER_QUOTE_PER_BASE"
    notional_unit: Literal["PROVIDER_NOTIONAL_QUOTE"] = "PROVIDER_NOTIONAL_QUOTE"
    open_interest_unit: Literal["BASE"] = "BASE"
    funding_unit: Literal["RATE_PER_INTERVAL"] = "RATE_PER_INTERVAL"
    source: Literal["HYPERLIQUID_INFO_META_AND_ASSET_CTXS"] = "HYPERLIQUID_INFO_META_AND_ASSET_CTXS"
    observed_at: UtcDatetime | None = None
    provider_event_at: None = None
    observation_clock: Literal["LOCAL_RECEIPT"] = "LOCAL_RECEIPT"
    valid_until: UtcDatetime | None = None
    observation_fingerprint: Fingerprint | None = None
    limitations: tuple[str, ...] = Field(default=(), max_length=8)
    read_only: Literal[True] = True
    execution_eligible: Literal[False] = False
    authority: Literal["NONE"] = "NONE"


class MarketSummaryResponse(Evidence):
    schema_version: Literal["phase186h-v1"] = "phase186h-v1"
    network: Network
    catalog_fingerprint: Fingerprint
    evaluated_at: UtcDatetime
    valid_until: UtcDatetime
    results: tuple[MarketSummary, ...] = Field(max_length=MAX_SELECTION)
    read_only: Literal[True] = True
    execution_eligible: Literal[False] = False
    authority: Literal["NONE"] = "NONE"


class ScopedObservationSelection(Evidence):
    dex: DexName = ""
    instrument_name: InstrumentName
    generation_id: GenerationId
    metadata_fingerprint: Fingerprint


class ScopedObservationRequest(Evidence):
    network: Network
    selections: tuple[ScopedObservationSelection, ...] = Field(min_length=1, max_length=MAX_SELECTION)
    refresh: StrictBool = False
    observe: StrictBool = True
    include_book: StrictBool = False
    scenario: PaperProposal | None = None

    @model_validator(mode="after")
    def validate_selection(self):
        if len({(item.dex, item.instrument_name) for item in self.selections}) != len(self.selections):
            raise ValueError("duplicate market selection")
        if (self.include_book or self.scenario is not None) and len(self.selections) != 1:
            raise ValueError("book or scenario requires exactly one selected market")
        if self.include_book and not self.observe:
            raise ValueError("book requires observation")
        if self.scenario is not None:
            selected = self.selections[0]
            identity = self.scenario.identity
            if (identity.network, identity.dex, identity.instrument_name) != (
                self.network, selected.dex, selected.instrument_name
            ):
                raise ValueError("scenario identity must match selected market")
            scoped = self.scenario.scoped_selection
            if scoped is not None and (scoped.generation_id, scoped.metadata_fingerprint) != (
                selected.generation_id, selected.metadata_fingerprint
            ):
                raise ValueError("scenario evidence must match selected scope")
        return self


class ScopedMarketContext(MarketSummary):
    field_quality: dict[str, FieldQuality]


class ScopedObservationResult(Evidence):
    capability: MarketCapability
    context: ScopedMarketContext | None
    book: TopOfBookObservation | None


class ScopedObservationResponse(Evidence):
    schema_version: Literal["phase2023-v1"] = CAPABILITY_VERSION
    network: Network
    evaluated_at: UtcDatetime
    results: tuple[ScopedObservationResult, ...] = Field(max_length=MAX_SELECTION)
    read_only: Literal[True] = True
    execution_eligible: Literal[False] = False
    authority: Literal["NONE"] = "NONE"


# Relative move compares two prices from the same context. The provider
# does not document a common quote denomination across all namespaces.
FIELDS = (
    ("mark_price", "markPx", "positive"),
    ("oracle_price", "oraclePx", "positive"),
    ("previous_day_price", "prevDayPx", "positive"),
    ("funding_rate", "funding", "funding"),
    ("day_notional_volume", "dayNtlVlm", "nonnegative"),
    ("open_interest_base", "openInterest", "nonnegative"),
)


def _values(row):
    values, issues = {}, []
    for name, field, rule in FIELDS:
        if row.get(field) is None:
            issues.append(f"{field}:MISSING")
            continue
        try:
            if rule == "funding":
                value = hourly_funding_rate(row[field])
            elif rule == "positive":
                value = public_price(row[field])
            else:
                value = public_decimal(row[field])
                if value < 0:
                    raise ValueError("invalid context value")
        except ValueError:
            issues.append(f"{field}:INVALID")
        else:
            values[name] = value
    if "mark_price" in values and "previous_day_price" in values:
        previous = values["previous_day_price"]
        with localcontext(RISK_CONTEXT):
            try:
                values["mark_change_vs_previous_day_percent"] = bounded_exact_decimal(
                    ((values["mark_price"] - previous) / previous * 100).quantize(Decimal("0.00000001"))
                )
            except (ArithmeticError, ValueError):
                issues.append("mark_vs_prevDayPx:OUT_OF_RANGE")
    return {k: format(v, "f") for k, v in values.items()}, tuple(issues)


@dataclass(frozen=True)
class ContextRow:
    values: dict[str, str]
    limitations: tuple[str, ...]
    error: SummaryFailure | None = None


@dataclass(frozen=True)
class Capture:
    observed_at: datetime | None = None
    rows: tuple[ContextRow, ...] = ()
    error: SummaryFailure | None = None
    book: TopOfBookObservation | None = None


def _normalize(raw, *, records, collateral_index, observed_at, scoped_fingerprint=None):
    identity = records[0].identity
    if not isinstance(raw, list) or len(raw) != 2 or not isinstance(raw[1], list):
        raise DiscoveryFailure("INVALID_DATA")
    if scoped_fingerprint is not None:
        try:
            entries, fingerprint = _scope_metadata(raw[0], network=identity.network, dex=identity.dex,
                                                   observed_at=observed_at)
        except DiscoveryFailure as exc:
            if exc.code in {"MISSING_METADATA", "NETWORK_MISMATCH", "NAMESPACE_CONFLICT", "UNSUPPORTED_METADATA"}:
                return Capture(observed_at, error="METADATA_CHANGED")
            raise
        if fingerprint != scoped_fingerprint:
            return Capture(observed_at, error="METADATA_CHANGED")
        # The discovery validator preserves all original positions or fails the
        # namespace. Never zip against page order or a filtered listed subset.
        actual = tuple(item.metadata for item in entries.values())
    else:
        try:
            actual = normalize_metadata(raw[0], network=identity.network, dex=identity.dex, observed_at=observed_at)
        except DiscoveryFailure as exc:
            if exc.code == "MISSING_METADATA":
                return Capture(error="CATALOG_CHANGED")
            raise
    if tuple(map(context_binding, actual)) != tuple(map(context_binding, records)):
        return Capture(error="CATALOG_CHANGED")
    if len(actual) != len(raw[1]):
        # A shortened positional array cannot prove which context is missing.
        raise DiscoveryFailure("INVALID_DATA")
    if not collateral_matches(raw[0], collateral_index) or has_quote_unit_claim(raw[0]):
        return Capture(error="QUOTE_UNIT_MISMATCH")
    rows = []
    for record, row in zip(actual, raw[1], strict=True):
        if row is None:
            rows.append(ContextRow({}, ("CONTEXT_MISSING",)))
        elif error := context_row_error(row, record):
            if scoped_fingerprint is not None and error in {"NETWORK_MISMATCH", "NAMESPACE_CONFLICT"}:
                return Capture(observed_at, error="METADATA_CHANGED")
            rows.append(ContextRow({}, (), error))
        elif has_quote_unit_claim(row) or (
            scoped_fingerprint is not None and has_quote_unit_claim(raw[0]["universe"][record.universe_index])
        ):
            # Unsupported denomination claims cannot establish comparable prices.
            rows.append(ContextRow({}, (), "QUOTE_UNIT_MISMATCH"))
        else:
            rows.append(ContextRow(*_values(row)))
    return Capture(observed_at, tuple(rows))


class MarketSummaryObservations:
    """Bounded namespace cache with single-flight acquisitions on the app loop."""

    def __init__(self, network: Network, *, client=None, budget=None, clock=utcnow, timer=monotonic):
        self.network = network
        self._client = client if client is not None or budget is not None else OfficialMetadataClient(network)
        self._budget = budget
        self.clock = clock
        self._timer = timer
        self._cache = OrderedDict()
        self._tasks = {}
        self._waiters = {}
        self._starts = deque()
        self._backoff_until = 0.
        self._closed = False

    async def _acquire(self, key, refresh, fetch, *, publish=None, deadline=None):
        if self._closed:
            return Capture(error="CLOSED")
        now = self._timer()
        cached = self._cache.get(key)
        if cached:
            stored, capture = cached
            ttl = MIN_REFRESH_SECONDS if refresh or capture.error else CACHE_SECONDS
            if now - stored < ttl:
                self._cache.move_to_end(key)
                if self._budget is not None:
                    self._budget.cache_hit("summary")
                return capture
        if deadline is None:
            deadline = monotonic() + REQUEST_SECONDS
        if monotonic() >= deadline:
            return Capture(error="TIMEOUT")
        task = self._tasks.get(key)
        if task is None:
            if now < self._backoff_until:
                return Capture(error="RATE_LIMITED")
            while self._starts and now - self._starts[0] >= 60:
                self._starts.popleft()
            if len(self._starts) >= MAX_REQUESTS_PER_MINUTE:
                return Capture(error="RATE_LIMITED")
            if len(self._tasks) >= MAX_ACTIVE:
                if cached and not capture.error and now - stored < MAX_AGE.total_seconds():
                    return capture
                return Capture(error="CAPACITY")
            self._starts.append(now)
            if self._budget is not None:
                self._waiters[key] = ProviderWaiters(self._budget)
            task = self._tasks[key] = asyncio.create_task(
                self._refresh(key, fetch, deadline, publish), name="market-summary-observation",
            )
        # A disconnected waiter releases its wait. Concurrent readers share the
        # bounded SDK call, whose session closes even if every waiter disconnects.
        try:
            waiters = self._waiters.get(key)
            with waiters.waiting() if waiters else nullcontext():
                return await asyncio.wait_for(asyncio.shield(task), max(0, deadline - monotonic()))
        except TimeoutError:
            return Capture(error="TIMEOUT")

    async def _refresh(self, key, fetch, deadline, publish):
        waiters = self._waiters.get(key)

        def collect():
            client = self._client if self._client is not None else OfficialMetadataClient(
                self.network, budget=self._budget, owner="summary", cancel=waiters.cancelled)
            return fetch(client, deadline)

        try:
            try:
                capture = await asyncio.to_thread(collect)
            except Exception as exc:
                capture = Capture(error="INVALID_DATA" if isinstance(exc, ValueError) else _failure_code(exc))
            if capture.error == "RATE_LIMITED":
                self._backoff_until = self._timer() + RATE_LIMIT_BACKOFF
            if not self._closed and capture.error != "CLOSED" and (publish is None or publish(capture)):
                self._cache[key] = (self._timer(), capture)
                self._cache.move_to_end(key)
                if len(self._cache) > CACHE_CAPACITY:
                    self._cache.popitem(last=False)
            return capture
        finally:
            self._tasks.pop(key, None)
            self._waiters.pop(key, None)

    def _context_fetch(self, dex, records, collateral_index, scoped_fingerprint=None):
        def fetch(client, deadline):
            raw = client("metaAndAssetCtxs", dex, deadline)
            if monotonic() >= deadline:
                raise DiscoveryFailure("TIMEOUT")
            return _normalize(raw, records=records, collateral_index=collateral_index,
                              observed_at=_utc(self.clock()), scoped_fingerprint=scoped_fingerprint)
        return fetch

    async def summarize(self, body, catalog, discovery, generation):
        if body.network != self.network or catalog.network != self.network:
            raise DiscoveryFailure("NETWORK_MISMATCH")
        records = catalog.catalog.records
        by_key = {item.identity.stable_key: item for item in records}
        selected = [by_key[k] for k in body.market_keys]
        decisions = {item.identity.stable_key: item for item in catalog.eligibility}
        wanted = {r.identity.dex for r in selected if decisions[r.identity.stable_key].discovery_eligible}
        namespaces = defaultdict(list)
        for record in records:
            if record.identity.dex in wanted:
                namespaces[record.identity.dex].append(record)

        async def acquire(dex, rows):
            ordered = tuple(sorted(rows, key=lambda r: r.universe_index))
            financial = discovery.financial_observation(body.catalog_fingerprint, ordered[0].identity)
            collateral_index = financial.collateral_token_index if financial else None
            return dex, await self._acquire((body.catalog_fingerprint, dex), body.refresh,
                                            self._context_fetch(dex, ordered, collateral_index))

        # Prefer namespaces with no capture or the oldest cache entry so mixed
        # pages can make progress on the next refresh after a partial response.
        ordered_namespaces = sorted(namespaces, key=lambda dex: self._cache.get(
            (body.catalog_fingerprint, dex), (-1., None),
        )[0])
        captures = dict(await asyncio.gather(*(acquire(dex, namespaces[dex]) for dex in ordered_namespaces)))
        now = _utc(self.clock())
        deadline, current = generation
        if not current() or now >= deadline:
            raise DiscoveryFailure("MISSING_METADATA")

        results = []
        for record in selected:
            identity = record.identity
            decision = decisions[identity.stable_key]
            fields = dict(identity=identity, metadata_fingerprint=decision.metadata_fingerprint,
                          universe_index=record.universe_index)
            if not decision.discovery_eligible:
                status = "UNSUPPORTED" if decision.reason == "NOT_LISTED" else "STALE"
                results.append(MarketSummary(**fields, status=status, limitations=(decision.reason,)))
                continue
            capture = captures[identity.dex]
            error = "CLOSED" if self._closed else capture.error
            if error:
                status = "UNAVAILABLE" if error in {"CAPACITY", "CATALOG_CHANGED"} else "ERROR"
                results.append(MarketSummary(**fields, status=status, error=error))
                continue
            observed = capture.observed_at
            valid_until = min(observed + MAX_AGE, deadline)
            row = capture.rows[record.universe_index]
            if observed > now or now >= valid_until:
                results.append(MarketSummary(**fields, status="STALE", observed_at=observed,
                                             valid_until=valid_until))
                continue
            if row.error:
                results.append(MarketSummary(**fields, status="ERROR", error=row.error))
                continue
            summary = MarketSummary(**fields, **row.values, status="CURRENT" if row.values else "UNAVAILABLE",
                                    observed_at=observed, valid_until=valid_until, limitations=row.limitations)
            fingerprint = stable_fingerprint({
                "catalog_fingerprint": body.catalog_fingerprint,
                **summary.model_dump(mode="json", exclude={"observation_fingerprint"}),
            })
            results.append(summary.model_copy(update={"observation_fingerprint": fingerprint}))

        return MarketSummaryResponse(network=self.network, catalog_fingerprint=body.catalog_fingerprint,
                                     evaluated_at=now, valid_until=deadline, results=tuple(results))

    async def summarize_scoped(self, body, discovery, *, operating_mode, native_market, assess=None):
        if body.network != self.network:
            raise DiscoveryFailure("NETWORK_MISMATCH")
        if self._closed:
            raise DiscoveryFailure("CLOSED")
        deadline = monotonic() + REQUEST_SECONDS
        locations = {}
        selected = []
        for item in body.selections:
            key = (item.generation_id, item.dex)
            scope = discovery.scoped_namespace_evidence(body.network, item.dex, item.generation_id)
            record = scope.entries.get(item.instrument_name)
            if record is None:
                raise DiscoveryFailure("MARKET_NOT_FOUND")
            if record.metadata_fingerprint != item.metadata_fingerprint:
                raise DiscoveryFailure("METADATA_CHANGED")
            discovery.scoped_namespace_evidence(body.network, item.dex, item.generation_id, record)
            selected.append((key, record))
            if record.metadata.listed:
                locations[key] = scope

        def publish(scope, capture):
            generation = scope.generation
            try:
                discovery.scoped_namespace_evidence(body.network, generation.dex, generation.generation_id)
            except DiscoveryFailure:
                return False
            if capture.error == "METADATA_CHANGED":
                discovery.retire_scoped_namespace(scope, capture.observed_at)
                return False
            return True

        async def context(key, scope):
            records = tuple(row.metadata for row in scope.entries.values())
            collateral = next(iter(scope.entries.values())).financial.collateral_token_index
            fetch = self._context_fetch(key[1], records, collateral, scope.generation.source_fingerprint)
            return await self._acquire(
                key, body.refresh, fetch, deadline=deadline, publish=lambda capture: publish(scope, capture),
            )

        captures = {}
        book_capture = None
        if body.observe:
            ordered = sorted(locations, key=lambda key: self._cache.get(key, (-1., None))[0])
            captures = dict(zip(ordered, await asyncio.gather(*(context(k, locations[k]) for k in ordered))))
            if any(value.error == "METADATA_CHANGED" for value in captures.values()):
                raise DiscoveryFailure("METADATA_CHANGED")

        def resolve(key, record):
            return discovery.scoped_namespace_evidence(body.network, key[1], key[0], record).generation

        if body.include_book:
            key, record = selected[0]
            generation = resolve(key, record)
            if record.metadata.listed and record.trading_state not in {"HALTED", "PAUSED"}:
                identity = record.metadata.identity
                scope = locations[key]

                def fetch(client, deadline):
                    raw = client("l2Book", identity.exchange_coin, deadline)
                    if monotonic() >= deadline:
                        raise DiscoveryFailure("TIMEOUT")
                    return Capture(book=normalize_top_of_book(raw, identity, _utc(self.clock()), generation.expires_at))

                book_capture = await self._acquire(
                    (*key, identity.stable_key, record.metadata_fingerprint), body.refresh, fetch,
                    deadline=deadline, publish=lambda capture: publish(scope, capture),
                )

        admission, curve, legacy_catalog_required = None, None, False
        if body.scenario is not None and assess is not None:
            key, record = selected[0]
            resolve(key, record)
            legacy_catalog_required = (body.scenario.scoped_selection is None
                                       and discovery.scoped_catalog_evidence(record) is None)
            if not legacy_catalog_required:
                admission, curve = await assess(body.scenario)

        if self._closed:
            raise DiscoveryFailure("CLOSED")
        now = _utc(self.clock())
        results = []
        for key, record in selected:
            generation = resolve(key, record)
            if now >= generation.expires_at:
                raise DiscoveryFailure("GENERATION_EXPIRED")
            summary = _scoped_context(record, generation, captures.get(key), now) if body.observe else None
            identity = record.metadata.identity
            book = None
            if body.include_book:
                if book_capture is None:
                    book = TopOfBookObservation(status="UNSUPPORTED", reason="NOT_LISTED" if not record.metadata.listed
                                               else "MARKET_RESTRICTED")
                elif book_capture.book is not None:
                    book = book_capture.book.at(now)
                else:
                    book = TopOfBookObservation(status="UNAVAILABLE" if book_capture.error == "CAPACITY" else "ERROR",
                                               reason=book_capture.error)
            if book is not None and book.observation_fingerprint:
                book = book.model_copy(update={"observation_fingerprint": stable_fingerprint({
                    "version": CAPABILITY_VERSION, "generation_id": generation.generation_id,
                    "source_fingerprint": generation.source_fingerprint,
                    "metadata_fingerprint": record.metadata_fingerprint, "book": book.observation_fingerprint,
                })})
            observation = CapabilityObservation(
                identity=identity, generation_id=generation.generation_id, metadata_fingerprint=record.metadata_fingerprint,
                fingerprint=summary.observation_fingerprint if summary else None,
                valid_until=summary.valid_until if summary else None,
                quality=("INVALID" if summary and summary.error == "INVALID_DATA" else summary.status
                         if summary else "UNAVAILABLE"),
                price=summary.field_quality["mark_price"] if summary else "UNAVAILABLE",
                funding=summary.field_quality["funding_rate"] if summary else "UNAVAILABLE",
                book_quality=book.status if book else "UNAVAILABLE",
                book_fingerprint=book.observation_fingerprint if book else None,
                book_valid_until=book.valid_until if book else None,
            )
            catalog, financial = discovery.scoped_catalog_evidence(record) or (None, None)
            scoped_evidence = admission.scoped_evidence if admission is not None else None
            capability = evaluate_market_capability(
                record, generation, evaluated_at=now, max_age_seconds=discovery.metadata_max_age_seconds,
                observation=observation, financial=scoped_evidence.financial if scoped_evidence else financial,
                admission=admission, admission_catalog=catalog, scoped_evidence=scoped_evidence,
                legacy_catalog_required=legacy_catalog_required,
                admitted_curve=curve, operating_mode=operating_mode,
                native_configuration=not identity.dex and identity.network == "MAINNET"
                and identity.instrument_name == native_market,
            )
            results.append(ScopedObservationResult(capability=capability, context=summary, book=book))
        return ScopedObservationResponse(network=self.network, evaluated_at=now, results=tuple(results))

    async def close(self):
        self._closed = True
        for waiters in self._waiters.values():
            waiters.retire()
        self._cache.clear()
        if self._tasks:
            await asyncio.gather(*(asyncio.shield(task) for task in tuple(self._tasks.values())))


def _scoped_context(record, generation, capture, now):
    metadata = record.metadata
    identity_fields = dict(identity=metadata.identity, metadata_fingerprint=record.metadata_fingerprint,
                           universe_index=metadata.universe_index)
    field_names = tuple(name for name, _, _ in FIELDS) + (
        "mark_change_vs_previous_day_percent", "funding_interval_seconds",
    )

    def unavailable(status, quality, **fields):
        return ScopedMarketContext(**identity_fields, **fields, status=status,
                                   field_quality=dict.fromkeys(field_names, quality))

    if not metadata.listed:
        return unavailable("UNSUPPORTED", "UNSUPPORTED", limitations=("NOT_LISTED",))
    if capture.error:
        status, quality = {
            "CAPACITY": ("UNAVAILABLE", "UNAVAILABLE"),
            "QUOTE_UNIT_MISMATCH": ("UNSUPPORTED", "UNSUPPORTED"),
            "INVALID_DATA": ("ERROR", "INVALID"),
        }.get(capture.error, ("ERROR", "ERROR"))
        return unavailable(status, quality, error=capture.error)

    observed_at = capture.observed_at
    valid_until = min(observed_at + MAX_AGE, generation.expires_at)
    timestamps = dict(observed_at=observed_at, valid_until=valid_until)
    if not observed_at <= now < valid_until:
        return unavailable("STALE", "STALE", **timestamps)
    row = capture.rows[metadata.universe_index]
    if row.error:
        status, quality = ("UNSUPPORTED", "UNSUPPORTED") if row.error == "QUOTE_UNIT_MISMATCH" else ("ERROR", "INVALID")
        return unavailable(status, quality, error=row.error, **timestamps)

    quality = dict.fromkeys(field_names, "UNAVAILABLE")
    quality.update(dict.fromkeys(row.values, "CURRENT"))
    for field_name, wire_name, _ in FIELDS:
        if f"{wire_name}:INVALID" in row.limitations:
            quality[field_name] = "INVALID"
    quality["funding_interval_seconds"] = quality["funding_rate"]
    if ("mark_vs_prevDayPx:OUT_OF_RANGE" in row.limitations
            or "INVALID" in (quality["mark_price"], quality["previous_day_price"])):
        quality["mark_change_vs_previous_day_percent"] = "INVALID"
    summary = ScopedMarketContext(
        **identity_fields, **row.values, **timestamps, status="CURRENT" if row.values else "UNAVAILABLE",
        field_quality=quality, limitations=row.limitations,
    )
    return summary.model_copy(update={"observation_fingerprint": stable_fingerprint({
        "version": CAPABILITY_VERSION, "generation_id": generation.generation_id,
        "source_fingerprint": generation.source_fingerprint,
        **summary.model_dump(mode="json", exclude={"observation_fingerprint"}),
    })})

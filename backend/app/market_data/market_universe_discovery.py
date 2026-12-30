"""Lifespan-owned discovery of public Hyperliquid perpetual metadata."""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import nullcontext
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import cached_property
from secrets import token_bytes
from threading import Event
from time import monotonic
from types import MappingProxyType
from typing import Callable, Literal
from uuid import uuid4

from pydantic import Field, field_validator, model_validator
from requests import Request
from urllib3.exceptions import HTTPError, TimeoutError as HTTPTimeout

from app.market_data.live_observations import classify
from .provider_budget import ProviderWaiters
from .public_perp_financials import context_binding
from app.market_data.market_risk_metadata import (
    MarketFinancialObservation, SpotCollateral, documented_core_units, normalize_financial_metadata, normalize_spot_tokens,
)
from app.market_data.market_universe_contracts import (
    MAX_CATALOG_RECORDS,
    DiscoveryEligibility,
    FailureCode,
    MarketInstrumentIdentity,
    MarketUniverseCatalog,
    MarketUniverseEvidence,
    MarketUniverseMetadata,
    Network,
    UtcDatetime,
    _strict_bool,
    evaluate_discovery,
)
from app.market_data.market_universe_scopes import (
    DEFAULT_PAGE_SIZE, MAX_INVENTORY_NAMESPACES, MAX_PAGE_SIZE, MAX_SCOPED_GENERATIONS, MAX_SCOPED_RECORDS,
    SCOPED_SCHEMA_VERSION, Cursor, DiscoveryGeneration, InventoryIssues, MarketPageQuery,
    NamespaceInventoryPage, NamespaceInventoryRecord, QueryCursor,
    ScopedFailure,
    ScopedFinancialMetadata, ScopedMarketLookup, ScopedMarketPage, ScopedMarketRecord,
    decode_cursor, encode_cursor,
)
from app.market_data.scoped_paper_evidence import ScopedPaperEvidence, ScopedPaperFailure, ScopedPaperSelection
from app.simulation.models import stable_fingerprint

log = logging.getLogger(__name__)
MAX_NAMESPACES = 64  # Includes Core.
MAX_PROVIDER_BYTES = 1_048_576
MAX_JSON_DEPTH = 32
MAX_CONCURRENCY = 3
HTTP_TIMEOUT = 5.0
REFRESH_TIMEOUT = 15.0
CACHE_SECONDS = 60
RATE_LIMIT_BACKOFF = 30
RESPONSE_VERSION = "phase181-v1"
MAX_SCOPED_ACQUISITIONS = 6
MAX_SCOPED_WAITERS = 48
SCOPED_FAILURE_SECONDS = 5
SCOPED_FINANCIAL_SECONDS = 6
SCOPED_FINANCIAL_KEY = ("spotMeta", None)

Availability = Literal["AVAILABLE", "PARTIAL", "STALE", "UNAVAILABLE", "DISABLED"]


class MetadataCheck(MarketUniverseEvidence):
    status: Literal["REFRESHED", "FAILED", "SKIPPED"]
    observed_at: UtcDatetime | None = None
    error: FailureCode | None = None

    @model_validator(mode="after")
    def validate_observation(self):
        if self.status == "REFRESHED":
            if self.observed_at is None or self.error is not None:
                raise ValueError("successful refresh requires an observation without an error")
        elif self.observed_at is not None or self.error is None:
            raise ValueError("unsuccessful refresh requires a bounded reason")
        return self


class NamespaceCheck(MetadataCheck):
    dex: str = Field(max_length=32)


class MarketUniverseResponse(MarketUniverseEvidence):
    schema_version: Literal["phase181-v1"] = RESPONSE_VERSION
    network: Network
    availability: Availability
    catalog: MarketUniverseCatalog | None = None
    catalog_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    eligibility: tuple[DiscoveryEligibility, ...] = Field(default=(), max_length=MAX_CATALOG_RECORDS)
    evaluated_at: UtcDatetime
    max_age_seconds: int = Field(ge=1, le=86400)
    inventory: MetadataCheck | None = None
    namespaces: tuple[NamespaceCheck, ...] = Field(default=(), max_length=MAX_NAMESPACES)
    error: FailureCode | None = None
    limitations: tuple[Literal["METADATA_ONLY"], Literal["NO_PAPER_RESEARCH"], Literal["NO_EXECUTION"]] = (
        "METADATA_ONLY", "NO_PAPER_RESEARCH", "NO_EXECUTION",
    )
    read_only: Literal[True] = True
    authority: Literal["NONE"] = "NONE"
    paper_research_eligible: Literal[False] = False
    execution_eligible: Literal[False] = False

    _validate_flags = field_validator(
        "read_only", "paper_research_eligible", "execution_eligible", mode="before"
    )(_strict_bool)


class DiscoveryFailure(Exception):
    def __init__(self, code: ScopedFailure | ScopedPaperFailure | Literal["METADATA_CHANGED"]):
        super().__init__(code)
        self.code = code


def _failure_code(exc: Exception) -> FailureCode:
    if isinstance(exc, DiscoveryFailure):
        return exc.code
    if isinstance(exc, (TimeoutError, HTTPTimeout)):
        return "TIMEOUT"
    if isinstance(exc, HTTPError):
        return "NETWORK_ERROR"
    return classify(exc)


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise DiscoveryFailure("INVALID_DATA")
    return obj


def _reject_constant(_value):
    raise DiscoveryFailure("INVALID_DATA")


def _validate_json_depth(value, depth=1):
    if depth > MAX_JSON_DEPTH:
        raise DiscoveryFailure("INVALID_DATA")
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list):
        return
    for child in value:
        _validate_json_depth(child, depth + 1)


class OfficialMetadataClient:
    """Use SDK Info methods with a size-limited, public-only HTTP transport."""

    _operations = frozenset({"perpDexs", "meta", "spotMeta", "metaAndAssetCtxs", "l2Book"})

    def __init__(self, network: Network, *, endpoint: str | None = None, budget=None, owner="discovery", cancel=None):
        from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL

        official = {"MAINNET": MAINNET_API_URL, "TESTNET": TESTNET_API_URL}.get(network)
        if official is None or (endpoint is not None and endpoint != official):
            raise DiscoveryFailure("NETWORK_MISMATCH")
        self.endpoint = official
        self.budget, self.owner, self.cancel = budget, owner, cancel

    def __call__(self, method: Literal["perpDexs", "meta", "spotMeta", "metaAndAssetCtxs", "l2Book"], dex: str, deadline: float):
        return self._public_request(deadline, lambda info: self._metadata(info, method, dex))

    @staticmethod
    def _metadata(info, method, dex):
        if method == "perpDexs":
            return info.perp_dexs()
        if method == "meta":
            return info.meta(dex=dex)
        if method == "metaAndAssetCtxs":
            # SDK 0.24 omits dex on this method. Scope the public payload explicitly.
            return info.post("/info", {"type": method, "dex": dex})
        if method == "l2Book":
            return info.post("/info", {"type": method, "coin": dex})
        if method == "spotMeta" and dex == "":
            return info.spot_meta()
        raise DiscoveryFailure("UNSUPPORTED_METADATA")

    def _public_request(self, deadline, operation):
        from hyperliquid.info import Info

        info = Info.__new__(Info)
        try:
            # Prevent constructor-side requests, asset mappings, or a WebSocket.
            Info.__init__(info, self.endpoint, skip_ws=True, timeout=HTTP_TIMEOUT,
                          meta={"universe": []}, spot_meta={"universe": [], "tokens": []})
            # Keep the SDK's public /info methods and payload definitions.
            info.post = lambda path, payload: self._post(info.session, path, payload, deadline)
            return operation(info)
        finally:
            session = getattr(info, "session", None)
            if session is not None:
                try:
                    session.close()
                except Exception:
                    log.warning("Market-universe SDK session cleanup failed")
                    raise DiscoveryFailure("CLEANUP_ERROR") from None

    def _post(self, session, path, payload, deadline):
        if path != "/info" or payload.get("type") not in self._operations:
            raise DiscoveryFailure("UNSUPPORTED_METADATA")
        if self.budget is not None:
            return self.budget.request(self.owner, payload["type"], deadline,
                                       lambda remaining: self._send(session, path, payload, deadline, remaining),
                                       cancel=self.cancel)
        return self._send(session, path, payload, deadline, deadline - monotonic())

    def _send(self, session, path, payload, deadline, remaining):
        if self.cancel is not None and self.cancel.is_set():
            raise DiscoveryFailure("CLOSED")
        if remaining <= 0:
            raise DiscoveryFailure("TIMEOUT")
        url = self.endpoint + path
        request = Request("POST", url, json=payload, headers={
            "Accept": "application/json", "Accept-Encoding": "identity",
        }).prepare()
        environment = session.merge_environment_settings(url, {}, True, None, None)
        # One direct adapter send avoids netrc and Requests' redirect body buffering.
        with session.get_adapter(url).send(
            request, stream=True, timeout=min(HTTP_TIMEOUT, remaining),
            verify=environment["verify"], proxies=environment["proxies"],
        ) as response:
            status = response.status_code
            if status == 429 and self.budget is not None:
                self.budget.rate_limited(response.headers.get("Retry-After"))
            if status != 200:
                raise DiscoveryFailure({403: "FORBIDDEN", 429: "RATE_LIMITED"}.get(status, "UPSTREAM_ERROR"))
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise DiscoveryFailure("UNSUPPORTED_METADATA")
            length = response.headers.get("Content-Length")
            if length is not None:
                if not length.isascii() or not length.isdecimal():
                    raise DiscoveryFailure("INVALID_DATA")
                if len(length) > 10 or int(length) > MAX_PROVIDER_BYTES:
                    raise DiscoveryFailure("RESPONSE_TOO_LARGE")

            read = getattr(response.raw, "read1", None) or response.raw.read
            body = bytearray()
            while True:
                if self.cancel is not None and self.cancel.is_set():
                    raise DiscoveryFailure("CLOSED")
                if monotonic() >= deadline:
                    raise DiscoveryFailure("TIMEOUT")
                chunk = read(min(65536, MAX_PROVIDER_BYTES + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > MAX_PROVIDER_BYTES:
                    raise DiscoveryFailure("RESPONSE_TOO_LARGE")
            if length is not None and len(body) != int(length):
                raise DiscoveryFailure("INVALID_DATA")
            try:
                payload = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object,
                                     parse_constant=_reject_constant)
            except (ValueError, RecursionError):
                raise DiscoveryFailure("INVALID_DATA") from None
            _validate_json_depth(payload)
            return payload


def normalize_inventory(raw, network: Network) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw or raw[0] is not None:
        raise DiscoveryFailure("INVALID_DATA")
    if len(raw) > MAX_NAMESPACES:
        raise DiscoveryFailure("CATALOG_CAPACITY")
    names = {""}
    for row in raw[1:]:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise DiscoveryFailure("INVALID_DATA")
        dex = row["name"]
        if dex in names:
            raise DiscoveryFailure("NAMESPACE_CONFLICT")
        # Apply the same namespace grammar as the canonical identity contract.
        MarketInstrumentIdentity(network=network, instrument_type="HIP3_PERP", dex=dex, instrument_name="0")
        names.add(dex)
    return tuple(sorted(names))


def normalize_metadata(raw, *, network: Network, dex: str,
                       observed_at: datetime) -> tuple[MarketUniverseMetadata, ...]:
    if not isinstance(raw, dict):
        raise DiscoveryFailure("INVALID_DATA")
    if raw.get("network", network) != network:
        raise DiscoveryFailure("NETWORK_MISMATCH")
    if raw.get("dex", dex) != dex:
        raise DiscoveryFailure("NAMESPACE_CONFLICT")
    instrument_type = "HIP3_PERP" if dex else "CORE_PERP"
    if raw.get("instrumentType", instrument_type) != instrument_type:
        raise DiscoveryFailure("UNSUPPORTED_METADATA")
    universe = raw.get("universe")
    if universe is None or universe == []:
        raise DiscoveryFailure("MISSING_METADATA")
    if not isinstance(universe, list):
        raise DiscoveryFailure("INVALID_DATA")
    if len(universe) > MAX_CATALOG_RECORDS:
        raise DiscoveryFailure("CATALOG_CAPACITY")

    records = []
    names = set()
    for index, entry in enumerate(universe):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise DiscoveryFailure("INVALID_DATA")
        if entry.get("network", network) != network:
            raise DiscoveryFailure("NETWORK_MISMATCH")
        if entry.get("dex", dex) != dex:
            raise DiscoveryFailure("NAMESPACE_CONFLICT")
        if entry.get("instrumentType", instrument_type) != instrument_type:
            raise DiscoveryFailure("UNSUPPORTED_METADATA")
        coin = entry["name"]
        if len(coin) > 97:
            raise DiscoveryFailure("INVALID_DATA")
        namespace, separator, instrument_name = coin.partition(":")
        if (dex and (not separator or namespace != dex)) or (not dex and separator):
            raise DiscoveryFailure("NAMESPACE_CONFLICT")
        if not dex:
            instrument_name = coin
        if instrument_name in names:
            raise DiscoveryFailure("NAMESPACE_CONFLICT")
        names.add(instrument_name)
        reported_index = entry.get("universeIndex", index)
        if type(reported_index) is not int or reported_index != index:
            raise DiscoveryFailure("INVALID_DATA")
        delisted = entry.get("isDelisted", False)
        if type(delisted) is not bool:
            raise DiscoveryFailure("INVALID_DATA")

        records.append(MarketUniverseMetadata(
            identity=MarketInstrumentIdentity(
                network=network, instrument_type=instrument_type, dex=dex, instrument_name=instrument_name,
            ),
            source_coin=coin, universe_index=index, sz_decimals=entry["szDecimals"], listed=not delisted,
            metadata_status="EXCHANGE_VERIFIED",
            metadata_source="OFFICIAL_SDK_HIP3_META" if dex else "OFFICIAL_SDK_CORE_META",
            observed_at=observed_at,
        ))
    return tuple(records)


def _scope_inventory(raw, network):
    if not isinstance(raw, list) or not raw or raw[0] is not None:
        raise DiscoveryFailure("INVALID_DATA")
    if len(raw) > MAX_INVENTORY_NAMESPACES:
        raise DiscoveryFailure("CATALOG_CAPACITY")
    entries = {"": NamespaceInventoryRecord(
        dex="", instrument_type="CORE_PERP", provider_index=0, status="AWAITING_QUALIFICATION",
    )}
    malformed = duplicate = 0
    for index, row in enumerate(raw[1:], 1):
        try:
            dex = row["name"]
            if row.get("network", network) != network:
                raise ValueError("namespace network mismatch")
            identity = MarketInstrumentIdentity(network=network, instrument_type="HIP3_PERP",
                                                dex=dex, instrument_name="0")
        except (KeyError, TypeError, ValueError):
            malformed += 1
            continue
        if dex in entries:
            duplicate += 1
            entries[dex] = entries[dex].model_copy(update={"status": "CONFLICT"})
        else:
            entries[dex] = NamespaceInventoryRecord(dex=identity.dex, instrument_type=identity.instrument_type,
                                                   provider_index=index, status="AWAITING_QUALIFICATION")
    return entries, InventoryIssues(malformed=malformed, duplicate=duplicate)


def _trading_state(row, listed):
    if any(field in row and type(row[field]) is not bool for field in ("isHalted", "isPaused")):
        raise DiscoveryFailure("INVALID_DATA")
    if not listed:
        return "DELISTED"
    halted, paused = row.get("isHalted"), row.get("isPaused")
    if halted is True:
        return "HALTED"
    if paused is True:
        return "PAUSED"
    # An absent field or two false flags cannot establish an active market.
    return "UNKNOWN"


def _research_payoff(row):
    # The Info perpetual model supports linear synthetic exposure. Explicit
    # conflicting payoff or contract-scale evidence cannot be mapped to it.
    if any(key in row and row[key] is not False for key in ("isInverse", "isQuanto", "isNonlinear", "isNonLinear")):
        return "UNSUPPORTED"
    if any(key in row and row[key] not in ("linear", "LINEAR") for key in ("payoffType", "payoffModel")):
        return "UNSUPPORTED"
    if "contractType" in row and row["contractType"] not in ("linear", "LINEAR", "perpetual", "PERPETUAL"):
        return "UNSUPPORTED"
    multiplier = row.get("contractMultiplier", 1)
    if type(multiplier) not in (int, str) or multiplier not in (1, "1"):
        return "UNSUPPORTED"
    return "LINEAR_HYPOTHETICAL"


def _scope_metadata(raw, *, network, dex, observed_at):
    records = normalize_metadata(raw, network=network, dex=dex, observed_at=observed_at)
    return _describe_scoped_metadata(raw, records)


def _describe_scoped_metadata(raw, records):
    observed = normalize_financial_metadata(raw, records, None)
    entries = {
        item.identity.instrument_name: ScopedMarketRecord(
            metadata=item.metadata, metadata_fingerprint=item.metadata_fingerprint,
            financial=ScopedFinancialMetadata(
                collateral_token_index=item.collateral_token_index,
                collateral_status=("UNRESOLVED" if item.collateral_token_index is not None
                                   else item.collateral_status),
                margin=item.margin, margin_status=item.margin_status,
            ),
            trading_state=_trading_state(raw["universe"][item.metadata.universe_index], item.metadata.listed),
            research_payoff=_research_payoff(raw["universe"][item.metadata.universe_index]),
        )
        for item in observed
    }
    fingerprint = stable_fingerprint({
        "version": SCOPED_SCHEMA_VERSION,
        "records": {
            name: (item.metadata.model_dump(exclude={"observed_at"}), item.financial, item.trading_state)
            + ((item.research_payoff,) if item.research_payoff == "UNSUPPORTED" else ())
            for name, item in entries.items()
        },
    })
    return entries, fingerprint


def _metadata_changes(previous, current):
    if previous is None:
        return ("NEWLY_LISTED",) if current.metadata.listed else ()
    return tuple(code for code, match in (
        ("NEWLY_LISTED", not previous.metadata.listed and current.metadata.listed),
        ("DELISTED", previous.metadata.listed and not current.metadata.listed),
        ("ASSET_INDEX_CHANGED", previous.metadata.universe_index != current.metadata.universe_index),
        ("PRECISION_CHANGED", previous.metadata.sz_decimals != current.metadata.sz_decimals),
        ("COLLATERAL_CHANGED", (previous.financial.collateral_token_index, previous.financial.collateral_status)
         != (current.financial.collateral_token_index, current.financial.collateral_status)),
        ("MARGIN_CHANGED", (previous.financial.margin, previous.financial.margin_status)
         != (current.financial.margin, current.financial.margin_status)),
        ("HALTED", current.trading_state == "HALTED" and previous.trading_state != "HALTED"),
        ("PAUSED", current.trading_state == "PAUSED" and previous.trading_state != "PAUSED"),
        ("TRADING_STATE_CHANGED", previous.trading_state != current.trading_state
         and current.trading_state == "UNKNOWN"),
    ) if match)


@dataclass(frozen=True)
class InventoryGeneration:
    generation: DiscoveryGeneration | None
    entries: Mapping[str, NamespaceInventoryRecord]
    issues: InventoryIssues
    expires: float
    error: FailureCode | None = None

    @cached_property
    def records(self):
        return tuple(self.entries[name] for name in sorted(self.entries))


@dataclass(frozen=True)
class NamespaceGeneration:
    generation: DiscoveryGeneration
    entries: Mapping[str, ScopedMarketRecord]
    expires: float
    error: FailureCode | None = None
    inventory: NamespaceInventoryRecord | None = None
    retired: Event = field(default_factory=Event, compare=False, repr=False)
    research_retired: Event = field(default_factory=Event, compare=False, repr=False)

    @cached_property
    def records(self):
        return tuple(self.entries[name] for name in sorted(self.entries))


@dataclass(frozen=True)
class ScopedAcquisition:
    task: asyncio.Task
    deadline: float
    waiters: ProviderWaiters


@dataclass(frozen=True)
class ScopedSpotCapture:
    tokens: Mapping[int, SpotCollateral]
    expires: float


@dataclass(frozen=True)
class Refresh:
    availability: Availability
    inventory: MetadataCheck | None = None
    namespaces: tuple[NamespaceCheck, ...] = ()
    error: FailureCode | None = None
    financial_error: FailureCode | None = None

    @property
    def rate_limited(self) -> bool:
        return "RATE_LIMITED" in (
            self.error, self.financial_error, self.inventory.error if self.inventory else None, *(item.error for item in self.namespaces),
        )


@dataclass(frozen=True)
class Snapshot:
    catalog: MarketUniverseCatalog
    financial: dict[str, MarketFinancialObservation] = field(default_factory=dict)
    retired: Event = field(default_factory=Event, compare=False, repr=False)
    paused: frozenset[str] = frozenset()
    namespace_indexes: dict[str, int] = field(default_factory=dict)
    inventory_observed_at: datetime | None = None

    @cached_property
    def fingerprint(self) -> str:
        return self.catalog.fingerprint()

    @cached_property
    def observation_range(self) -> tuple[datetime, datetime]:
        times = tuple(record.observed_at for record in self.catalog.records)
        return min(times), max(times)

    @cached_property
    def stale(self) -> Snapshot:
        return Snapshot(MarketUniverseCatalog(records=tuple(
            record.model_copy(update={"metadata_status": "STALE"}) for record in self.catalog.records
        )))


class MarketUniverseDiscovery:
    def __init__(self, *, enabled: bool, network: Network,
                 client: Callable | None = None, budget=None, cache_seconds: int = CACHE_SECONDS,
                 refresh_timeout: float = REFRESH_TIMEOUT,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        if network not in ("MAINNET", "TESTNET"):
            raise DiscoveryFailure("NETWORK_MISMATCH")
        if type(cache_seconds) is not int or not 1 <= cache_seconds <= 86400:
            raise ValueError("invalid discovery cache duration")
        if not 0 < refresh_timeout <= REFRESH_TIMEOUT:
            raise ValueError("invalid discovery refresh deadline")
        self.enabled, self.network = enabled, network
        self._client, self._budget = client, budget
        self._waiters = None
        self._cache_seconds, self._refresh_timeout, self._clock = cache_seconds, refresh_timeout, clock
        self._pool = ThreadPoolExecutor(max_workers=MAX_CONCURRENCY, thread_name_prefix="market-universe")
        self._task: asyncio.Task | None = None
        self._close_task: asyncio.Task | None = None
        self._snapshot: Snapshot | None = None
        self._refresh_result = Refresh("UNAVAILABLE")
        self._deadline = self._expires = 0.0
        self._failed_attempts = 0
        self._closed = False
        self._cursor_secret = token_bytes(32)
        self._inventory: InventoryGeneration | None = None
        self._scoped_generations: OrderedDict[tuple[str | None, str], NamespaceGeneration] = OrderedDict()
        self._scoped_acquisitions: dict[tuple[str | None, str | None], ScopedAcquisition] = {}
        self._scoped_records = 0
        self._scoped_waiters = 0
        self._scoped_spot: ScopedSpotCapture | None = None
        self._legacy_started_at = None
        self._legacy_lost_scope_evidence = False

    async def _get_metadata(self, method, dex, deadline, waiters, transform=None):
        def capture():
            if waiters is not None and waiters.cancelled.is_set():
                raise DiscoveryFailure("CLOSED")
            if monotonic() >= deadline:
                raise DiscoveryFailure("TIMEOUT")
            client = self._client if self._client is not None else OfficialMetadataClient(
                self.network, budget=self._budget, cancel=waiters.cancelled if waiters else None,
            )
            raw = client(method, dex, deadline)
            observed_at = self._clock()
            return (transform(raw, observed_at) if transform else raw), observed_at

        if self._closed:
            raise DiscoveryFailure("CLOSED")
        if monotonic() >= deadline:
            raise DiscoveryFailure("TIMEOUT")
        evidence = await asyncio.get_running_loop().run_in_executor(self._pool, capture)
        if self._closed or (waiters is not None and waiters.cancelled.is_set()):
            raise DiscoveryFailure("CLOSED")
        if monotonic() >= deadline:
            raise DiscoveryFailure("TIMEOUT")
        return evidence

    async def _collect(self, deadline: float) -> tuple[Refresh, Snapshot | None]:
        async def get(method, dex=""):
            return await self._get_metadata(method, dex, deadline, self._waiters)

        try:
            raw_inventory, observed_at = await get("perpDexs")
            dexes = normalize_inventory(raw_inventory, self.network)
        except Exception as exc:
            return Refresh("UNAVAILABLE", inventory=MetadataCheck(status="FAILED", error=_failure_code(exc))), None

        inventory = MetadataCheck(status="REFRESHED", observed_at=observed_at)
        for scoped in self._scoped_generations.values():
            source = scoped.generation
            if source.dex not in dexes and source.observed_at is not None and source.observed_at <= observed_at:
                scoped.research_retired.set()
        checks: dict[str, NamespaceCheck] = {}
        records: list[MarketUniverseMetadata] = []
        targets = iter(dexes)
        financial_inputs = {}
        spot_task = None
        rate_limited = over_capacity = False

        async def collect_namespaces():
            nonlocal rate_limited, over_capacity, spot_task
            for dex in targets:
                if over_capacity or rate_limited:
                    code = "CATALOG_CAPACITY" if over_capacity else "RATE_LIMITED"
                    checks[dex] = NamespaceCheck(dex=dex, status="SKIPPED", error=code)
                    continue
                try:
                    raw, observed_at = await get("meta", dex)
                    rows = normalize_metadata(raw, network=self.network, dex=dex, observed_at=observed_at)
                except Exception as exc:
                    code = _failure_code(exc)
                    checks[dex] = NamespaceCheck(dex=dex, status="FAILED", error=code)
                    if code == "RATE_LIMITED":
                        rate_limited = True
                    if code == "CATALOG_CAPACITY":
                        over_capacity = True
                    continue
                self._retire_scoped_for_legacy_metadata(dex, observed_at, raw, rows)
                if len(records) + len(rows) > MAX_CATALOG_RECORDS:
                    over_capacity = True
                else:
                    records.extend(rows)
                    financial_inputs[dex] = raw, rows
                    if (spot_task is None and type(raw.get("collateralToken")) is int
                            and 0 <= raw["collateralToken"] < 2**31):
                        # Share the existing bounded pool and refresh deadline.
                        spot_task = asyncio.create_task(get("spotMeta"))
                checks[dex] = NamespaceCheck(dex=dex, status="REFRESHED", observed_at=observed_at)

        worker_count = min(MAX_CONCURRENCY, len(dexes))
        outcomes = await asyncio.gather(*(collect_namespaces() for _ in range(worker_count)), return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, BaseException):
                raise outcome
        spot_tokens, financial_error = None, None
        if spot_task is not None:
            try:
                raw_spot, spot_at = await spot_task
                spot_tokens = normalize_spot_tokens(raw_spot, network=self.network, observed_at=spot_at)
            except Exception as exc:
                financial_error = _failure_code(exc)
        namespaces = tuple(checks[dex] for dex in dexes)
        if over_capacity:
            return Refresh("UNAVAILABLE", inventory, namespaces, "CATALOG_CAPACITY"), None
        if any(check.status != "REFRESHED" for check in namespaces):
            availability = "PARTIAL" if namespaces[0].status == "REFRESHED" else "UNAVAILABLE"
            return Refresh(availability, inventory, namespaces, financial_error=financial_error), None
        financial = {
            observation.identity.stable_key: observation
            for dex in dexes
            for observation in normalize_financial_metadata(*financial_inputs[dex], spot_tokens)
        }
        paused = frozenset(
            record.identity.stable_key
            for raw, rows in financial_inputs.values()
            for record in rows
            if _trading_state(raw["universe"][record.universe_index], record.listed) in {"HALTED", "PAUSED"}
        )
        indexes = {row["name"]: i for i, row in enumerate(raw_inventory[1:], 1)}
        indexes[""] = 0
        return (Refresh("AVAILABLE", inventory, namespaces, financial_error=financial_error),
                Snapshot(MarketUniverseCatalog(records=tuple(records)), financial, paused=paused,
                         namespace_indexes=indexes, inventory_observed_at=inventory.observed_at))

    async def _refresh(self, started: float):
        try:
            result, snapshot = await self._collect(self._deadline)
        except Exception as exc:
            result, snapshot = Refresh("UNAVAILABLE", error=_failure_code(exc)), None
        if self._closed or (self._waiters is not None and self._waiters.cancelled.is_set()):
            self._refresh_result = Refresh("UNAVAILABLE", error="CLOSED")
            return
        now = monotonic()
        if now >= self._deadline:
            result = Refresh("UNAVAILABLE", result.inventory, result.namespaces, "TIMEOUT")
            snapshot = None
        if snapshot is not None and (self._legacy_lost_scope_evidence
                                     or self._legacy_catalog_conflicts(snapshot, assembling=True)):
            result = Refresh("PARTIAL", result.inventory, result.namespaces, "INVALID_DATA")
            snapshot = None
        if snapshot is not None:
            self._snapshot = snapshot
            self._failed_attempts = 0
            delay = max(self._cache_seconds, RATE_LIMIT_BACKOFF) if result.rate_limited else self._cache_seconds
            self._expires = started + delay
        else:
            self._failed_attempts = min(self._failed_attempts + 1, 5)
            delay = min(60, 5 * 2 ** (self._failed_attempts - 1))
            if result.rate_limited:
                delay = max(RATE_LIMIT_BACKOFF, delay)
            self._expires = now + delay
        self._refresh_result = result

    def _view(self, result: Refresh, snapshot: Snapshot | None) -> MarketUniverseResponse:
        now = self._clock()
        availability = result.availability
        if snapshot is not None and availability == "AVAILABLE":
            oldest, newest = snapshot.observation_range
            if newest > now or now - oldest > timedelta(seconds=self._cache_seconds):
                availability = "STALE"
        if snapshot is not None and availability != "AVAILABLE":
            snapshot = snapshot.stale
        decisions = () if snapshot is None else tuple(
            evaluate_discovery(record, evaluated_at=now, max_age_seconds=self._cache_seconds)
            for record in snapshot.catalog.records
        )
        return MarketUniverseResponse(
            network=self.network, availability=availability, evaluated_at=now, max_age_seconds=self._cache_seconds,
            catalog=snapshot.catalog if snapshot else None,
            catalog_fingerprint=snapshot.fingerprint if snapshot else None,
            eligibility=decisions, inventory=result.inventory, namespaces=result.namespaces, error=result.error,
        )

    async def catalog(self) -> MarketUniverseResponse:
        if self._closed:
            return self._view(Refresh("UNAVAILABLE", error="CLOSED"), None)
        if not self.enabled:
            return self._view(Refresh("DISABLED", error="DISABLED"), None)
        # Task selection/publication has no suspension points on the owning loop.
        now = monotonic()
        if now >= self._expires and (self._task is None or self._task.done()):
            if self._snapshot is not None:
                self._snapshot.retired.set()
            self._deadline = now + self._refresh_timeout
            self._legacy_started_at = self._clock()
            self._legacy_lost_scope_evidence = False
            self._waiters = ProviderWaiters(self._budget) if self._budget is not None else None
            self._task = asyncio.create_task(self._refresh(now), name="market-universe-refresh")
        if self._task is not None and not self._task.done():
            try:
                with self._waiters.waiting() if self._waiters else nullcontext():
                    await asyncio.wait_for(asyncio.shield(self._task), max(0, self._deadline - monotonic()))
            except TimeoutError:
                if not self._closed:
                    return self._view(Refresh("UNAVAILABLE", error="TIMEOUT"), self._snapshot)
        elif self._budget is not None and self._snapshot is not None:
            self._budget.cache_hit("discovery")
        if self._closed:
            return self._view(Refresh("UNAVAILABLE", error="CLOSED"), None)
        return self._view(self._refresh_result, self._snapshot)

    def _scope_error(self, network):
        if network != self.network:
            return "NETWORK_MISMATCH"
        if self._closed:
            return "CLOSED"
        return None if self.enabled else "DISABLED"

    def _active(self, snapshot):
        if (snapshot is None or monotonic() >= snapshot.expires
                or isinstance(snapshot, NamespaceGeneration) and snapshot.retired.is_set()):
            return False
        evidence = snapshot.generation
        return evidence is None or evidence.created_at <= self._clock() < evidence.expires_at

    @staticmethod
    def _scope_receipt(evidence):
        return evidence.observed_at or evidence.created_at

    def _scope_relevant(self, scope, assembling):
        return self._active(scope) or (assembling and scope is not None and scope.generation is not None
                                       and self._scope_receipt(scope.generation) >= self._legacy_started_at)

    def _note_scope_eviction(self, scope):
        # A pending legacy refresh must not publish if newer contradictory
        # evidence might have disappeared before its final comparison.
        if (self._task is not None and not self._task.done() and scope is not None and scope.generation is not None
                and self._scope_receipt(scope.generation) >= self._legacy_started_at):
            self._legacy_lost_scope_evidence = True

    def _legacy_catalog_conflicts(self, snapshot, *, assembling=False):
        inventory = self._inventory
        if (self._scope_relevant(inventory, assembling) and inventory.generation is not None
                and snapshot.inventory_observed_at is not None
                and inventory.generation.observed_at >= snapshot.inventory_observed_at):
            if inventory.generation.inventory_complete and inventory.entries.keys() != snapshot.namespace_indexes.keys():
                return True
            for dex, ordinal in snapshot.namespace_indexes.items():
                item = inventory.entries.get(dex)
                if item is not None and (item.status == "CONFLICT" or item.provider_index != ordinal):
                    return True
        # Only compare the newest retained observation of each DEX. Publication
        # order can differ from source receipt order when the legacy collector is still assembling.
        latest = {}
        for scoped in self._scoped_generations.values():
            if not self._scope_relevant(scoped, assembling):
                continue
            evidence = scoped.generation
            previous = latest.get(evidence.dex)
            if previous is None or self._scope_receipt(evidence) >= self._scope_receipt(previous.generation):
                latest[evidence.dex] = scoped
        for dex, scoped in latest.items():
            prior = {row.identity.instrument_name: row for row in snapshot.catalog.records
                     if row.identity.dex == dex}
            if not prior:
                continue
            legacy_observed_at = next(iter(prior.values())).observed_at
            if self._scope_receipt(scoped.generation) < legacy_observed_at:
                continue
            if scoped.error is not None or scoped.entries.keys() != prior.keys():
                return True
            for name, row in prior.items():
                current = scoped.entries[name]
                known = snapshot.financial.get(row.identity.stable_key)
                is_paused = current.trading_state in {"HALTED", "PAUSED"}
                if ((row.universe_index, row.sz_decimals, row.listed) !=
                        (current.metadata.universe_index, current.metadata.sz_decimals, current.metadata.listed)
                        or is_paused != (row.identity.stable_key in snapshot.paused)):
                    return True
                if known is not None and ((known.collateral_token_index, known.margin, known.margin_status)
                        != (current.financial.collateral_token_index, current.financial.margin,
                            current.financial.margin_status)
                        or ("COLLATERAL_INVALID" in known.issues) != (current.financial.collateral_status == "UNSUPPORTED")):
                    return True
        return False

    def _retire_conflicting_catalog(self):
        snapshot = self._snapshot
        if snapshot is not None and not snapshot.retired.is_set() and self._legacy_catalog_conflicts(snapshot):
            snapshot.retired.set()
            self._expires = 0.0

    def _retire_scoped_for_legacy_metadata(self, dex, observed_at, raw, records):
        scopes = tuple(scope for scope in self._scoped_generations.values()
                       if scope.generation.dex == dex and self._active(scope) and scope.error is None
                       and scope.generation.observed_at < observed_at)
        if scopes:
            _, fingerprint = _describe_scoped_metadata(raw, records)
            for scope in scopes:
                if scope.generation.source_fingerprint != fingerprint:
                    scope.research_retired.set()

    def _scope_lifetime(self, observed_at, error=None, inventory=None):
        now = self._clock()
        if observed_at is not None and observed_at > now:
            raise DiscoveryFailure("INVALID_DATA")
        seconds = (self._cache_seconds if error is None else
                   RATE_LIMIT_BACKOFF if error == "RATE_LIMITED" else SCOPED_FAILURE_SECONDS)
        expires_at = (observed_at or now) + timedelta(seconds=seconds)
        if inventory is not None:
            expires_at = min(expires_at, inventory.expires_at)
        return now, expires_at, monotonic() + (expires_at - now).total_seconds()

    @staticmethod
    def _scope_failure(network, error, response_type):
        return response_type(
            network=network, error=error,
            status="RESTART_REQUIRED" if error in {"GENERATION_EXPIRED", "INVALID_CURSOR"} else "UNAVAILABLE",
        )

    async def _scoped_acquire(self, key, collect, deadline):
        if self._closed:
            return "CLOSED"
        if self._scoped_waiters >= MAX_SCOPED_WAITERS:
            return "BUSY"
        pending = self._scoped_acquisitions.get(key)
        if pending is None:
            if monotonic() >= deadline:
                return "TIMEOUT"
            if len(self._scoped_acquisitions) >= MAX_SCOPED_ACQUISITIONS:
                return "BUSY"

            async def acquire():
                try:
                    return await collect(deadline, waiters)
                except Exception as exc:
                    return _failure_code(exc)
                finally:
                    self._scoped_acquisitions.pop(key, None)

            waiters = ProviderWaiters(self._budget)
            pending = ScopedAcquisition(asyncio.create_task(acquire(), name="market-universe-scope"),
                                        deadline, waiters)
            self._scoped_acquisitions[key] = pending
        self._scoped_waiters += 1
        try:
            with pending.waiters.waiting():
                return await asyncio.wait_for(asyncio.shield(pending.task),
                                              max(0, min(deadline, pending.deadline) - monotonic()))
        except TimeoutError:
            return "TIMEOUT"
        finally:
            self._scoped_waiters -= 1

    async def _capture_inventory(self, deadline, waiters):
        try:
            (entries, issues), observed_at = await self._get_metadata(
                "perpDexs", "", deadline, waiters, lambda raw, _: _scope_inventory(raw, self.network),
            )
            created_at, expires_at, expires = self._scope_lifetime(observed_at)
        except Exception as exc:
            error = _failure_code(exc)
            if error == "CLOSED":
                return error
            _, _, expires = self._scope_lifetime(None, error)
            self._note_scope_eviction(self._inventory)
            self._inventory = InventoryGeneration(None, MappingProxyType({}), InventoryIssues(), expires, error)
            return self._inventory
        complete = not (issues.malformed or issues.duplicate)
        fingerprint = stable_fingerprint({
            "version": SCOPED_SCHEMA_VERSION, "network": self.network, "entries": entries, "issues": issues,
        })
        generation_id = uuid4().hex
        evidence = DiscoveryGeneration(
            generation_id=generation_id, inventory_generation_id=generation_id,
            inventory_fingerprint=fingerprint, source_fingerprint=fingerprint, network=self.network,
            scope="NAMESPACE_INVENTORY", dex=None, created_at=created_at, expires_at=expires_at,
            observed_at=observed_at, inventory_observed_at=observed_at,
            lifecycle="ACTIVE" if complete else "INCOMPLETE", inventory_complete=complete,
            namespace_metadata_complete=None, records_complete=complete,
        )
        self._note_scope_eviction(self._inventory)
        self._inventory = InventoryGeneration(evidence, MappingProxyType(entries), issues, expires)
        self._retire_conflicting_catalog()
        return self._inventory

    async def _scope_inventory_snapshot(self, deadline):
        if self._closed:
            return "CLOSED"
        if self._active(self._inventory):
            if self._budget is not None:
                self._budget.cache_hit("discovery")
            return self._inventory
        captured = await self._scoped_acquire((None, None), self._capture_inventory, deadline)
        if isinstance(captured, str):
            return captured
        if captured is not self._inventory or not self._active(captured):
            return "GENERATION_EXPIRED"
        return captured

    def _scope_cursor(self, value, network, scope, dex, page_size, query):
        cursor = decode_cursor(value, self._cursor_secret)
        if cursor is not None and (cursor.network, cursor.scope, cursor.dex, cursor.page_size,
                                   getattr(cursor, "query", None)) == (
            network, scope, dex, page_size, query,
        ):
            return cursor
        return None

    def _scope_slice(self, evidence, records, page_size, offset, query):
        end = offset + page_size
        continuation = None
        if end < len(records):
            binding = dict(
                network=evidence.network, scope=evidence.scope, dex=evidence.dex,
                generation=evidence.generation_id, inventory=evidence.inventory_generation_id,
                page_size=page_size, offset=end,
            )
            token = Cursor(**binding) if query is None else QueryCursor(**binding, query=query)
            continuation = encode_cursor(token, self._cursor_secret)
        return records[offset:end], continuation

    def _scope_page(self, snapshot, page_size, offset, response_type, *, matches, query, **fields):
        evidence = snapshot.generation
        records, continuation = self._scope_slice(evidence, matches, page_size, offset, query)
        status = ("UNAVAILABLE" if snapshot.error is not None else
                  "AVAILABLE" if evidence.inventory_complete else "PARTIAL")
        retained = len(snapshot.records) if snapshot.error is None else None
        return response_type(
            network=self.network, generation=evidence, status=status, records=records,
            next_cursor=continuation, error=snapshot.error,
            total_count=retained if evidence.records_complete else None,
            qualified_count=len(snapshot.records) if evidence.namespace_metadata_complete else 0,
            retained_count=retained, match_count=len(matches) if snapshot.error is None else None,
            page_complete=snapshot.error is None, **fields,
        )

    async def namespace_inventory(self, *, network: Network, page_size: int = DEFAULT_PAGE_SIZE,
                                  cursor: str | None = None, search: str = "",
                                  expected_generation_id: str | None = None) -> NamespaceInventoryPage:
        response_type = NamespaceInventoryPage
        error = self._scope_error(network)
        if error is not None:
            return self._scope_failure(network, error, response_type)
        search = search.strip().casefold()
        query = stable_fingerprint(search) if search else None
        if cursor is not None:
            token = self._scope_cursor(cursor, network, "NAMESPACE_INVENTORY", None, page_size, query)
            if token is None or (expected_generation_id is not None and expected_generation_id != token.generation):
                return self._scope_failure(network, "INVALID_CURSOR", response_type)
            snapshot = self._inventory
            if (not self._active(snapshot) or snapshot.generation is None
                    or snapshot.generation.generation_id != token.generation):
                return self._scope_failure(network, "GENERATION_EXPIRED", response_type)
            offset = token.offset
        elif expected_generation_id is not None:
            snapshot = self._inventory
            if (not self._active(snapshot) or snapshot.generation is None
                    or snapshot.generation.generation_id != expected_generation_id):
                return self._scope_failure(network, "GENERATION_EXPIRED", response_type)
            offset = 0
        else:
            snapshot = await self._scope_inventory_snapshot(monotonic() + self._refresh_timeout)
            if isinstance(snapshot, str):
                return self._scope_failure(network, snapshot, response_type)
            if snapshot.generation is None:
                return self._scope_failure(network, snapshot.error, response_type)
            offset = 0
        matches = (tuple(row for row in snapshot.records if search in (row.dex or "core").casefold())
                   if search else snapshot.records)
        return self._scope_page(snapshot, page_size, offset, response_type, matches=matches, query=query,
                                inventory_issues=snapshot.issues)

    async def _capture_namespace(self, deadline, waiters, dex, inventory):
        try:
            (entries, fingerprint), observed_at = await self._get_metadata(
                "meta", dex, deadline, waiters,
                lambda raw, observed_at: _scope_metadata(raw, network=self.network, dex=dex,
                                                         observed_at=observed_at),
            )
            error = None
        except Exception as exc:
            error = _failure_code(exc)
            if error == "CLOSED":
                return error
            entries, fingerprint, observed_at = {}, None, None
        if inventory is not None and not self._active(inventory):
            return "GENERATION_EXPIRED"
        parent = inventory.generation if inventory is not None else None
        created_at, expires_at, expires = self._scope_lifetime(observed_at, error, parent)
        if expires_at <= created_at:
            return "GENERATION_EXPIRED"
        previous = max((item for item in reversed(self._scoped_generations.values())
                        if item.generation.dex == dex and item.error is None
                        and observed_at is not None and self._scope_receipt(item.generation) <= observed_at),
                       key=lambda item: self._scope_receipt(item.generation), default=None)
        if previous is not None:
            entries = {
                name: record.model_copy(update={"changes": _metadata_changes(previous.entries.get(name), record)})
                for name, record in entries.items()
            }
        evidence = DiscoveryGeneration(
            generation_id=uuid4().hex, inventory_generation_id=parent.generation_id if parent else None,
            inventory_fingerprint=parent.inventory_fingerprint if parent else None,
            inventory_observed_at=parent.observed_at if parent else None,
            source_fingerprint=fingerprint, network=self.network, scope="NAMESPACE_METADATA", dex=dex,
            observed_at=observed_at, created_at=created_at, expires_at=expires_at,
            lifecycle="ACTIVE" if error is None else "INCOMPLETE",
            inventory_complete=parent is not None and parent.inventory_complete,
            namespace_metadata_complete=error is None, records_complete=error is None,
        )
        snapshot = NamespaceGeneration(evidence, MappingProxyType(entries), expires, error,
                                       inventory.entries[dex] if inventory is not None else None)
        # A worker can check its captured object without traversing mutable
        # maps while other requests publish or evict generations.
        for other in self._scoped_generations.values():
            if other.generation.dex != dex:
                continue
            if self._scope_receipt(other.generation) > self._scope_receipt(evidence):
                snapshot.retired.set()
            else:
                other.retired.set()
        key = (evidence.inventory_generation_id, dex)
        previous_key = self._scoped_generations.pop(key, None)
        if previous_key is not None:
            if snapshot.retired.is_set() and self._active(previous_key):
                self._scoped_generations[key] = previous_key
                return "GENERATION_EXPIRED"
            previous_key.retired.set()
            self._note_scope_eviction(previous_key)
            self._scoped_records -= len(previous_key.entries)
        self._scoped_generations[key] = snapshot
        self._scoped_records += len(entries)
        while (len(self._scoped_generations) > MAX_SCOPED_GENERATIONS
               or self._scoped_records > MAX_SCOPED_RECORDS):
            _, evicted = self._scoped_generations.popitem(last=False)
            evicted.retired.set()
            self._note_scope_eviction(evicted)
            self._scoped_records -= len(evicted.entries)
        self._retire_conflicting_catalog()
        return snapshot

    async def _namespace_snapshot(self, dex, inventory_generation_id, deadline):
        if self._closed:
            return "CLOSED"
        if inventory_generation_id is None:
            inventory = await self._scope_inventory_snapshot(deadline)
            if isinstance(inventory, str):
                return inventory
            if inventory.generation is None:
                if dex:
                    return inventory.error
                inventory = None  # Core can be qualified independently of unavailable HIP-3 enumeration.
        else:
            inventory = self._inventory
            if (not self._active(inventory) or inventory.generation is None
                    or inventory.generation.generation_id != inventory_generation_id):
                return "GENERATION_EXPIRED"
        actual_id = None
        if inventory is not None:
            actual_id = inventory.generation.generation_id
            entry = inventory.entries.get(dex)
            if entry is None:
                return "NAMESPACE_UNAVAILABLE"
            if entry.status == "CONFLICT":
                return "NAMESPACE_CONFLICT"
        key = (actual_id, dex)
        snapshot = self._scoped_generations.get(key)
        if self._active(snapshot):
            if self._budget is not None:
                self._budget.cache_hit("discovery")
            return snapshot
        acquired = await self._scoped_acquire(
            key, lambda until, waiters: self._capture_namespace(until, waiters, dex, inventory), deadline,
        )
        if isinstance(acquired, str):
            return acquired
        if self._scoped_generations.get(key) is not acquired or not self._active(acquired):
            return "GENERATION_EXPIRED"
        return acquired

    def _expected_namespace(self, dex, inventory_generation_id, expected_generation_id):
        for snapshot in self._scoped_generations.values():
            evidence = snapshot.generation
            if (evidence.generation_id == expected_generation_id and evidence.dex == dex
                    and (inventory_generation_id is None or evidence.inventory_generation_id == inventory_generation_id)
                    and self._active(snapshot)):
                return snapshot
        return "GENERATION_EXPIRED"

    async def market_page(self, *, network: Network, dex: str = "", inventory_generation_id: str | None = None,
                          page_size: int = DEFAULT_PAGE_SIZE, cursor: str | None = None,
                          expected_generation_id: str | None = None,
                          query: MarketPageQuery = MarketPageQuery()) -> ScopedMarketPage:
        response_type = ScopedMarketPage
        error = self._scope_error(network)
        if error is not None:
            return self._scope_failure(network, error, response_type)
        fingerprint = query.fingerprint()
        if query.coverage == "RETAINED":
            return self._retained_market_page(network, inventory_generation_id, page_size, cursor,
                                              expected_generation_id, query, fingerprint)
        if cursor is not None:
            token = self._scope_cursor(cursor, network, "NAMESPACE_METADATA", dex, page_size, fingerprint)
            if (token is None or (inventory_generation_id is not None and inventory_generation_id != token.inventory)
                    or (expected_generation_id is not None and expected_generation_id != token.generation)):
                return self._scope_failure(network, "INVALID_CURSOR", response_type)
            snapshot = self._scoped_generations.get((token.inventory, token.dex))
            if not self._active(snapshot) or snapshot.generation.generation_id != token.generation:
                return self._scope_failure(network, "GENERATION_EXPIRED", response_type)
            offset = token.offset
        else:
            snapshot = (self._expected_namespace(dex, inventory_generation_id, expected_generation_id)
                        if expected_generation_id is not None else
                        await self._namespace_snapshot(dex, inventory_generation_id, monotonic() + self._refresh_timeout))
            if isinstance(snapshot, str):
                return self._scope_failure(network, snapshot, response_type)
            offset = 0
        matches = query.select(snapshot.records) if fingerprint is not None else snapshot.records
        return self._scope_page(snapshot, page_size, offset, response_type, matches=matches, query=fingerprint)

    def _retained_market_page(self, network, inventory_id, page_size, cursor, expected, query, fingerprint):
        """Search the currently usable scope set without acquiring or copying it to another store."""
        response_type = ScopedMarketPage
        token = None
        if cursor is not None:
            token = self._scope_cursor(cursor, network, "RETAINED_MARKETS", None, page_size, fingerprint)
            if (token is None or (inventory_id is not None and token.inventory != inventory_id)
                    or (expected is not None and token.generation != expected)):
                return self._scope_failure(network, "INVALID_CURSOR", response_type)
            expected = token.generation

        inventory = self._inventory.generation if self._active(self._inventory) else None
        parent = inventory.generation_id if inventory is not None else None
        if inventory_id is not None and inventory_id != parent:
            return self._scope_failure(network, "GENERATION_EXPIRED", response_type)

        scopes = sorted((snapshot for (owner, _), snapshot in self._scoped_generations.items()
                         if owner == parent and snapshot.error is None and self._active(snapshot)),
                        key=lambda snapshot: snapshot.generation.dex)
        searched = tuple(snapshot.generation for snapshot in scopes)
        source = stable_fingerprint((parent, tuple(scope.generation_id for scope in searched)))
        generation_id = source[:32]
        if expected is not None and (expected != generation_id or not (searched or inventory)):
            return self._scope_failure(network, "GENERATION_EXPIRED", response_type)

        evidence = None
        bounds = (*searched, inventory) if inventory is not None else searched
        if bounds:
            evidence = DiscoveryGeneration(
                generation_id=generation_id, inventory_generation_id=parent,
                inventory_fingerprint=inventory.source_fingerprint if inventory is not None else None,
                inventory_observed_at=inventory.observed_at if inventory is not None else None,
                source_fingerprint=source, network=network, scope="RETAINED_MARKETS", dex=None,
                observed_at=min((scope.observed_at for scope in searched), default=None),
                created_at=max(scope.created_at for scope in bounds), expires_at=min(scope.expires_at for scope in bounds),
                lifecycle="INCOMPLETE", inventory_complete=inventory is not None and inventory.inventory_complete,
                namespace_metadata_complete=None, records_complete=False,
            )
        canonical = tuple(sorted((record for snapshot in scopes for record in snapshot.records),
                                 key=lambda record: record.metadata.identity.stable_key))
        matches = query.select(canonical)
        records, continuation = self._scope_slice(evidence, matches, page_size, token.offset if token else 0, fingerprint)
        return response_type(
            network=network, generation=evidence, status="PARTIAL", records=records, next_cursor=continuation,
            qualified_count=len(canonical), retained_count=len(canonical), match_count=len(matches),
            page_complete=True, searched_scopes=searched,
        )

    async def market_metadata(self, *, network: Network, dex: str = "", instrument_name: str,
                              inventory_generation_id: str | None = None,
                              expected_generation_id: str | None = None) -> ScopedMarketLookup:
        response_type = ScopedMarketLookup
        error = self._scope_error(network)
        if error is not None:
            return self._scope_failure(network, error, response_type)
        snapshot = (self._expected_namespace(dex, inventory_generation_id, expected_generation_id)
                    if expected_generation_id is not None else
                    await self._namespace_snapshot(dex, inventory_generation_id, monotonic() + self._refresh_timeout))
        if isinstance(snapshot, str):
            return self._scope_failure(network, snapshot, response_type)
        record = snapshot.entries.get(instrument_name)
        return response_type(
            network=network, generation=snapshot.generation, record=record,
            status=("UNAVAILABLE" if record is None else
                    "AVAILABLE" if snapshot.generation.inventory_complete else "PARTIAL"),
            error=snapshot.error or ("MARKET_NOT_FOUND" if record is None else None),
        )

    def scoped_namespace_evidence(
        self, network: Network, dex: str, generation_id: str, record: ScopedMarketRecord | None = None,
    ) -> NamespaceGeneration:
        """Read retained evidence only. No catalog, inventory or metadata acquisition."""
        error = self._scope_error(network)
        if error is not None:
            raise DiscoveryFailure(error)
        scope = self._expected_namespace(dex, None, generation_id)
        if isinstance(scope, str):
            raise DiscoveryFailure(scope)
        if scope.error is not None:
            raise DiscoveryFailure(scope.error)

        inventory = self._inventory
        evidence = scope.generation
        if self._active(inventory) and inventory.generation is not None:
            entry = inventory.entries.get(dex)
            if entry is not None and entry.status == "CONFLICT":
                scope.retired.set()
                raise DiscoveryFailure("NAMESPACE_CONFLICT")
            if inventory.generation.inventory_complete and entry is None:
                scope.retired.set()
                raise DiscoveryFailure("GENERATION_EXPIRED")
        if any(item.generation.dex == dex and item is not scope and self._active(item)
               and self._scope_receipt(item.generation) >= self._scope_receipt(evidence)
               and item.generation.created_at >= evidence.created_at
               for item in self._scoped_generations.values()):
            scope.retired.set()
            raise DiscoveryFailure("GENERATION_EXPIRED")
        legacy = self._snapshot
        if record is not None and legacy is not None and not legacy.retired.is_set() and monotonic() < self._expires:
            key = record.metadata.identity.stable_key
            source = legacy.financial.get(key)
            if (source is not None and source.metadata.observed_at >= record.metadata.observed_at
                    and (not self._legacy_market_matches(source, record)
                         or (key in legacy.paused) != (record.trading_state in {"HALTED", "PAUSED"}))):
                scope.retired.set()
                raise DiscoveryFailure("METADATA_CHANGED")
        return scope

    def retire_scoped_namespace(self, scope: NamespaceGeneration, observed_at: datetime):
        """Retire a retained binding when a newer context response contradicts its metadata."""
        evidence = scope.generation
        key = (evidence.inventory_generation_id, evidence.dex)
        if self._scoped_generations.get(key) is not scope or observed_at < evidence.observed_at:
            return
        scope.retired.set()
        if self._task is not None and not self._task.done() and observed_at >= self._legacy_started_at:
            self._legacy_lost_scope_evidence = True
        legacy = self._snapshot
        if legacy is not None and any(
            row.identity.dex == evidence.dex and row.observed_at <= observed_at for row in legacy.catalog.records
        ):
            legacy.retired.set()
            self._expires = 0.0

    async def _capture_scoped_spot(self, deadline, waiters):
        tokens, observed_at = await self._get_metadata(
            "spotMeta", "", deadline, waiters,
            lambda raw, at: normalize_spot_tokens(raw, network=self.network, observed_at=at),
        )
        _, _, expires = self._scope_lifetime(observed_at)
        self._scoped_spot = ScopedSpotCapture(MappingProxyType(tokens), expires)
        return self._scoped_spot

    def paper_evaluated_at(self) -> datetime:
        return self._clock()

    async def scoped_paper_evidence(
        self, identity: MarketInstrumentIdentity, selection: ScopedPaperSelection, *, resolve_collateral: bool = False,
        allow_collateral_acquisition: bool = True,
    ) -> tuple[ScopedPaperEvidence, Callable[[], bool]]:
        """Resolve evidence for one market, independently of the legacy catalog."""
        scope = self.scoped_namespace_evidence(identity.network, identity.dex, selection.generation_id)
        generation = scope.generation
        record = scope.entries.get(identity.instrument_name)
        if record is None or record.metadata.identity != identity:
            raise DiscoveryFailure("IDENTITY_MISMATCH")
        if record.metadata_fingerprint != selection.metadata_fingerprint:
            raise DiscoveryFailure("METADATA_CHANGED")
        self.scoped_namespace_evidence(identity.network, identity.dex, selection.generation_id, record)
        if scope.research_retired.is_set():
            raise DiscoveryFailure("METADATA_CHANGED")
        if not record.metadata.listed:
            raise DiscoveryFailure("MARKET_DELISTED")
        if record.trading_state in {"HALTED", "PAUSED"}:
            raise DiscoveryFailure("MARKET_HALTED" if record.trading_state == "HALTED" else "MARKET_PAUSED")
        if record.research_payoff == "UNSUPPORTED":
            raise DiscoveryFailure("UNSUPPORTED_INSTRUMENT_PAYOFF")
        if record.metadata.sz_decimals is None:
            raise DiscoveryFailure("PRECISION_UNSUPPORTED")
        if generation.lifecycle != "ACTIVE" or not generation.namespace_metadata_complete:
            raise DiscoveryFailure("UNSUPPORTED_METADATA")

        metadata, financial = record.metadata, record.financial
        index = financial.collateral_token_index
        spot = None
        if resolve_collateral and index is not None:
            spot = self._scoped_spot
            if spot is None or monotonic() >= spot.expires:
                if not allow_collateral_acquisition:
                    raise DiscoveryFailure("GENERATION_EXPIRED")
                started = monotonic()
                spot = await self._scoped_acquire(
                    SCOPED_FINANCIAL_KEY, self._capture_scoped_spot,
                    min(scope.expires, started + min(self._refresh_timeout, SCOPED_FINANCIAL_SECONDS)),
                )
                if not self._active(scope):
                    raise DiscoveryFailure("GENERATION_EXPIRED")
                if scope.research_retired.is_set():
                    raise DiscoveryFailure("METADATA_CHANGED")
                if isinstance(spot, str):
                    raise DiscoveryFailure(spot)
            elif self._budget is not None:
                self._budget.cache_hit("discovery")

        collateral = spot.tokens.get(index) if spot is not None else None
        if collateral is not None:
            collateral_status, issues = "SOURCE_OBSERVED", ()
        elif index is not None:
            collateral_status, issues = (("UNAVAILABLE", ("TOKEN_METADATA_UNAVAILABLE",)) if spot is None
                                          else ("UNSUPPORTED", ("TOKEN_UNRESOLVED",)))
        elif financial.collateral_status == "UNSUPPORTED":
            collateral_status, issues = "UNSUPPORTED", ("COLLATERAL_INVALID",)
        else:
            collateral_status, issues = "UNAVAILABLE", ("COLLATERAL_MISSING",)
        observation = MarketFinancialObservation(
            metadata=metadata, metadata_fingerprint=record.metadata_fingerprint,
            collateral_token_index=index, collateral=collateral, collateral_status=collateral_status,
            collateral_source="HYPERLIQUID_INFO_SPOT_META" if collateral is not None else None,
            margin=financial.margin, margin_status=financial.margin_status, issues=issues,
            documented_units=documented_core_units(metadata, collateral),
        )
        valid_until = min(generation.expires_at, observation.valid_until(self._cache_seconds))
        key = (generation.inventory_generation_id, generation.dex)

        def current():
            now = self._clock()
            if (self._scope_error(identity.network) is not None or self._scoped_generations.get(key) is not scope
                    or not self._active(scope) or scope.research_retired.is_set() or now >= valid_until
                    or (collateral is not None and collateral.observed_at > now)
                    or (spot is not None and (self._scoped_spot is not spot or monotonic() >= spot.expires))):
                return False
            inventory = self._inventory
            if scope.inventory is not None and (
                not self._active(inventory) or inventory.generation is None
                or inventory.generation.generation_id != generation.inventory_generation_id
                or inventory.entries.get(identity.dex) != scope.inventory
            ):
                return False
            legacy = self._snapshot
            if collateral is not None and legacy is not None and not legacy.retired.is_set():
                source = legacy.financial.get(identity.stable_key)
                newer = source.collateral if source is not None else None
                if (newer is not None and newer.observed_at > collateral.observed_at
                        and (newer.token_id, newer.symbol, newer.canonical, newer.index)
                        != (collateral.token_id, collateral.symbol, collateral.canonical, collateral.index)):
                    return False
            return True

        if not current():
            raise DiscoveryFailure("GENERATION_EXPIRED")
        try:
            evidence = ScopedPaperEvidence(
                generation=generation, inventory=scope.inventory, record=record,
                financial=observation, max_age_seconds=self._cache_seconds, valid_until=valid_until,
            )
        except ValueError:
            raise DiscoveryFailure("UNSUPPORTED_METADATA") from None
        return evidence, current

    def retained_catalog(self) -> MarketUniverseResponse | None:
        """Expose an already qualified legacy view without triggering discovery."""
        snapshot = self._snapshot
        if (self._scope_error(self.network) or snapshot is None or snapshot.retired.is_set()
                or self._refresh_result.availability != "AVAILABLE" or monotonic() >= self._expires):
            return None
        return self._view(self._refresh_result, snapshot)

    def scoped_catalog_evidence(self, record: ScopedMarketRecord):
        """Use legacy financial evidence only when its retained market agrees with scope."""
        legacy = self._snapshot
        if legacy is None:
            return None
        identity = record.metadata.identity
        generation = self.paper_generation(legacy.fingerprint, identity)
        if generation is None or self._clock() >= generation[0] or not generation[1]():
            return None
        source = legacy.financial.get(identity.stable_key)
        if source is None or not self._legacy_market_matches(source, record) or record.trading_state in {"HALTED", "PAUSED"}:
            return None
        return (legacy.fingerprint, generation[0], source.metadata_fingerprint), source

    @staticmethod
    def _legacy_market_matches(source, record):
        financial = record.financial
        return (context_binding(source.metadata) == context_binding(record.metadata)
                and (source.collateral_token_index, source.margin, source.margin_status) ==
                (financial.collateral_token_index, financial.margin, financial.margin_status)
                and ("COLLATERAL_INVALID" in source.issues) == (financial.collateral_status == "UNSUPPORTED"))

    @property
    def metadata_max_age_seconds(self) -> int:
        return self._cache_seconds

    def paper_generation(self, fingerprint: str, identity: MarketInstrumentIdentity | None = None):
        """Capture the current generation's deadline and thread-safe validity check."""
        snapshot = self._snapshot
        if (self._closed or snapshot is None or snapshot.retired.is_set()
                or snapshot.fingerprint != fingerprint or (identity is not None and identity.stable_key in snapshot.paused)):
            return None
        deadline = snapshot.observation_range[0] + timedelta(seconds=self._cache_seconds)
        return deadline, lambda: not snapshot.retired.is_set()

    def financial_observation(self, fingerprint: str, identity: MarketInstrumentIdentity):
        """Resolve server-owned financial evidence from the same active catalog."""
        snapshot = self._snapshot
        if self.paper_generation(fingerprint, identity) is None:
            return None
        return snapshot.financial.get(identity.stable_key)

    async def _drain(self):
        try:
            tasks = [pending.task for pending in self._scoped_acquisitions.values()]
            if self._task is not None:
                tasks.append(self._task)
            await asyncio.gather(*tasks)
        finally:
            await asyncio.to_thread(self._pool.shutdown, wait=True, cancel_futures=True)

    async def close(self):
        self._closed = True
        if self._waiters is not None:
            self._waiters.retire()
        for pending in self._scoped_acquisitions.values():
            pending.waiters.retire()
        if self._snapshot is not None:
            self._snapshot.retired.set()
        self._scoped_spot = None
        if self._close_task is None:
            self._close_task = asyncio.create_task(self._drain(), name="market-universe-shutdown")
        await asyncio.shield(self._close_task)

import type {
  DiscoveryPageRequest, MarketNamespace, MarketUniverseIdentity, MarketUniverseMetadata, MarketUniverseNetwork, MarketUniverseResponse,
  ScopedMarketGeneration, ScopedMarketPage, ScopedMarketPageRequest, ScopedMarketRecord, ScopedObservationSelection,
} from '../types/marketUniverse';
import type { ScopedObservationResponse } from './marketSummaries';
import { checkedScopedFinancialMetadata } from './marketRisk';

export const marketUniverseByteLimit = 5_000_000;
const maxRecords = 4096;
const maxNamespaces = 64;
const errors: readonly string[] = [
  'DISABLED', 'CLOSED', 'TIMEOUT', 'RATE_LIMITED', 'FORBIDDEN', 'UPSTREAM_ERROR', 'NETWORK_ERROR',
  'SDK_UNAVAILABLE', 'CLEANUP_ERROR', 'MISSING_METADATA', 'INVALID_DATA', 'NETWORK_MISMATCH',
  'NAMESPACE_CONFLICT', 'UNSUPPORTED_METADATA', 'RESPONSE_TOO_LARGE', 'CATALOG_CAPACITY',
];
const availability: readonly string[] = ['AVAILABLE', 'PARTIAL', 'STALE', 'UNAVAILABLE', 'DISABLED'];
const limitations = ['METADATA_ONLY', 'NO_PAPER_RESEARCH', 'NO_EXECUTION'];

const object = (x: unknown): x is Record<string, unknown> =>
  typeof x === 'object' && x !== null && !Array.isArray(x);
const versioned = (x: unknown): x is Record<string, unknown> =>
  object(x) && x.contract_version === 'phase180b-v2';
const readOnly = (x: Record<string, unknown>) => x.read_only === true && x.authority === 'NONE';
const hasNoTradeAuthority = (x: Record<string, unknown>) =>
  readOnly(x) && x.paper_research_eligible === false && x.execution_eligible === false;
const integer = (x: unknown, min: number, max: number): x is number =>
  typeof x === 'number' && Number.isInteger(x) && x >= min && x <= max;
const namespacePart = (x: unknown, max: number): x is string =>
  typeof x === 'string' && x.length <= max && /^[A-Za-z0-9]/.test(x) && !/[^A-Za-z0-9._-]/.test(x);
const digest = (x: unknown) => typeof x === 'string' && x.length === 64 && !/[^a-f0-9]/.test(x);
const failure = (x: unknown) => typeof x === 'string' && errors.includes(x);

function malformed(): never {
  throw new Error('Invalid or unsupported market universe response.');
}

export function marketUniverseTimestamp(x: unknown): bigint {
  if (typeof x !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{6})?Z$/.test(x)) malformed();
  const milliseconds = Date.parse(x);
  if (!Number.isFinite(milliseconds) || !x.endsWith('Z') || x.startsWith('0000') ||
      new Date(milliseconds).toISOString().slice(0, 19) !== x.slice(0, 19)) malformed();
  return BigInt(milliseconds) * 1000n + BigInt(x.length === 27 ? x.slice(23, 26) : 0);
}

export function marketUniverseKey(identity: MarketUniverseIdentity): string {
  return `${identity.venue}:${identity.network}:${identity.instrument_type}:${identity.dex}:${identity.instrument_name}`;
}

export function checkedMarketUniverseIdentity(value: unknown, network: MarketUniverseResponse['network']): MarketUniverseIdentity {
  if (!versioned(value) || value.venue !== 'HYPERLIQUID' || value.network !== network ||
      !namespacePart(value.instrument_name, 64)) malformed();
  if (value.instrument_type === 'CORE_PERP' ? value.dex !== '' :
      value.instrument_type !== 'HIP3_PERP' || !namespacePart(value.dex, 32)) malformed();
  return value as unknown as MarketUniverseIdentity;
}

function checkedOfficialMarketMetadata(value: unknown, network: MarketUniverseNetwork): MarketUniverseMetadata {
  if (!versioned(value)) malformed();
  const identity = checkedMarketUniverseIdentity(value.identity, network);
  const { dex, instrument_name } = identity;
  const core = identity.instrument_type === 'CORE_PERP';
  if (value.source_coin !== (core ? instrument_name : `${dex}:${instrument_name}`) ||
      value.metadata_source !== (core ? 'OFFICIAL_SDK_CORE_META' : 'OFFICIAL_SDK_HIP3_META') ||
      (value.metadata_status !== 'EXCHANGE_VERIFIED' && value.metadata_status !== 'STALE') ||
      typeof value.listed !== 'boolean' || !integer(value.sz_decimals, 0, 6) ||
      !integer(value.universe_index, 0, 9999)) malformed();
  return value as unknown as MarketUniverseMetadata;
}

function checkResult(value: unknown, allowedToSkip: boolean): asserts value is Record<string, unknown> {
  if (!versioned(value)) malformed();
  if (value.status === 'REFRESHED') {
    if (value.error !== null) malformed();
    marketUniverseTimestamp(value.observed_at);
  } else if ((value.status !== 'FAILED' && !(allowedToSkip && value.status === 'SKIPPED')) ||
      value.observed_at !== null || !failure(value.error)) malformed();
}

export function checkedMarketUniverse(value: unknown): MarketUniverseResponse {
  if (!versioned(value)) malformed();
  const advertisedLimitations = value.limitations;
  if (value.schema_version !== 'phase181-v1' || !hasNoTradeAuthority(value) ||
      (value.network !== 'MAINNET' && value.network !== 'TESTNET') ||
      typeof value.availability !== 'string' || !availability.includes(value.availability) ||
      !integer(value.max_age_seconds, 1, 86400) || (value.error !== null && !failure(value.error)) ||
      !Array.isArray(advertisedLimitations) || advertisedLimitations.length !== limitations.length ||
      !limitations.every((limit, index) => advertisedLimitations[index] === limit) ||
      !Array.isArray(value.eligibility) || value.eligibility.length > maxRecords ||
      !Array.isArray(value.namespaces) || value.namespaces.length > maxNamespaces) malformed();

  const evaluatedAt = marketUniverseTimestamp(value.evaluated_at);
  const budget = BigInt(value.max_age_seconds) * 1_000_000n;
  const observations = new Map<string, unknown>();
  if (value.inventory !== null) checkResult(value.inventory, false);
  let previousDex: string | undefined;
  for (const namespace of value.namespaces) {
    checkResult(namespace, true);
    const { dex } = namespace;
    if ((dex !== '' && !namespacePart(dex, 32)) ||
        (previousDex === undefined ? dex !== '' : dex <= previousDex)) malformed();
    if (namespace.status === 'REFRESHED') observations.set(dex, namespace.observed_at);
    previousDex = dex;
  }

  const complete = value.availability === 'AVAILABLE' || value.availability === 'STALE';
  if (value.namespaces.length > 0 && value.inventory?.status !== 'REFRESHED') malformed();
  if (complete && (value.error !== null || value.namespaces.length === 0 ||
      observations.size !== value.namespaces.length)) malformed();
  if (value.availability === 'PARTIAL' && (value.error !== null || !observations.has('') ||
      observations.size === value.namespaces.length)) malformed();
  if (value.availability === 'DISABLED' && (value.error !== 'DISABLED' || value.inventory !== null ||
      value.catalog !== null)) malformed();
  if (value.availability === 'UNAVAILABLE' && value.error === null && value.inventory?.status !== 'FAILED' &&
      (value.namespaces.length === 0 || observations.size === value.namespaces.length)) malformed();

  if (value.catalog === null) {
    if (complete || value.catalog_fingerprint !== null || value.eligibility.length !== 0) malformed();
    return value as unknown as MarketUniverseResponse;
  }

  if (!versioned(value.catalog) || !readOnly(value.catalog) || !digest(value.catalog_fingerprint) ||
      !Array.isArray(value.catalog.records) || value.catalog.records.length === 0 ||
      value.catalog.records.length !== value.eligibility.length) malformed();

  const indices = new Map<string, Set<number>>();
  let previousKey = '';
  for (const [position, row] of value.catalog.records.entries()) {
    const metadata = checkedOfficialMarketMetadata(row, value.network);
    const { identity } = metadata;
    const key = marketUniverseKey(identity);
    const { dex } = identity;
    if (key <= previousKey ||
        metadata.metadata_status !== (value.availability === 'AVAILABLE' ? 'EXCHANGE_VERIFIED' : 'STALE')) malformed();
    previousKey = key;

    const dexIndices = indices.get(dex) ?? new Set<number>();
    if (dexIndices.has(metadata.universe_index) ||
        (complete && observations.get(dex) !== metadata.observed_at)) malformed();
    dexIndices.add(metadata.universe_index);
    indices.set(dex, dexIndices);

    const age = evaluatedAt - marketUniverseTimestamp(metadata.observed_at);
    if (value.availability === 'AVAILABLE' && (age < 0n || age > budget)) malformed();
    const reason = !metadata.listed ? 'NOT_LISTED' : age < 0n ? 'FUTURE_TIMESTAMP' :
      metadata.metadata_status === 'STALE' || age > budget ? 'STALE_METADATA' : 'DISCOVERABLE';
    const decision: unknown = value.eligibility[position];
    if (!versioned(decision) || !hasNoTradeAuthority(decision) || !digest(decision.metadata_fingerprint) ||
        marketUniverseKey(checkedMarketUniverseIdentity(decision.identity, value.network)) !== key ||
        decision.evaluated_at !== value.evaluated_at || decision.reason !== reason ||
        decision.discovery_eligible !== (reason === 'DISCOVERABLE')) malformed();
  }
  if (!indices.has('') || (complete && indices.size !== observations.size)) malformed();
  for (const dexIndices of indices.values()) {
    // Each namespace contains every original ordinal, including delisted rows.
    for (let index = 0; index < dexIndices.size; index++) if (!dexIndices.has(index)) malformed();
  }
  return value as unknown as MarketUniverseResponse;
}

export const scopedMarketPageByteLimit = 1_048_576;
const scopedVersion = 'phase2001-v1';
const scopedStatuses: readonly string[] = ['AVAILABLE', 'PARTIAL', 'UNAVAILABLE', 'RESTART_REQUIRED'];
const generationId = (x: unknown) => typeof x === 'string' && /^[a-f0-9]{32}$/.test(x);
const evidenceCode = (x: unknown) => typeof x === 'string' && /^[A-Z][A-Z0-9_]{0,47}$/.test(x);
const count = (x: unknown): x is number => integer(x, 0, 8192);
const retainedCount = (x: unknown): x is number => integer(x, 0, 12_288);
const cursorToken = (x: unknown) => typeof x === 'string' && x.length > 0 && x.length <= 512 && !/[^A-Za-z0-9_-]/.test(x);
const tradingStates: readonly string[] = ['UNKNOWN', 'DELISTED', 'HALTED', 'PAUSED'];
type PageScope = Omit<ScopedMarketPageRequest, 'dex'> & { dex?: string };

function checkedGeneration(value: unknown, network: MarketUniverseNetwork): ScopedMarketGeneration {
  if (!object(value) || value.schema_version !== scopedVersion || value.network !== network ||
      !generationId(value.generation_id) ||
      (value.source_fingerprint !== null && !digest(value.source_fingerprint)) ||
      (value.inventory_fingerprint != null && !digest(value.inventory_fingerprint)) ||
      typeof value.inventory_complete !== 'boolean' || typeof value.records_complete !== 'boolean' ||
      (value.inventory_generation_id !== null && !generationId(value.inventory_generation_id))) malformed();
  const created = marketUniverseTimestamp(value.created_at);
  if (marketUniverseTimestamp(value.expires_at) <= created ||
      (value.observed_at != null && marketUniverseTimestamp(value.observed_at) > created)) malformed();
  return value as unknown as ScopedMarketGeneration;
}

function checkedScopedPage(value: unknown, expected: PageScope): ScopedMarketPage<unknown> {
  if (!object(value) || value.schema_version !== scopedVersion || !hasNoTradeAuthority(value) ||
      (value.network !== 'MAINNET' && value.network !== 'TESTNET') ||
      (expected.network !== undefined && value.network !== expected.network) ||
      typeof value.status !== 'string' || !scopedStatuses.includes(value.status) ||
      !Array.isArray(value.records) || value.records.length > expected.pageSize ||
      (value.next_cursor !== null && (!cursorToken(value.next_cursor) || value.records.length !== expected.pageSize)) ||
      !retainedCount(value.qualified_count) ||
      (value.total_count !== null && (!count(value.total_count) || value.total_count < value.records.length ||
        value.total_count < value.qualified_count)) ||
      (value.retained_count != null && (!retainedCount(value.retained_count) || value.retained_count < value.qualified_count ||
        (value.total_count !== null && value.retained_count !== value.total_count))) ||
      (value.match_count != null && (!retainedCount(value.match_count) || value.match_count < value.records.length ||
        (retainedCount(value.retained_count) && value.match_count > value.retained_count))) ||
      typeof value.page_complete !== 'boolean' || (value.error !== null && !evidenceCode(value.error))) malformed();
  if (value.generation === null) {
    if (value.status === 'AVAILABLE' || value.records.length > 0 || value.next_cursor !== null) malformed();
  } else {
    const generation = checkedGeneration(value.generation, value.network);
    if ((generation.source_fingerprint === null && value.records.length > 0) ||
        (generation.records_complete !== (value.total_count !== null)) ||
        (expected.expectedGenerationId && generation.generation_id !== expected.expectedGenerationId)) malformed();
    if (expected.coverage) {
      if (generation.scope !== 'RETAINED_MARKETS' || generation.dex !== null || generation.records_complete ||
          generation.namespace_metadata_complete !== null ||
          (expected.inventoryGenerationId && generation.inventory_generation_id !== expected.inventoryGenerationId)) malformed();
    } else if (expected.dex === undefined) {
      if (generation.scope !== 'NAMESPACE_INVENTORY' || generation.dex !== null ||
          generation.inventory_generation_id !== generation.generation_id ||
          generation.namespace_metadata_complete !== null) malformed();
    } else if (generation.scope !== 'NAMESPACE_METADATA' || generation.dex !== expected.dex ||
        typeof generation.namespace_metadata_complete !== 'boolean' ||
        (expected.inventoryGenerationId && generation.inventory_generation_id !== expected.inventoryGenerationId)) malformed();
  }
  if ((value.status === 'UNAVAILABLE' || value.status === 'RESTART_REQUIRED') &&
      (value.records.length > 0 || value.next_cursor !== null || value.page_complete)) malformed();
  return value as unknown as ScopedMarketPage<unknown>;
}

export function checkedMarketNamespacePage(value: unknown, expected: DiscoveryPageRequest):
  ScopedMarketPage<MarketNamespace> {
  const page = checkedScopedPage(value, expected);
  const search = expected.search?.trim().toLowerCase();
  let previousDex: string | undefined;
  for (const row of page.records) {
    if (!object(row) || (row.dex !== '' && !namespacePart(row.dex, 32)) ||
        !count(row.provider_index) || (row.dex === '' ? row.provider_index !== 0 : row.provider_index === 0) ||
        row.instrument_type !== (row.dex ? 'HIP3_PERP' : 'CORE_PERP') ||
        (row.status !== 'AWAITING_QUALIFICATION' && row.status !== 'CONFLICT') ||
        (search && !(row.dex || 'core').toLowerCase().includes(search)) ||
        (previousDex !== undefined && row.dex <= previousDex)) malformed();
    previousDex = row.dex;
  }
  return page as ScopedMarketPage<MarketNamespace>;
}

export function checkedScopedMarketPage(value: unknown, expected: ScopedMarketPageRequest): ScopedMarketPage<ScopedMarketRecord> {
  const page = checkedScopedPage(value, expected);
  const scopes = new Map<string, ScopedMarketGeneration>();
  if (expected.coverage) {
    const searched = page.searched_scopes;
    if (page.generation && !Array.isArray(searched)) malformed();
    if (searched !== undefined) {
      if (!Array.isArray(searched) || searched.length > 16 || (!page.generation && searched.length)) malformed();
      for (const value of searched) {
        const generation = checkedGeneration(value, page.network);
        if (generation.scope !== 'NAMESPACE_METADATA' || generation.namespace_metadata_complete !== true ||
            !generation.source_fingerprint || generation.dex === null ||
            (generation.dex !== '' && !namespacePart(generation.dex, 32)) || scopes.has(generation.dex) ||
            generation.inventory_generation_id !== page.generation!.inventory_generation_id ||
            marketUniverseTimestamp(generation.expires_at) < marketUniverseTimestamp(page.generation!.expires_at)) malformed();
        scopes.set(generation.dex, generation);
      }
    }
  }
  let previousKey = '';
  let previousSort: number | undefined;
  const indices = new Set<string>();
  const keys = new Set<string>();
  const direction = expected.direction === 'DESC' ? -1 : 1;
  const sort = expected.sort === 'ASSET_INDEX' ? 'universe_index' : expected.sort === 'SIZE_DECIMALS' ? 'sz_decimals' : undefined;
  for (const row of page.records) {
    if (!object(row) || !digest(row.metadata_fingerprint) ||
        typeof row.trading_state !== 'string' || !tradingStates.includes(row.trading_state) ||
        !Array.isArray(row.changes) || row.changes.length > 16 || !row.changes.every(evidenceCode) ||
        (row.research_payoff !== undefined && row.research_payoff !== 'LINEAR_HYPOTHETICAL' &&
          row.research_payoff !== 'UNSUPPORTED')) malformed();
    if (row.financial !== undefined) checkedScopedFinancialMetadata(row.financial);
    const metadata = checkedOfficialMarketMetadata(row.metadata, page.network);
    const observed = marketUniverseTimestamp(metadata.observed_at);
    const key = marketUniverseKey(metadata.identity);
    const index = `${metadata.identity.dex}:${metadata.universe_index}`;
    const generation = expected.coverage ? scopes.get(metadata.identity.dex) : page.generation;
    if (!generation || generation.dex !== metadata.identity.dex ||
        (generation.observed_at && marketUniverseTimestamp(generation.observed_at) !== observed) ||
        keys.has(key) || indices.has(index) || (expected.exactIdentity && key !== expected.exactIdentity)) malformed();
    if (sort) {
      const current = metadata[sort];
      if (previousSort !== undefined && ((current - previousSort) * direction < 0 ||
          (current === previousSort && key <= previousKey))) malformed();
      previousSort = current;
    } else if (previousKey && (direction === 1 ? key <= previousKey : key >= previousKey)) malformed();
    previousKey = key;
    keys.add(key);
    indices.add(index);
  }
  return page as ScopedMarketPage<ScopedMarketRecord>;
}

export function marketUniverseHttpStatus(value: MarketUniverseResponse): number {
  if (value.availability === 'AVAILABLE' || value.availability === 'PARTIAL' || value.availability === 'STALE') return 200;
  const codes = [value.error, value.inventory?.error, ...value.namespaces.map(namespace => namespace.error)];
  return codes.includes('RATE_LIMITED') ? 429 : codes.includes('TIMEOUT') ? 504 : 503;
}

export function marketCatalogDeadline(catalog: MarketUniverseResponse | undefined): number {
  if (catalog?.availability !== 'AVAILABLE' || !catalog.catalog) return 0;
  return catalog.catalog.records.reduce((oldest, record) =>
    Math.min(oldest, Date.parse(record.observed_at) + catalog.max_age_seconds * 1000), Infinity);
}

export function marketResearchAvailability(
  catalog: MarketUniverseResponse,
  index: number,
  current: boolean,
): 'check-required' | 'unsupported' | 'unavailable' {
  const record = catalog.catalog?.records[index];
  const decision = catalog.eligibility[index];
  if (!record || !decision || !record.listed) return 'unsupported';
  return current && decision.discovery_eligible ? 'check-required' : 'unavailable';
}

export interface LegacyMarketResearchHandoff {
  key: string;
  catalogFingerprint: string;
  metadataFingerprint: string;
}

export interface ScopedMarketResearchHandoff {
  key: string;
  selection: ScopedObservationSelection;
  observation?: ScopedObservationResponse['results'][number];
}

export type MarketResearchHandoff = LegacyMarketResearchHandoff | ScopedMarketResearchHandoff;

export function matchesMarketResearchHandoff(
  catalog: MarketUniverseResponse | undefined, handoff: LegacyMarketResearchHandoff, now = Date.now(),
): boolean {
  if (!catalog || catalog.catalog_fingerprint !== handoff.catalogFingerprint ||
      now >= marketCatalogDeadline(catalog)) return false;
  const index = catalog.catalog?.records.findIndex(record => marketUniverseKey(record.identity) === handoff.key) ?? -1;
  return marketResearchAvailability(catalog, index, true) === 'check-required' &&
    catalog.eligibility[index].metadata_fingerprint === handoff.metadataFingerprint;
}

import { compareDecimal } from './format';
import type { MarketCapabilityEvidence, MarketUniverseError, MarketUniverseIdentity, MarketUniverseNetwork,
  ScopedObservationSelection } from '../types/marketUniverse';
import { checkedMarketUniverseIdentity, marketUniverseKey, marketUniverseTimestamp } from './marketUniverse';
import { checkedFinancialObservation } from './marketRisk';
import { researchFingerprint } from './researchFingerprint';

export const marketSummariesByteLimit = 32_768;
export const publicHourlyFundingCap = '0.005';
export const marketSummaryRefreshMs = 20_000;
export const marketSummaryLifetimeMs = 30_000;
export const scopedObservationCohortSize = 12;
const source = 'HYPERLIQUID_INFO_META_AND_ASSET_CTXS';
const statuses = ['CURRENT', 'STALE', 'UNAVAILABLE', 'UNSUPPORTED', 'ERROR'] as const;
const failures = [
  'DISABLED', 'CLOSED', 'TIMEOUT', 'RATE_LIMITED', 'FORBIDDEN', 'UPSTREAM_ERROR',
  'NETWORK_ERROR', 'SDK_UNAVAILABLE', 'CLEANUP_ERROR', 'MISSING_METADATA', 'INVALID_DATA',
  'NETWORK_MISMATCH', 'NAMESPACE_CONFLICT', 'UNSUPPORTED_METADATA', 'RESPONSE_TOO_LARGE',
  'CATALOG_CAPACITY', 'CAPACITY', 'CATALOG_CHANGED', 'QUOTE_UNIT_MISMATCH',
] as const;
const metrics = {
  mark_price: 'positive',
  oracle_price: 'positive',
  previous_day_price: 'positive',
  funding_rate: 'funding',
  day_notional_volume: 'nonnegative',
  open_interest_base: 'nonnegative',
  mark_change_vs_previous_day_percent: 'signed',
} as const;

export interface MarketSummarySelector {
  key: string;
  metadataFingerprint: string;
  universeIndex: number;
  listed: boolean;
}

export interface MarketSummaryScope {
  network: MarketUniverseNetwork;
  catalogFingerprint: string;
  markets: readonly MarketSummarySelector[];
}

interface ReadOnly {
  read_only: true;
  execution_eligible: false;
  authority: 'NONE';
}

export type MarketSummary = ReadOnly & Record<keyof typeof metrics, string | null> & {
  identity: MarketUniverseIdentity;
  universe_index: number;
  metadata_fingerprint: string;
  status: typeof statuses[number];
  error: MarketUniverseError | 'CAPACITY' | 'CATALOG_CHANGED' | 'QUOTE_UNIT_MISMATCH' | null;
  funding_interval_seconds: 3600;
  price_unit: 'PROVIDER_QUOTE_PER_BASE';
  notional_unit: 'PROVIDER_NOTIONAL_QUOTE';
  open_interest_unit: 'BASE';
  funding_unit: 'RATE_PER_INTERVAL';
  observed_at: string | null;
  valid_until: string | null;
  provider_event_at: null;
  observation_clock: 'LOCAL_RECEIPT';
  source: typeof source;
  observation_fingerprint: string | null;
  limitations: string[];
};

export interface MarketSummaryResponse extends ReadOnly {
  schema_version: 'phase186h-v1';
  network: MarketUniverseNetwork;
  catalog_fingerprint: string;
  evaluated_at: string;
  valid_until: string;
  results: MarketSummary[];
}

const digest = (value: unknown) => typeof value === 'string' && value.length === 64 && !/[^a-f0-9]/.test(value);
const object = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);
const readOnly = (value: Record<string, unknown>) =>
  value.read_only === true && value.authority === 'NONE' && value.execution_eligible === false;
const includes = (values: readonly string[], value: unknown) =>
  typeof value === 'string' && values.includes(value);
const metricValue = (value: unknown, rule: typeof metrics[keyof typeof metrics], precision = 60) => {
  if (typeof value !== 'string' || value.length > precision + 33 || !/^-?\d+(?:\.\d+)?$/.test(value) ||
      /[^0-9.\-]/.test(value) || (value.split('.')[1]?.length ?? 0) > precision) return false;
  const maximum = rule === 'funding' ? publicHourlyFundingCap : '1' + '0'.repeat(30);
  const absolute = value.replace(/^-/, '');
  const sign = compareDecimal(value, '0');
  return compareDecimal(absolute, maximum) <= 0 && (rule !== 'positive' || sign > 0) &&
    (rule !== 'nonnegative' || sign >= 0);
};

function malformed(): never {
  throw new Error('Invalid market observations. Refresh discovery and try again.');
}

export async function checkedMarketSummaries(value: unknown, expected: MarketSummaryScope): Promise<MarketSummaryResponse> {
  if (!object(value) || !readOnly(value) || value.schema_version !== 'phase186h-v1' ||
      value.network !== expected.network || value.catalog_fingerprint !== expected.catalogFingerprint ||
      !digest(value.catalog_fingerprint) || !Array.isArray(value.results) ||
      value.results.length !== expected.markets.length || value.results.length > 13) malformed();

  const evaluated = marketUniverseTimestamp(value.evaluated_at);
  const deadline = marketUniverseTimestamp(value.valid_until);
  if (deadline <= evaluated) malformed();
  await Promise.all(value.results.map(async (row: unknown, index: number) => {
    const target = expected.markets[index];
    if (!object(row) || !readOnly(row) || !includes(statuses, row.status) ||
        (row.error !== null && !includes(failures, row.error)) ||
        marketUniverseKey(checkedMarketUniverseIdentity(row.identity, expected.network)) !== target.key ||
        row.universe_index !== target.universeIndex || !digest(row.metadata_fingerprint) ||
        row.metadata_fingerprint !== target.metadataFingerprint || row.source !== source ||
        row.funding_interval_seconds !== 3600 || row.observation_clock !== 'LOCAL_RECEIPT' ||
        row.provider_event_at !== null || row.price_unit !== 'PROVIDER_QUOTE_PER_BASE' ||
        row.notional_unit !== 'PROVIDER_NOTIONAL_QUOTE' || row.open_interest_unit !== 'BASE' ||
        row.funding_unit !== 'RATE_PER_INTERVAL' ||
        !Array.isArray(row.limitations) || row.limitations.length > 8 ||
        !row.limitations.every(item => typeof item === 'string' && /^[\w:]{1,64}$/.test(item))) malformed();

    const current = row.status === 'CURRENT';
    const hasValues = Object.entries(metrics).some(([key]) => row[key] !== null);
    if (current !== hasValues || (current && !target.listed) ||
        (row.status === 'UNSUPPORTED') !== !target.listed ||
        (row.status === 'ERROR' && row.error === null) ||
        Object.entries(metrics).some(([key, rule]) => row[key] !== null && !metricValue(row[key], rule)) ||
        (row.mark_change_vs_previous_day_percent !== null &&
          (row.mark_price === null || row.previous_day_price === null))) malformed();
    if ((row.observed_at === null) !== (row.valid_until === null)) malformed();
    if (row.observed_at !== null) {
      const observed = marketUniverseTimestamp(row.observed_at);
      const expiry = marketUniverseTimestamp(row.valid_until);
      if (expiry > deadline || (expiry <= observed && row.status !== 'STALE') || expiry - observed > BigInt(marketSummaryLifetimeMs) * 1000n ||
          (row.status !== 'STALE' && (observed > evaluated || expiry <= evaluated))) malformed();
    }
    const { observation_fingerprint: fingerprint, ...capture } = row;
    if (current && (row.observed_at === null || row.error !== null || !digest(fingerprint))) malformed();
    if (fingerprint !== null && (row.observed_at === null || row.error !== null || !digest(fingerprint) ||
        await researchFingerprint({ catalog_fingerprint: value.catalog_fingerprint, ...capture }) !== fingerprint)) malformed();
  }));
  return value as unknown as MarketSummaryResponse;
}

const scopedVersion = 'phase2023-v1';
const fieldQualities = [...statuses, 'INVALID'] as const;
const decisionKeys = ['DISCOVERED', 'OBSERVED', 'PAPER_ELIGIBLE', 'OPERATIONAL_ELIGIBLE', 'VENUE_ACCEPTED'] as const;
const bookMetrics = {
  best_bid: 'positive', best_ask: 'positive', bid_size: 'positive', ask_size: 'positive', midpoint: 'positive',
  spread: 'nonnegative', spread_bps: 'nonnegative',
} as const;
// The spread ratio combines the 120-significant-digit calculation with the bounded provider price scale.
const bookMetricPrecision: Record<string, number> = { spread_bps: 210, midpoint: 61 };
const code = (value: unknown) => typeof value === 'string' && /^[A-Z][A-Z0-9_]{0,63}$/.test(value);
const limitations = (value: unknown) => Array.isArray(value) && value.length <= 12 && value.every(code);

type ScopedContext = MarketSummary & { field_quality: Record<keyof typeof metrics, typeof fieldQualities[number]> };
type ScopedBook = ReadOnly & Record<keyof typeof bookMetrics, string | null> & {
  status: typeof fieldQualities[number];
  field_status: Record<keyof typeof bookMetrics, typeof fieldQualities[number]>;
  reason: string;
  source: string;
  observed_at: string | null;
  provider_event_at: string | null;
  valid_until: string | null;
  observation_fingerprint: string | null;
  limitations: string[];
};
export interface ScopedObservationResponse extends ReadOnly {
  schema_version: typeof scopedVersion;
  network: MarketUniverseNetwork;
  evaluated_at: string;
  results: ScopedObservationResult[];
}

export interface ScopedObservationResult {
  capability: MarketCapabilityEvidence;
  context: ScopedContext | null;
  book: ScopedBook | null;
}

export function checkedScopedObservations(value: unknown, selection: ScopedObservationSelection) {
  return checkScopedObservations(value, [selection], true);
}

export function checkedScopedObservationCohort(value: unknown, selections: readonly ScopedObservationSelection[]) {
  return checkScopedObservations(value, selections, false);
}

async function checkScopedObservations(value: unknown, selections: readonly ScopedObservationSelection[],
  allowBook: boolean): Promise<ScopedObservationResponse> {
  if (!selections.length || selections.length > scopedObservationCohortSize) malformed();
  const network = selections[0].metadata.identity.network;
  if (!object(value) || !readOnly(value) || value.schema_version !== scopedVersion || value.network !== network ||
      !Array.isArray(value.results) || value.results.length !== selections.length) malformed();
  const { results, evaluated_at: evaluatedAt } = value;
  const evaluated = marketUniverseTimestamp(value.evaluated_at);
  await Promise.all(selections.map((target, index) =>
    checkScopedResult(results[index], target, network, evaluatedAt, evaluated, allowBook)));
  return value as unknown as ScopedObservationResponse;
}

async function checkScopedResult(result: unknown, selection: ScopedObservationSelection,
  network: MarketUniverseNetwork, evaluatedAt: unknown, evaluated: bigint, allowBook: boolean) {
  const { generation, metadata, metadataFingerprint } = selection;
  const generationBinding = {
    version: scopedVersion, generation_id: generation.generation_id, source_fingerprint: generation.source_fingerprint,
  };
  const identityKey = marketUniverseKey(metadata.identity);
  const deadline = marketUniverseTimestamp(generation.expires_at);
  if (metadata.identity.network !== network || !object(result) ||
      evaluated < marketUniverseTimestamp(generation.created_at) || evaluated >= deadline) malformed();

  const { capability, context, book } = result;
  const bound = (row: Record<string, unknown>) =>
    marketUniverseKey(checkedMarketUniverseIdentity(row.identity, network)) === identityKey &&
    row.universe_index === metadata.universe_index && row.metadata_fingerprint === metadataFingerprint;
  if (!object(capability) || capability.schema_version !== scopedVersion || !bound(capability) ||
      capability.source_coin !== metadata.source_coin || capability.generation_id !== generation.generation_id ||
      !digest(capability.source_fingerprint) || capability.source_fingerprint !== generation.source_fingerprint ||
      capability.metadata_observed_at !== metadata.observed_at || capability.evaluated_at !== evaluatedAt ||
      marketUniverseTimestamp(capability.valid_until) !== deadline || !object(capability.decisions) ||
      (capability.financial_valid_until !== null && marketUniverseTimestamp(capability.financial_valid_until) > deadline) ||
      !object(capability.readiness) || !limitations(capability.limitations)) malformed();
  if (capability.financial_source != null) checkedFinancialObservation(capability.financial_source, metadata, metadataFingerprint);
  for (const key of decisionKeys) {
    const decision = capability.decisions[key];
    if (!object(decision) || !includes(['AVAILABLE', 'UNAVAILABLE', 'STALE', 'RESTRICTED', 'ELIGIBLE'], decision.status) ||
        !code(decision.reason) || decision.evaluated_at !== evaluatedAt ||
        (decision.evidence !== undefined && (!Array.isArray(decision.evidence) ||
          decision.evidence.length > 8 || !decision.evidence.every(digest))) ||
        (decision.valid_until !== null && marketUniverseTimestamp(decision.valid_until) > deadline) ||
        (key === 'PAPER_ELIGIBLE' && decision.status === 'ELIGIBLE') ||
        ((key === 'OPERATIONAL_ELIGIBLE' || key === 'VENUE_ACCEPTED') && decision.status !== 'RESTRICTED')) malformed();
  }
  const readiness = capability.readiness;
  if (!['metadata', 'listing', 'trading_state', 'price', 'funding', 'precision', 'reference_units', 'collateral',
      'margin', 'scenario', 'paper_admission'].every(key => code(readiness[key])) ||
      !code(readiness.operating_mode) ||
      readiness.execution_authorization !== 'RESTRICTED' ||
      (readiness.collateral_token_index !== null && (!Number.isSafeInteger(readiness.collateral_token_index) ||
        (readiness.collateral_token_index as number) < 0)) || !object(readiness.curves) ||
      !includes(['SCENARIO_REQUIRED', 'BLOCKED', 'FEASIBLE'], readiness.curves.CONSTANT_PRODUCT) ||
      !includes(['SCENARIO_REQUIRED', 'BLOCKED', 'FEASIBLE'], readiness.curves.CONCENTRATED)) malformed();

  const checkClock = (row: Record<string, unknown>, hasCurrentFields: boolean) => {
    if (row.observed_at === null) {
      if (row.valid_until !== null || hasCurrentFields) malformed();
      return;
    }
    const observed = marketUniverseTimestamp(row.observed_at);
    if (row.valid_until === null && !hasCurrentFields) return;
    const expiry = marketUniverseTimestamp(row.valid_until);
    if (expiry > deadline || expiry - observed > BigInt(marketSummaryLifetimeMs) * 1000n ||
        (hasCurrentFields && (observed > evaluated || expiry <= evaluated))) malformed();
  };
  if (context !== null) {
    if (!object(context) || !readOnly(context) || !bound(context) || !includes(fieldQualities, context.status) ||
        !object(context.field_quality) || context.source !== source || context.observation_clock !== 'LOCAL_RECEIPT' ||
        context.price_unit !== 'PROVIDER_QUOTE_PER_BASE' || context.notional_unit !== 'PROVIDER_NOTIONAL_QUOTE' ||
        context.open_interest_unit !== 'BASE' || context.funding_unit !== 'RATE_PER_INTERVAL' ||
        context.funding_interval_seconds !== 3600 || context.provider_event_at !== null) malformed();
    for (const [key, rule] of Object.entries(metrics)) {
      const quality = context.field_quality[key];
      if (!includes(fieldQualities, quality) || (quality === 'CURRENT' && context.status !== 'CURRENT') ||
          (quality === 'CURRENT' ? !metricValue(context[key], rule) : context[key] !== null)) malformed();
    }
    if (context.status === 'CURRENT' && (!digest(context.observation_fingerprint) || !metadata.listed)) malformed();
    if (context.field_quality.funding_interval_seconds !== context.field_quality.funding_rate) malformed();
    checkClock(context, context.status === 'CURRENT');
    const { observation_fingerprint: fingerprint, ...capture } = context;
    if (fingerprint !== null && (!digest(fingerprint) ||
        await researchFingerprint({ ...capture, ...generationBinding }) !== fingerprint)) malformed();
  }
  if (book !== null) {
    if (!allowBook || !object(book) || !readOnly(book) || !includes(fieldQualities, book.status) || !code(book.reason) ||
        book.source !== 'HYPERLIQUID_INFO_L2_BOOK' || book.price_unit !== 'PROVIDER_QUOTE_PER_BASE' || book.size_unit !== 'BASE' ||
        !object(book.field_status) || !Array.isArray(book.limitations) || book.limitations.length > 8 ||
        !book.limitations.every(item => typeof item === 'string' && item.length <= 160)) malformed();
    for (const [key, rule] of Object.entries(bookMetrics)) {
      const quality = book.field_status[key];
      if (!includes(fieldQualities, quality) || (quality === 'CURRENT' ?
          !metricValue(book[key], rule, bookMetricPrecision[key]) : book[key] !== null)) malformed();
    }
    const currentFields = Object.keys(bookMetrics).filter(key => book[key] !== null).length;
    if ((book.status === 'CURRENT') !== (currentFields === Object.keys(bookMetrics).length) ||
        (currentFields > 0 && (!digest(book.observation_fingerprint) || book.provider_event_at === null || !metadata.listed))) malformed();
    if (book.provider_event_at !== null) {
      const event = marketUniverseTimestamp(book.provider_event_at);
      if (event > marketUniverseTimestamp(book.observed_at) ||
          marketUniverseTimestamp(book.valid_until) - event > 10_000_000n) malformed();
    }
    checkClock(book, currentFields > 0);
    const { observation_fingerprint: fingerprint, ...capture } = book;
    if (fingerprint !== null) {
      const sourceFingerprint = await researchFingerprint({ ...capture, identity: metadata.identity });
      if (!digest(fingerprint) || await researchFingerprint({
        ...generationBinding, metadata_fingerprint: metadataFingerprint, book: sourceFingerprint,
      }) !== fingerprint) malformed();
    }
  }
}

export const scopedFinancialSorts = {
  mark_price: 'Mark price', funding_rate: 'Hourly funding',
  mark_change_vs_previous_day_percent: 'Previous-day reference movement',
  day_notional_volume: 'Reported day notional volume', open_interest_base: 'Base-unit open interest',
} as const;
export type ScopedFinancialSort = keyof typeof scopedFinancialSorts;

export function scopedFinancialValue(result: ScopedObservationResult | undefined, field: ScopedFinancialSort,
  current: (validUntil: string | null | undefined) => boolean) {
  const context = result?.context;
  return context?.field_quality[field] === 'CURRENT' && current(context.valid_until) ? context[field] : null;
}

export function compareScopedFinancial(a: ScopedObservationResult | undefined, b: ScopedObservationResult | undefined,
  field: ScopedFinancialSort, direction: 'ASC' | 'DESC', current: (validUntil: string | null | undefined) => boolean) {
  const left = scopedFinancialValue(a, field, current);
  const right = scopedFinancialValue(b, field, current);
  if (left === null || right === null) return Number(left === null) - Number(right === null);
  return compareDecimal(left, right) * (direction === 'ASC' ? 1 : -1);
}

export function observedNumber(value: string | null | undefined, unit?: '%' | 'compact'): string {
  if (value == null) return 'Unavailable';
  return Number(value).toLocaleString(undefined, unit === '%'
    ? { style: 'percent', maximumSignificantDigits: 7 }
    : { maximumSignificantDigits: 8, notation: unit === 'compact' ? 'compact' : 'standard' });
}

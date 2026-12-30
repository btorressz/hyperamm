import type { FinancialObservation, ObservedMarginPolicy } from './marketRisk';

export type MarketUniverseNetwork = 'MAINNET' | 'TESTNET';
export type MarketUniverseAvailability = 'AVAILABLE' | 'PARTIAL' | 'STALE' | 'UNAVAILABLE' | 'DISABLED';
export type MarketUniverseError =
  | 'DISABLED' | 'CLOSED' | 'TIMEOUT' | 'RATE_LIMITED' | 'FORBIDDEN' | 'UPSTREAM_ERROR'
  | 'NETWORK_ERROR' | 'SDK_UNAVAILABLE' | 'CLEANUP_ERROR' | 'MISSING_METADATA'
  | 'INVALID_DATA' | 'NETWORK_MISMATCH' | 'NAMESPACE_CONFLICT' | 'UNSUPPORTED_METADATA'
  | 'RESPONSE_TOO_LARGE' | 'CATALOG_CAPACITY';

interface Versioned {
  contract_version: 'phase180b-v2';
}

interface ReadOnlyDiscovery {
  read_only: true;
  authority: 'NONE';
  paper_research_eligible: false;
  execution_eligible: false;
}

export interface MarketUniverseIdentity extends Versioned {
  venue: 'HYPERLIQUID';
  network: MarketUniverseNetwork;
  instrument_type: 'CORE_PERP' | 'HIP3_PERP';
  dex: string;
  instrument_name: string;
}

export interface MarketUniverseMetadata extends Versioned {
  identity: MarketUniverseIdentity;
  source_coin: string;
  universe_index: number;
  sz_decimals: number;
  listed: boolean;
  metadata_status: 'EXCHANGE_VERIFIED' | 'STALE';
  metadata_source: 'OFFICIAL_SDK_CORE_META' | 'OFFICIAL_SDK_HIP3_META';
  observed_at: string;
}

export interface MarketUniverseEligibility extends Versioned, ReadOnlyDiscovery {
  identity: MarketUniverseIdentity;
  metadata_fingerprint: string;
  evaluated_at: string;
  discovery_eligible: boolean;
  reason: 'DISCOVERABLE' | 'NOT_LISTED' | 'FUTURE_TIMESTAMP' | 'STALE_METADATA';
}

export type MarketUniverseCheck = Versioned & (
  | { status: 'REFRESHED'; observed_at: string; error: null }
  | { status: 'FAILED' | 'SKIPPED'; observed_at: null; error: MarketUniverseError }
);

export interface MarketUniverseResponse extends Versioned, ReadOnlyDiscovery {
  schema_version: 'phase181-v1';
  network: MarketUniverseNetwork;
  availability: MarketUniverseAvailability;
  catalog: (Versioned & { records: MarketUniverseMetadata[]; read_only: true; authority: 'NONE' }) | null;
  catalog_fingerprint: string | null;
  eligibility: MarketUniverseEligibility[];
  evaluated_at: string;
  max_age_seconds: number;
  inventory: MarketUniverseCheck | null;
  namespaces: (MarketUniverseCheck & { dex: string })[];
  error: MarketUniverseError | null;
  limitations: ['METADATA_ONLY', 'NO_PAPER_RESEARCH', 'NO_EXECUTION'];
}

export type ScopedDiscoveryStatus = 'AVAILABLE' | 'PARTIAL' | 'UNAVAILABLE' | 'RESTART_REQUIRED';

export interface ScopedMarketGeneration {
  schema_version: 'phase2001-v1';
  generation_id: string;
  inventory_generation_id: string | null;
  inventory_fingerprint?: string | null;
  network: MarketUniverseNetwork;
  scope: 'NAMESPACE_INVENTORY' | 'NAMESPACE_METADATA' | 'RETAINED_MARKETS';
  dex: string | null;
  created_at: string;
  expires_at: string;
  observed_at?: string | null;
  source_fingerprint: string | null;
  inventory_complete: boolean;
  namespace_metadata_complete: boolean | null;
  records_complete: boolean;
}

export interface ScopedMarketPage<Row> extends ReadOnlyDiscovery {
  schema_version: 'phase2001-v1';
  status: ScopedDiscoveryStatus;
  network: MarketUniverseNetwork;
  generation: ScopedMarketGeneration | null;
  records: Row[];
  next_cursor: string | null;
  total_count: number | null;
  retained_count?: number | null;
  match_count?: number | null;
  qualified_count: number;
  page_complete: boolean;
  error: string | null;
  searched_scopes?: ScopedMarketGeneration[];
}

export interface MarketNamespace {
  dex: string;
  provider_index: number;
  status: 'AWAITING_QUALIFICATION' | 'CONFLICT';
  instrument_type: MarketUniverseIdentity['instrument_type'];
}

export interface ScopedMarketRecord {
  metadata: MarketUniverseMetadata;
  metadata_fingerprint: string;
  trading_state: 'UNKNOWN' | 'DELISTED' | 'HALTED' | 'PAUSED';
  changes: string[];
  research_payoff?: 'LINEAR_HYPOTHETICAL' | 'UNSUPPORTED';
  financial?: {
    collateral_token_index: number | null;
    collateral_status: 'UNRESOLVED' | 'UNAVAILABLE' | 'UNSUPPORTED';
    margin: ObservedMarginPolicy;
    margin_status: 'SOURCE_OBSERVED' | 'UNAVAILABLE' | 'UNSUPPORTED';
  };
}

export interface DiscoveryPageRequest {
  pageSize: number;
  network?: MarketUniverseNetwork;
  cursor?: string;
  expectedGenerationId?: string;
  search?: string;
}

export interface ScopedMarketQuery {
  search?: string;
  exactIdentity?: string;
  instrumentType?: MarketUniverseIdentity['instrument_type'];
  listing?: 'LISTED' | 'DELISTED';
  metadataStatus?: 'CURRENT' | 'UNAVAILABLE';
  tradingState?: ScopedMarketRecord['trading_state'] | 'RESTRICTED';
  researchPayoff?: NonNullable<ScopedMarketRecord['research_payoff']>;
  lifecycle?: 'CHANGED' | 'NEWLY_LISTED' | 'DELISTED' | 'ASSET_INDEX_CHANGED' | 'PRECISION_CHANGED' |
    'COLLATERAL_CHANGED' | 'MARGIN_CHANGED' | 'HALTED' | 'PAUSED' | 'TRADING_STATE_CHANGED';
  sort?: 'CANONICAL' | 'ASSET_INDEX' | 'SIZE_DECIMALS';
  direction?: 'ASC' | 'DESC';
}

export interface ScopedMarketPageRequest extends DiscoveryPageRequest, ScopedMarketQuery {
  dex: string;
  inventoryGenerationId?: string;
  coverage?: 'RETAINED';
}

export interface ScopedObservationSelection {
  generation: ScopedMarketGeneration;
  metadata: MarketUniverseMetadata;
  metadataFingerprint: string;
}

export type MarketCapability = 'DISCOVERED' | 'OBSERVED' | 'PAPER_ELIGIBLE' | 'OPERATIONAL_ELIGIBLE' | 'VENUE_ACCEPTED';

export interface MarketCapabilityDecision {
  status: 'AVAILABLE' | 'UNAVAILABLE' | 'STALE' | 'RESTRICTED' | 'ELIGIBLE';
  reason: string;
  evaluated_at: string;
  valid_until: string | null;
  evidence?: string[];
}

export interface MarketCapabilityEvidence {
  schema_version: 'phase2023-v1';
  identity: MarketUniverseIdentity;
  source_coin: string;
  universe_index: number;
  metadata_fingerprint: string;
  generation_id: string;
  source_fingerprint: string;
  metadata_observed_at: string;
  evaluated_at: string;
  valid_until: string;
  financial_valid_until: string | null;
  financial_source?: FinancialObservation | null;
  decisions: Record<MarketCapability, MarketCapabilityDecision>;
  readiness: {
    metadata: string;
    listing: string;
    trading_state: string;
    price: string;
    funding: string;
    precision: string;
    reference_units: string;
    collateral: string;
    collateral_token_index: number | null;
    margin: string;
    curves: Record<'CONSTANT_PRODUCT' | 'CONCENTRATED', string>;
    scenario: string;
    paper_admission: string;
    operating_mode: string;
    execution_authorization: string;
  };
  limitations: string[];
}

import type { MarketCapabilityEvidence, MarketUniverseEligibility, MarketUniverseIdentity, MarketUniverseMetadata,
  ScopedMarketGeneration, ScopedMarketRecord } from './marketUniverse';
import type { FinancialObservation, FinancialSourceStatus, PaperFinancialView, PaperRiskResult, ResearchRiskModel,
  ResearchRiskSettings } from './marketRisk';
import type { AssetAmmModel, AssetAmmResearchControls, AssetAmmResearchPolicy, AssetFamily, AssetResearchClassification } from './assetAmm';

export const paperProfileVersion = 'phase182-v1';
export const scopedPaperVersion = 'phase204-v1';
export const presetVersion = 'phase205-v1';

export interface ScopedPaperSelection {
  generation_id: string;
  metadata_fingerprint: string;
}

export interface ScopedPaperEvidence {
  schema_version: typeof scopedPaperVersion;
  generation: ScopedMarketGeneration;
  record: ScopedMarketRecord;
  inventory: unknown;
  financial: FinancialObservation;
  valid_until: string;
  max_age_seconds: number;
}

export interface ScopedPaperProfile {
  evidence: ScopedPaperEvidence;
  scoped_evidence_fingerprint: string;
  capability: MarketCapabilityEvidence;
  financial: PaperFinancialView;
}

export interface ScopedPaperScenario {
  version: typeof scopedPaperVersion;
  capital_quote: string;
  movement_multiplier: string;
  book_levels_per_side: number;
  funding_rate: string;
}

export interface ScopedPresetRequest {
  profile_version: typeof paperProfileVersion;
  identity: MarketUniverseIdentity;
  scoped_selection: ScopedPaperSelection;
  family: AssetFamily;
  amm_model: AssetAmmModel;
  simulated_reference_price: string;
  minimum_order_notional: string;
  capital_quote: string;
}

export interface ScopedPreset {
  version: typeof presetVersion;
  classification: AssetResearchClassification;
  controls: AssetAmmResearchControls;
  scenario: string;
  scoped_scenario: ScopedPaperScenario;
  synthetic_top_depth_quote: string;
  economics: Required<HypotheticalEconomics>;
  assumption_description: string;
}

export interface HypotheticalEconomics {
  model: 'HYPOTHETICAL_LINEAR';
  maker_fee_bps?: string;
  taker_fee_bps?: string;
  funding_interval_seconds?: number | null;
}

export interface PaperProposal {
  profile_version: typeof paperProfileVersion;
  identity: MarketUniverseIdentity;
  simulated_reference_price: string;
  synthetic_top_depth_quote?: string;
  minimum_order_notional?: string;
  scenario: string;
  frames: number;
  trace_max_points: number;
  economics: HypotheticalEconomics;
  research_risk?: ResearchRiskSettings;
  asset_amm_policy?: AssetAmmResearchPolicy;
  scoped_selection?: ScopedPaperSelection;
  scoped_scenario?: ScopedPaperScenario;
}

export interface PaperBinding {
  catalog_fingerprint?: string | null;
  binding_version?: typeof scopedPaperVersion;
  scoped_evidence_fingerprint?: string;
  metadata_fingerprint: string;
  profile_fingerprint: string;
  configuration_fingerprint: string;
  research_risk_fingerprint?: string;
  asset_policy_fingerprint?: string;
}

export const paperEvidenceBoundary = {
  version: 'phase182g-v1',
  references: 'phase182g-v1:synthetic-scenario',
  reference_clock: 'SIMULATION_FRAME_TIME',
  order_book: 'SYNTHETIC_DEPTH',
  accounting_units: 'HYPOTHETICAL_QUOTE',
  capital_reservation: 'SIMULATED_FULL_NOTIONAL',
  fees: 'HYPOTHETICAL_MAKER_TAKER',
  funding: 'HYPOTHETICAL_SCHEDULED',
  exchange_economics: 'UNVERIFIED',
  risk_readiness: 'SINGLE_MARKET_RESEARCH_ONLY',
} as const;

export interface GeneralizedMarketProfile {
  profile_version: typeof paperProfileVersion;
  metadata: MarketUniverseMetadata;
  discovery: MarketUniverseEligibility;
  stable_key: string;
  exchange_coin: string;
  metadata_fingerprint: string;
  profile_fingerprint: string;
  simulated_reference_price: string;
  scoped_evidence_fingerprint?: string;
  synthetic_top_depth_quote: string;
  economics: Required<HypotheticalEconomics>;
  reference_source: 'USER_SUPPLIED_SYNTHETIC';
  model_compatibility: 'HYPOTHETICAL_LINEAR_ONLY';
  evidence_boundary: typeof paperEvidenceBoundary;
  paper_eligibility: 'REQUIRES_ADMISSION';
  limitations: string[];
  authority: 'NONE';
  execution_eligible: false;
}

export const paperReasons = {
  ADMITTED: 'admission',
  METADATA_UNAVAILABLE: 'metadata',
  METADATA_STALE: 'freshness',
  MARKET_DELISTED: 'listing',
  NETWORK_MISMATCH: 'network',
  IDENTITY_MISMATCH: 'identity',
  PROFILE_UNSUPPORTED: 'profile_version',
  PRICE_UNREPRESENTABLE: 'price_precision',
  SIZE_UNREPRESENTABLE: 'quantity_precision',
  SCENARIO_INFEASIBLE: 'scenario_preflight',
  FUNDING_MODEL_UNSUPPORTED: 'funding_assumptions',
  CONFIGURATION_INVALID: 'request',
  PROFILE_FINGERPRINT_MISMATCH: 'profile_fingerprint',
  METADATA_FINGERPRINT_MISMATCH: 'metadata_fingerprint',
  CATALOG_FINGERPRINT_MISMATCH: 'catalog_fingerprint',
  CONFIGURATION_FINGERPRINT_MISMATCH: 'configuration_fingerprint',
  RISK_FINGERPRINT_MISMATCH: 'research_risk_fingerprint',
  RISK_SOURCE_UNAVAILABLE: 'financial_source',
  RISK_SOURCE_STALE: 'financial_source',
  RISK_SOURCE_UNSUPPORTED: 'financial_source',
  RISK_UNIT_MISMATCH: 'risk_valuation',
  RISK_MARGIN_MODE_UNSUPPORTED: 'margin_mode',
  RISK_LEVERAGE_UNSUPPORTED: 'research_leverage',
  RISK_CAPITAL_INSUFFICIENT: 'research_capital',
  RISK_EXPOSURE_INVALID: 'research_exposure',
  ASSET_POLICY_FINGERPRINT_MISMATCH: 'asset_policy_fingerprint',
  ADVISORY_FINGERPRINT_MISMATCH: 'advisory_snapshot_fingerprint',
  ADVISORY_UNAVAILABLE: 'advisory_snapshot_fingerprint',
  ADVISORY_STALE: 'advisory_snapshot_fingerprint',
  ORDER_NOTIONAL_TOO_SMALL: 'minimum_order_notional',
  SCOPED_GENERATION_STALE: 'scoped_generation',
  SCOPED_EVIDENCE_FINGERPRINT_MISMATCH: 'scoped_evidence_fingerprint',
  MARKET_HALTED: 'trading_state',
  MARKET_PAUSED: 'trading_state',
  PRECISION_UNSUPPORTED: 'instrument_precision',
  UNSUPPORTED_INSTRUMENT_PAYOFF: 'instrument_payoff',
  SCOPED_ADVISORY_UNSUPPORTED: 'advisory_snapshot_fingerprint',
  ASSET_POLICY_REQUIRED: 'asset_amm_policy',
  PAPER_WORKER_BUSY: 'worker_capacity',
  NO_EXECUTABLE_QUOTES: 'simulation_quotes',
} as const;
export type PaperReason = keyof typeof paperReasons;

export const assetPaperReasonText: Partial<Record<PaperReason, string>> = {
  ASSET_POLICY_FINGERPRINT_MISMATCH: 'The asset research policy changed. Check eligibility again.',
  ADVISORY_FINGERPRINT_MISMATCH: 'The advisory snapshot does not match this research policy and market.',
  ADVISORY_UNAVAILABLE: 'The server has no retained advisory snapshot for this fingerprint.',
  ADVISORY_STALE: 'The advisory snapshot expired. Refresh the advisory evidence.',
  ORDER_NOTIONAL_TOO_SMALL: 'A normalized quote is below the selected minimum order notional.',
  SCOPED_GENERATION_STALE: 'The selected discovery generation expired or was retired. In Market Explorer, restart discovery and select the market again.',
  SCOPED_EVIDENCE_FINGERPRINT_MISMATCH: 'The selected research evidence changed. Prepare the selected market and check eligibility again.',
};

interface PaperDecisionEvidence {
  profile_version: typeof paperProfileVersion;
  identity: MarketUniverseIdentity | null;
  explanation: string;
  checks: string[];
  evaluated_at: string;
  scope: 'LOCAL_PAPER_ONLY';
  authority: 'NONE';
  execution_eligible: false;
  limitations: string[];
  risk_source_status?: FinancialSourceStatus;
  scoped_evidence?: ScopedPaperEvidence;
  capability?: MarketCapabilityEvidence;
}

export type PaperAdmission = PaperDecisionEvidence & (
  | { status: 'ELIGIBLE'; reason: 'ADMITTED'; binding: PaperBinding;
      profile: GeneralizedMarketProfile; valid_until: string; risk_model?: ResearchRiskModel }
  | { status: 'REJECTED' | 'UNAVAILABLE'; reason: Exclude<PaperReason, 'ADMITTED'>; binding: null;
      profile: GeneralizedMarketProfile | null; valid_until: null; risk_source?: FinancialObservation }
);

export interface GeneralizedPaperResult {
  profile_version: typeof paperProfileVersion;
  admission: PaperAdmission & { status: 'ELIGIBLE' };
  proposal: PaperProposal;
  execution_mode: 'PAPER';
  simulated: true;
  result_fingerprint: string;
  advisory_receipt?: string;
  research_risk?: PaperRiskResult;
  started_at: string;
  result: {
    engine_version: string;
    run_fingerprint: string;
    dataset_fingerprint: string;
    strategy_fingerprint: string;
    scenario: string;
    research_market: string;
    market_profile_version: typeof paperProfileVersion;
    market_profile_fingerprint: string;
    simulated: true;
    metrics: {
      frame_count: number;
      fill_count: number;
      risk_state_counts?: Partial<Record<'NORMAL' | 'WIDEN' | 'REDUCE' | 'HALT', number>>;
    };
    vault: { market: string; mode: 'PAPER'; simulated: true; net_pnl_quote: string;
        initial_equity_quote: string; equity_quote: string; reserved_capital_quote: string;
        realized_pnl_quote: string; unrealized_pnl_quote: string;
        fees_quote: string; funding_quote: string; position_base: string };
  };
}

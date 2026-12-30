import type { AssetAmmResearchControls, AssetResearchClassification } from './assetAmm';
import type { HypotheticalEconomics, ScopedPaperEvidence, ScopedPaperSelection } from './generalizedPaper';
import type { FinancialUnit, ResearchRiskSettings } from './marketRisk';
import type { MarketUniverseIdentity, MarketUniverseNetwork } from './marketUniverse';

export const generalizedPortfolioVersion = 'phase21-portfolio-research-v1';
type Versioned = { contract_version?: typeof generalizedPortfolioVersion };
type QuoteUnit = Extract<FinancialUnit, { kind: 'HYPOTHETICAL_QUOTE' }>;
type DeclaredAsset = Omit<Extract<FinancialUnit, { kind: 'EXCHANGE_ASSET' }>, 'asset_namespace'> & {
  asset_namespace: string;
};
type PortfolioUnit = QuoteUnit | DeclaredAsset;

export interface GeneralizedPortfolioLeg extends Versioned {
  identity: MarketUniverseIdentity;
  selection: ScopedPaperSelection;
  assumptions: Versioned & {
    classification: AssetResearchClassification;
    controls: AssetAmmResearchControls;
    quote_unit: QuoteUnit;
    simulated_reference_price: string;
    scenario: string;
    economics: HypotheticalEconomics;
    synthetic_top_depth_quote?: string;
    minimum_order_notional?: string;
    movement_multiplier?: string;
    book_levels_per_side?: number;
    funding_rate?: string;
    trace_max_points?: number;
    research_risk?: ResearchRiskSettings | null;
    paper_quote_per_partition_unit?: string | null;
  };
}

interface Partition {
  partition_id: string;
  capital_pool_id: string;
  network: MarketUniverseNetwork;
  dex: string;
  unit: PortfolioUnit;
  collateral_requirement: 'HYPOTHETICAL' | 'UNRESOLVED' | 'RESOLVED';
  margin_mode: 'UNKNOWN' | 'CROSS' | 'ISOLATED' | 'STRICT_ISOLATED' | 'NO_CROSS';
  initial_capital: string;
  reservation_capacity?: string | null;
}

export interface GeneralizedPortfolioDraft extends Versioned {
  portfolio_id: string;
  network: MarketUniverseNetwork;
  legs: GeneralizedPortfolioLeg[];
  clock: Versioned & { start_at?: string; frame_count: number; interval_seconds?: number; valuation_stride_frames?: number };
  partitions: Partition[];
  allocations: { partition_id: string; instrument: MarketUniverseIdentity; unit: PortfolioUnit; amount: string }[];
  reporting?: {
    reporting_unit: PortfolioUnit;
    reporting_decimals?: number;
    conversions?: { source_unit: PortfolioUnit; target_unit: PortfolioUnit;
      target_units_per_source_unit: string; valuation_at: string }[];
  } | null;
  risk_limits?: Versioned & {
    max_allocation_fraction?: string;
    max_market_exposure_fraction?: string;
    max_dex_exposure_fraction?: string;
    max_capital_utilization?: string;
    max_leg_gross_exposure?: string;
    max_portfolio_gross_exposure?: string;
    exposure_unit?: PortfolioUnit;
  } | null;
}

export interface GeneralizedPortfolioPreview {
  contract_version: typeof generalizedPortfolioVersion;
  config: GeneralizedPortfolioDraft;
  evaluated_at: string;
  valid_until: string;
  read_only: true;
  authority: 'NONE';
  scope: 'HYPOTHETICAL_PORTFOLIO_CONFIGURATION_ONLY';
  source_authenticated: false;
  execution_eligible: false;
  exchange_atomic_synchronization: false;
  binding: {
    configuration_fingerprint: string;
    preview_fingerprint: string;
    leg_configuration_fingerprints: string[];
    leg_source_fingerprints: string[];
    partition_fingerprint: string;
    allocation_fingerprint: string;
    financial_units_fingerprint: string;
    valuation_fingerprint: string;
    scenario_clock_fingerprint: string;
    risk_fingerprint: string;
  };
  legs: { identity: MarketUniverseIdentity; source: ScopedPaperEvidence; source_fingerprint: string; valid_until: string }[];
  accounting: unknown[];
  financial_bindings: unknown[];
  initial_capital: unknown;
}

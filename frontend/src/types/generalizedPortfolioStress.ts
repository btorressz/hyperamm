import type { GeneralizedPortfolioExecutionResult, GeneralizedPortfolioRunRequest } from './generalizedPortfolio';
import type { FinancialUnit } from './marketRisk';
import type { MarketUniverseIdentity } from './marketUniverse';

export const generalizedStressVersion = 'phase2134-portfolio-stress-v1';
export const generalizedStressTransformation = 'phase213-stress-transform-v1';
export const generalizedStressScenarios = {
  PRICE_GAP: 'Cross-asset price gap', CORRELATED_SELLOFF: 'Correlated hypothetical selloff',
  LEADER_TRANSMISSION: 'Hypothetical leader transmission', FUNDING_STRESS: 'Funding stress',
  ORACLE_DEGRADATION: 'Oracle divergence', REFERENCE_SESSION_MISMATCH: 'Hypothetical reference-session mismatch',
  LIQUIDITY_SHOCK: 'Liquidity drought', DEX_DOWNTIME: 'DEX downtime',
  COLLATERAL_DEVALUATION: 'Reporting collateral devaluation', CONCENTRATION_STRESS: 'Concentration stress',
} as const;
export type StressKind = keyof typeof generalizedStressScenarios;
export type InstrumentShock = {
  market_key: string; magnitude: string; lag_frames?: number; spread_multiplier?: string | null; max_book_levels?: number | null;
};
export type GeneralizedPortfolioStressScenario = {
  transformation_version: typeof generalizedStressTransformation;
  scenario_type: StressKind;
  onset_frame: number;
  duration_frames: number;
  recovery_profile: 'STEP_TO_BASELINE' | 'LINEAR_TO_BASELINE';
  instrument_shocks: InstrumentShock[];
  namespace_shocks: {dex: string}[];
  partition_shocks: {partition_id: string; multiplier: string}[];
  leader_market_key?: string | null;
  concentration_decline_fraction?: string | null;
};
export type GeneralizedPortfolioStressRequest = {
  contract_version: typeof generalizedStressVersion;
  portfolio: GeneralizedPortfolioRunRequest;
  scenario: GeneralizedPortfolioStressScenario;
};

type ArmMarket = {
  market_key: string;
  partition_id: string;
  unit: FinancialUnit;
  event_native: Record<'funding_received' | 'funding_paid' | 'net_funding' | 'maker_fees' | 'taker_fees' | 'total_fees', string>;
  realized_pnl: string;
  unrealized_pnl: string;
  net_pnl: string;
  ending_equity: string;
  margin_status: string;
  margin_reason: string | null;
  margin: {unit: FinancialUnit; current: {initial: string; maintenance: string};
    maintenance_headroom: string; projected_headroom: string} | null;
};
export type PortfolioStressArm = {
  datasets: string[];
  fingerprint: string;
  execution: GeneralizedPortfolioExecutionResult['execution'] & {
    authorization_witness_version: 'phase212-authorization-witness-v1';
    supervisor_recommendations: {
      agent: string; state: string; health: string; confidence: string; reasons: string[]; implementation_version: string;
      spread_multiplier: string; bid_size_multiplier: string; ask_size_multiplier: string;
    }[];
  };
  finance: {
    reporting_unit: FinancialUnit | null;
    markets: ArmMarket[];
    collateral_valuation_history: {timestamp:string;unshocked_rate_equity:string|null;stressed_rate_equity:string|null;valuation_effect:string|null}[];
    risk: {decision: string; known_breaches: string[]};
  };
};
export type MarketSupervision = {
  identity: MarketUniverseIdentity;
  roles: {role: string; states: Record<string, number>; unavailable_frames: number}[];
  latest_recommendation_sequence: number | null;
  latest_recommendation_timestamp: string | null;
  latest_authority_fingerprint: string | null;
  latest_recommendation_indices: number[];
  local_risk_states: Record<string, number>;
  local_reasons: Record<string, number>;
  portfolio_restrictions: Record<string, number>;
  final_authorized_quote_levels: number;
  modeled_order_submissions: number;
  modeled_fills: number;
  shadow: {status: 'UNAVAILABLE'; limitation: string; affects_quotes: false; state: string | null;
    timestamp: string | null; model_sha256: null; bid_adverse_probability: null; ask_adverse_probability: null};
};
type Adviser = {
  status: string; reasons: string[]; identity: MarketUniverseIdentity; authority: 'NONE'; affects_quotes: false;
  can_override_risk: false; can_authorize_paper: false; execution_eligible: false;
};
export type GeneralizedPortfolioStressResult = Pick<GeneralizedPortfolioExecutionResult,
  'preview' | 'execution_assumptions' | 'scope' | 'authority' | 'read_only' | 'execution_eligible' | 'simulated' | 'result_fingerprint'> & {
  contract_version: typeof generalizedStressVersion;
  scenario: GeneralizedPortfolioStressScenario;
  scenario_fingerprint: string;
  pre_stress_frames: number;
  baseline: PortfolioStressArm;
  stressed: PortfolioStressArm;
  comparison: {metric: string; status: 'COMPARABLE' | 'UNAVAILABLE'; baseline: string | null;
    stressed: string | null; difference: string | null}[];
  agents: {authority: 'NONE'; affects_quotes: false; limitations: string[]; baseline: MarketSupervision[];
    stressed: MarketSupervision[]; markets_with_more_portfolio_restrictions: string[]; advisers: {
      identity: MarketUniverseIdentity; source_generation: string; source_observed_at: string;
      evaluated_at: string; valid_until: string; market_eligibility: Adviser; funding_basis: Adviser;
      quote_economics: Adviser; funding_basis_availability: 'UNAVAILABLE'; quote_economics_availability: 'UNSUPPORTED';
    }[]};
};

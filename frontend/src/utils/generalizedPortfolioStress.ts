import { generalizedStressTransformation, generalizedStressVersion } from '../types/generalizedPortfolioStress';
import type { GeneralizedPortfolioStressRequest, GeneralizedPortfolioStressResult,
  GeneralizedPortfolioStressScenario } from '../types/generalizedPortfolioStress';
import { checkedGeneralizedPortfolioPreview } from './generalizedPortfolio';
import { marketUniverseKey } from './marketUniverse';
import { exactDecimal } from './orderView';
import { researchPaperDefaults } from './replayEvidence';
import { canonicalResearchJson, researchFingerprint } from './researchFingerprint';
import { verify } from './researchJobs';
import { validateStressPresentation } from './institutionalPortfolio';

const digest = (value: unknown) => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
function decimal(value: unknown): value is string {
  if (typeof value !== 'string' || value.length > 160) return false;
  const plain = exactDecimal(value);
  return plain !== '—' && plain.length <= 160;
}
const same = (left: unknown, right: unknown) => canonicalResearchJson(left) === canonicalResearchJson(right);
const normal = (x: string | null | undefined) => x == null ? null : exactDecimal(x)
  .replace(/^(-?)0+(?=\d)/, '$1').replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');

function scenarioInput(value: GeneralizedPortfolioStressScenario) {
  return {
    ...value,
    instrument_shocks: value.instrument_shocks.map(row => ({...row, magnitude: normal(row.magnitude),
      lag_frames: row.lag_frames ?? 0, spread_multiplier: normal(row.spread_multiplier), max_book_levels: row.max_book_levels ?? null}))
      .sort((a, b) => a.market_key.localeCompare(b.market_key)),
    namespace_shocks: [...value.namespace_shocks].sort((a, b) => a.dex.localeCompare(b.dex)),
    partition_shocks: value.partition_shocks.map(row => ({...row, multiplier: normal(row.multiplier)}))
      .sort((a, b) => a.partition_id.localeCompare(b.partition_id)),
    leader_market_key: value.leader_market_key ?? null,
    concentration_decline_fraction: normal(value.concentration_decline_fraction),
  };
}

export async function checkedGeneralizedPortfolioStress(value: unknown, request: GeneralizedPortfolioStressRequest) {
  const result = value as GeneralizedPortfolioStressResult;
  verify(result?.contract_version === generalizedStressVersion && result.scope === 'HYPOTHETICAL_PORTFOLIO_PAPER' &&
    result.read_only === true && result.simulated === true && result.execution_eligible === false && result.authority === 'NONE' &&
    digest(result.result_fingerprint) && digest(result.scenario_fingerprint) &&
    result.scenario?.transformation_version === generalizedStressTransformation &&
    Array.isArray(result.scenario.instrument_shocks) && result.scenario.instrument_shocks.every(Boolean) &&
    Array.isArray(result.scenario.namespace_shocks) && result.scenario.namespace_shocks.every(Boolean) &&
    Array.isArray(result.scenario.partition_shocks) && result.scenario.partition_shocks.every(Boolean) &&
    result.pre_stress_frames === request.scenario.onset_frame && same(scenarioInput(result.scenario), scenarioInput(request.scenario)) &&
    same(result.execution_assumptions, request.portfolio.execution_assumptions ?? researchPaperDefaults()));
  const preview = await checkedGeneralizedPortfolioPreview(result.preview, request.portfolio.config);
  verify(preview.evaluated_at === request.portfolio.evaluated_at && same(preview.binding, request.portfolio.expected) &&
    same(preview.config, request.portfolio.config));
  const cohort = preview.config.legs.map(leg => marketUniverseKey(leg.identity));
  for (const arm of [result.baseline, result.stressed]) {
    verify(arm?.execution?.authorization_witness_version === 'phase212-authorization-witness-v1' &&
      Array.isArray(arm.execution.frames) && arm.execution.frames.length === preview.config.clock.frame_count &&
      Array.isArray(arm.execution.legs) && arm.execution.legs.length === cohort.length &&
      Array.isArray(arm.datasets) && arm.datasets.length === cohort.length &&
      Array.isArray(arm.finance?.markets) && arm.finance.markets.length === cohort.length &&
      arm.execution.legs.every((leg, i) => same(leg?.identity ?? null, preview.config.legs[i].identity) &&
        leg.simulation?.dataset_fingerprint === arm.datasets[i] && digest(arm.datasets[i]) &&
        leg.simulation.simulated === true && leg.simulation.vault?.mode === 'PAPER' &&
        arm.finance.markets[i]?.market_key === cohort[i]));
  }
  const { agents, comparison } = result;
  verify(agents?.authority === 'NONE' && agents.affects_quotes === false &&
    Array.isArray(agents.advisers) && agents.advisers.length === cohort.length &&
    [agents.baseline, agents.stressed].every(arm => Array.isArray(arm) && arm.length === cohort.length &&
      arm.every((row, i) => same(row?.identity ?? null, preview.config.legs[i].identity) &&
        Array.isArray(row.roles) && row.roles.length === 5 && row.roles.every(Boolean) &&
        row.shadow?.status === 'UNAVAILABLE' && row.shadow.affects_quotes === false && row.shadow.model_sha256 === null &&
        row.shadow.bid_adverse_probability === null && row.shadow.ask_adverse_probability === null)) &&
    agents.advisers.every((row, i) => same(row?.identity ?? null, preview.config.legs[i].identity) &&
      row.source_generation === preview.legs[i].source.generation.generation_id &&
      [row.market_eligibility, row.funding_basis, row.quote_economics].every(adviser =>
        same(adviser?.identity ?? null, preview.config.legs[i].identity) && adviser.authority === 'NONE' && adviser.affects_quotes === false &&
        adviser.can_override_risk === false && adviser.can_authorize_paper === false && adviser.execution_eligible === false)));
  verify(Array.isArray(comparison) && comparison.length > 0 && comparison.length <= 100 &&
    comparison.every(row => row && (row.baseline === null || decimal(row.baseline)) && (row.stressed === null || decimal(row.stressed)) &&
      (row.status === 'COMPARABLE' ? [row.baseline, row.stressed, row.difference].every(decimal) :
        row.status === 'UNAVAILABLE' && row.difference === null)));
  validateStressPresentation(result);
  verify(await researchFingerprint(result.scenario) === result.scenario_fingerprint);
  const {result_fingerprint, ...payload} = result;
  verify(await researchFingerprint(payload) === result_fingerprint);
  return result;
}

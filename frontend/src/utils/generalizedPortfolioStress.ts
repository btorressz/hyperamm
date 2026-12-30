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
const decimal = (value: string | null) => typeof value === 'string' && value.length <= 160 && exactDecimal(value) !== '—';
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
    result.scenario.transformation_version === generalizedStressTransformation &&
    result.pre_stress_frames === request.scenario.onset_frame && same(scenarioInput(result.scenario), scenarioInput(request.scenario)) &&
    same(result.execution_assumptions, request.portfolio.execution_assumptions ?? researchPaperDefaults()));
  const preview = await checkedGeneralizedPortfolioPreview(result.preview, request.portfolio.config);
  verify(preview.evaluated_at === request.portfolio.evaluated_at && same(preview.binding, request.portfolio.expected) &&
    same(preview.config, request.portfolio.config));
  const cohort = preview.config.legs.map(leg => marketUniverseKey(leg.identity));
  for (const arm of [result.baseline, result.stressed]) {
    verify(arm.execution.authorization_witness_version === 'phase212-authorization-witness-v1' &&
      arm.execution.frames.length === preview.config.clock.frame_count && arm.execution.legs.length === cohort.length &&
      arm.datasets.length === cohort.length && arm.finance.markets.length === cohort.length &&
      arm.execution.legs.every((leg, i) => marketUniverseKey(leg.identity) === cohort[i] &&
        leg.simulation.dataset_fingerprint === arm.datasets[i] && digest(arm.datasets[i]) &&
        leg.simulation.simulated === true && leg.simulation.vault.mode === 'PAPER' &&
        arm.finance.markets[i].market_key === cohort[i]));
  }
  const { agents, comparison } = result;
  verify(agents.authority === 'NONE' && agents.affects_quotes === false && agents.advisers.length === cohort.length &&
    [agents.baseline, agents.stressed].every(arm => arm.length === cohort.length &&
      arm.every((row, i) => marketUniverseKey(row.identity) === cohort[i] && row.roles.length === 5 &&
        row.shadow.status === 'UNAVAILABLE' && row.shadow.affects_quotes === false && row.shadow.model_sha256 === null &&
        row.shadow.bid_adverse_probability === null && row.shadow.ask_adverse_probability === null)) &&
    agents.advisers.every((row, i) => marketUniverseKey(row.identity) === cohort[i] &&
      row.source_generation === preview.legs[i].source.generation.generation_id &&
      [row.market_eligibility, row.funding_basis, row.quote_economics].every(adviser =>
        marketUniverseKey(adviser.identity) === cohort[i] && adviser.authority === 'NONE' && adviser.affects_quotes === false &&
        adviser.can_override_risk === false && adviser.can_authorize_paper === false && adviser.execution_eligible === false)));
  verify(Array.isArray(comparison) && comparison.length > 0 && comparison.length <= 100 &&
    comparison.every(row => (row.baseline === null || decimal(row.baseline)) && (row.stressed === null || decimal(row.stressed)) &&
      (row.status === 'COMPARABLE' ? [row.baseline, row.stressed, row.difference].every(decimal) :
        row.status === 'UNAVAILABLE' && row.difference === null)));
  validateStressPresentation(result);
  const {result_fingerprint, ...payload} = result;
  verify(await researchFingerprint(payload) === result_fingerprint);
  return result;
}

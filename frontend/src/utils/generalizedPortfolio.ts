import { generalizedPortfolioVersion } from '../types/generalizedPortfolio';
import type { GeneralizedPortfolioDraft, GeneralizedPortfolioPreview } from '../types/generalizedPortfolio';
import { checkedScopedEvidence } from './generalizedPaper';
import { checkedMarketUniverseIdentity, marketUniverseKey, marketUniverseTimestamp } from './marketUniverse';
import { researchFingerprint } from './researchFingerprint';

export const generalizedPortfolioByteLimit = 192_000;

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
const digest = (value: unknown): value is string => typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);

function malformed(): never {
  throw new Error('Invalid generalized portfolio preview.');
}

export async function checkedGeneralizedPortfolioPreview(value: unknown, draft: GeneralizedPortfolioDraft) {
  if (!object(value) || value.contract_version !== generalizedPortfolioVersion ||
      value.scope !== 'HYPOTHETICAL_PORTFOLIO_CONFIGURATION_ONLY' || value.authority !== 'NONE' ||
      value.execution_eligible !== false || value.read_only !== true || value.source_authenticated !== false ||
      value.exchange_atomic_synchronization !== false || !object(value.config) || !object(value.binding) ||
      value.config.contract_version !== generalizedPortfolioVersion || value.config.network !== draft.network ||
      value.config.portfolio_id !== draft.portfolio_id || !object(value.config.clock) ||
      value.config.clock.frame_count !== draft.clock.frame_count ||
      value.config.clock.interval_seconds !== (draft.clock.interval_seconds ?? 1) ||
      !Array.isArray(value.legs) || value.legs.length < 1 || value.legs.length > 8 ||
      value.legs.length !== draft.legs.length || !Array.isArray(value.config.legs) ||
      value.config.legs.length !== draft.legs.length || !Array.isArray(value.accounting) ||
      value.accounting.length !== draft.partitions.length || !Array.isArray(value.financial_bindings) ||
      value.financial_bindings.length !== value.legs.length || !object(value.initial_capital)) malformed();
  const binding = value.binding;
  for (const field of ['configuration', 'preview', 'partition', 'allocation', 'financial_units', 'valuation',
    'scenario_clock', 'risk']) {
    if (!digest(binding[field + '_fingerprint'])) malformed();
  }
  if (!Array.isArray(binding.leg_configuration_fingerprints) ||
      binding.leg_configuration_fingerprints.length !== value.legs.length ||
      !binding.leg_configuration_fingerprints.every(digest) ||
      !Array.isArray(binding.leg_source_fingerprints) || binding.leg_source_fingerprints.length !== value.legs.length) malformed();

  const captured = marketUniverseTimestamp(value.evaluated_at);
  const expires = marketUniverseTimestamp(value.valid_until);
  if (expires <= captured) malformed();
  let earliest: bigint | undefined;
  const selected = new Map(draft.legs.map(leg => [marketUniverseKey(leg.identity), leg]));
  let previousKey = '';
  for (const [index, leg] of value.legs.entries()) {
    const configLeg: unknown = value.config.legs[index];
    if (!object(leg) || !object(configLeg) || !object(configLeg.selection) || !object(configLeg.assumptions) ||
        !object(configLeg.assumptions.controls)) malformed();
    const key = marketUniverseKey(checkedMarketUniverseIdentity(leg.identity, draft.network));
    const expected = selected.get(key);
    if (!expected || key <= previousKey ||
        marketUniverseKey(checkedMarketUniverseIdentity(configLeg.identity, draft.network)) !== key ||
        configLeg.selection.generation_id !== expected.selection.generation_id ||
        configLeg.selection.metadata_fingerprint !== expected.selection.metadata_fingerprint ||
        configLeg.assumptions.controls.amm_model !== expected.assumptions.controls.amm_model) malformed();
    previousKey = key;
    const source = checkedScopedEvidence(leg.source, expected.identity, expected.selection);
    const deadline = marketUniverseTimestamp(leg.valid_until);
    if (marketUniverseTimestamp(source.generation.created_at) > captured ||
        deadline <= captured || deadline > marketUniverseTimestamp(source.valid_until) ||
        !digest(leg.source_fingerprint) || binding.leg_source_fingerprints[index] !== leg.source_fingerprint ||
        await researchFingerprint(source) !== leg.source_fingerprint) malformed();
    earliest = earliest === undefined || deadline < earliest ? deadline : earliest;
  }
  if (earliest !== expires) malformed();
  return value as unknown as GeneralizedPortfolioPreview;
}

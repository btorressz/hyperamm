import { generalizedPortfolioExecutionVersion, generalizedPortfolioVersion, portfolioLegStatuses } from '../types/generalizedPortfolio';
import type { GeneralizedPortfolioDraft, GeneralizedPortfolioExecutionResult, GeneralizedPortfolioPreview,
  GeneralizedPortfolioRunRequest, PortfolioValuation } from '../types/generalizedPortfolio';
import { checkedScopedEvidence } from './generalizedPaper';
import { checkedMarketUniverseIdentity, marketUniverseKey, marketUniverseTimestamp } from './marketUniverse';
import { exactDecimal } from './orderView';
import { portfolioRiskHistory } from './institutionalPortfolio';
import { researchPaperDefaults } from './replayEvidence';
import { canonicalResearchJson, researchFingerprint } from './researchFingerprint';

export const generalizedPortfolioByteLimit = 192_000;
export const generalizedPortfolioRequestByteLimit = 65_536;
export const generalizedPortfolioResultByteLimit = 4 * 1024 * 1024;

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
      value.financial_bindings.length !== value.legs.length || !object(value.initial_capital) ||
      !Array.isArray(value.config.partitions) || value.config.partitions.length !== value.accounting.length ||
      !Array.isArray(value.config.allocations) || value.config.allocations.length !== value.legs.length) malformed();
  const partitions = value.config.partitions;
  const partitionUnits = new Map<string, unknown>();
  for (const [index, entry] of value.accounting.entries()) {
    const partition = partitions[index];
    if (!object(entry) || !object(partition) || !object(partition.unit) || typeof partition.unit.symbol !== 'string' ||
        typeof partition.partition_id !== 'string' || partitionUnits.has(partition.partition_id) || !same(entry.partition, partition) ||
        ![partition.initial_capital, entry.allocated_capital, entry.unallocated_reserve].every(decimal)) malformed();
    partitionUnits.set(partition.partition_id, partition.unit);
  }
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
    const allocation: unknown = value.config.allocations[index];
    if (!object(leg) || !object(configLeg) || !object(configLeg.selection) || !object(configLeg.assumptions) ||
        !object(configLeg.assumptions.controls) || !object(allocation) || !object(allocation.unit) ||
        typeof allocation.unit.symbol !== 'string' || typeof allocation.partition_id !== 'string' ||
        !same(partitionUnits.get(allocation.partition_id), allocation.unit) || !decimal(allocation.amount) ||
        !same(allocation.instrument, configLeg.identity)) malformed();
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

export function parseGeneralizedPortfolioDraft(text: string): GeneralizedPortfolioDraft {
  if (new TextEncoder().encode(text).byteLength > generalizedPortfolioRequestByteLimit)
    throw new Error('Generalized portfolio configuration exceeds its size limit.');
  let value: unknown;
  try {
    value = JSON.parse(text, (_key, item: unknown) => {
      if (typeof item === 'number' && !Number.isFinite(item)) throw new Error('Out-of-range JSON number.');
      return item;
    });
  } catch { throw new Error('Enter a valid JSON configuration with finite numbers.'); }
  const bounded = (rows: unknown): rows is Record<string, unknown>[] =>
    Array.isArray(rows) && rows.length >= 1 && rows.length <= 8 && rows.every(object);
  if (!object(value) || (value.network !== 'MAINNET' && value.network !== 'TESTNET') ||
      typeof value.portfolio_id !== 'string' || !object(value.clock) || typeof value.clock.frame_count !== 'number' ||
      !bounded(value.legs) || !value.legs.every(row => object(row.identity) && object(row.selection) &&
        object(row.assumptions) && object(row.assumptions.controls) && object(row.assumptions.classification) &&
        object(row.assumptions.economics) && object(row.assumptions.quote_unit)) ||
      !bounded(value.partitions) || !value.partitions.every(row => typeof row.partition_id === 'string' && object(row.unit)) ||
      !bounded(value.allocations) || !value.allocations.every(row => typeof row.partition_id === 'string' &&
        object(row.instrument) && object(row.unit)))
    throw new Error('Enter a portfolio configuration with a network, a clock, selected markets, partitions and allocations.');
  return value as unknown as GeneralizedPortfolioDraft;
}

export function generalizedPortfolioRunRequest(preview: GeneralizedPortfolioPreview | undefined, now = Date.now()) {
  if (!preview || !(Date.parse(preview.valid_until) > now)) return undefined;
  return {config: preview.config, expected: preview.binding, evaluated_at: preview.evaluated_at};
}

const same = (left: unknown, right: unknown) => left !== undefined && right !== undefined &&
  canonicalResearchJson(left) === canonicalResearchJson(right);
const decimal = (value: unknown): value is string => {
  if (typeof value !== 'string' || value.length > 160) return false;
  const plain = exactDecimal(value);
  return plain !== '—' && plain.length <= 160;
};

function malformedResult(): never {
  throw new Error('Invalid generalized portfolio execution result.');
}

function checkValuation(value: unknown, metric: PortfolioValuation['metric'], draft: GeneralizedPortfolioDraft) {
  if (!object(value) || value.metric !== metric || value.authority !== 'NONE' ||
      !['COMPLETE', 'PARTIAL', 'PARTITION_ONLY', 'INCOMPARABLE', 'UNAVAILABLE'].includes(String(value.status)) ||
      !same(value.reporting_unit, draft.reporting?.reporting_unit ?? null) ||
      !Array.isArray(value.partition_values) || value.partition_values.length !== draft.partitions.length ||
      !value.partition_values.every((row, i) => object(row) && object(row.native) &&
        row.native.partition_id === draft.partitions[i].partition_id &&
        same(row.native.unit, draft.partitions[i].unit) &&
        (row.native.amount === null || decimal(row.native.amount)) && typeof row.reason === 'string')) malformedResult();
  if (value.status === 'COMPLETE' ? !value.reporting_unit || !decimal(value.exact_complete_total) ||
      !decimal(value.rounded_complete_total) : value.exact_complete_total !== null || value.rounded_complete_total !== null)
    malformedResult();
}

export async function checkedGeneralizedPortfolioResult(value: unknown, request: GeneralizedPortfolioRunRequest) {
  if (!object(value) || value.contract_version !== generalizedPortfolioExecutionVersion ||
      value.scope !== 'HYPOTHETICAL_PORTFOLIO_PAPER' || value.authority !== 'NONE' || value.read_only !== true ||
      value.execution_eligible !== false || value.simulated !== true || !digest(value.result_fingerprint) ||
      !object(value.execution) || !object(value.execution_assumptions) ||
      !same(value.execution_assumptions, request.execution_assumptions ?? researchPaperDefaults())) malformedResult();
  const preview = await checkedGeneralizedPortfolioPreview(value.preview, request.config);
  const { config, binding } = preview;
  if (preview.evaluated_at !== request.evaluated_at || !same(binding, request.expected) || !same(config, request.config))
    malformedResult();
  const { legs, partitions, frames, equity, pnl, exposure } = value.execution;
  if (!Array.isArray(legs) || legs.length !== config.legs.length || !Array.isArray(frames) ||
      frames.length !== config.clock.frame_count || !Array.isArray(partitions) || partitions.length !== config.partitions.length ||
      !object(exposure)) malformedResult();
  const capitalFields = ['equity', 'reserved_quote_capital', 'reserved_margin', 'available_headroom'];
  for (const [index, leg] of legs.entries()) {
    const expected = config.legs[index];
    if (!object(leg) || !same(leg.identity, expected.identity) || !same(leg.allocation, config.allocations[index]) ||
        leg.amm_model !== expected.assumptions.controls.amm_model || typeof leg.status !== 'string' ||
        !Object.hasOwn(portfolioLegStatuses, leg.status) || !object(leg.ending) || !object(leg.simulation)) malformedResult();
    const ending = leg.ending;
    if (!capitalFields.every(field => decimal(ending[field]))) malformedResult();
    const sim = leg.simulation;
    if (sim.scenario !== expected.assumptions.scenario || sim.engine_version !== preview.legs[index].simulation_engine_version ||
        sim.simulated !== true || sim.market_profile_fingerprint !== preview.legs[index].profile_fingerprint ||
        !digest(sim.dataset_fingerprint) || !digest(sim.run_fingerprint) || !object(sim.metrics) ||
        sim.metrics.frame_count !== config.clock.frame_count || !Number.isSafeInteger(sim.metrics.fill_count) ||
        Number(sim.metrics.fill_count) < 0 || !object(sim.vault) || sim.vault.mode !== 'PAPER' ||
        !decimal(sim.vault.net_pnl_quote)) malformedResult();
  }
  for (const [index, partition] of partitions.entries()) {
    const expected = config.partitions[index];
    if (!object(partition) || partition.partition_id !== expected.partition_id || !same(partition.unit, expected.unit) ||
        ![...capitalFields, 'allocated_capital', 'initial_capital', 'unallocated_reserve']
          .every(field => decimal(partition[field]))) malformedResult();
  }
  checkValuation(equity, 'EQUITY', config);
  checkValuation(pnl, 'NET_PNL', config);
  checkValuation(exposure.gross, 'GROSS_EXPOSURE', config);
  portfolioRiskHistory(preview, frames);
  const { result_fingerprint, ...payload } = value;
  if (await researchFingerprint(payload) !== result_fingerprint) malformedResult();
  return value as unknown as GeneralizedPortfolioExecutionResult;
}

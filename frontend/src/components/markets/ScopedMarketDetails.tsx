import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { useMarketEvidenceVisible, type useScopedMarketObservation } from '../../hooks/useMarketSummaries';
import type { ScopedMarketRecord, ScopedObservationSelection } from '../../types/marketUniverse';
import { financialEvidenceIsCurrent } from '../../utils/marketRisk';
import { marketUniverseKey } from '../../utils/marketUniverse';
import type { ExperienceMode } from '../../utils/navigation';
import { Badge } from '../Badge';
import { marginModeLabels, ObservedMarginSchedule, PaperFinancialEvidence } from '../simulation/GeneralizedPaperRisk';
import { ScopedObservedMarketSummary } from './ObservedMarketSummary';
import { lifecycleLabels } from './ScopedMarketResults';
import './ScopedMarketDetails.css';

const codeLabel = (code: string) => code[0] + code.slice(1).replaceAll('_', ' ').toLowerCase();
const timestamp = (value: string | null | undefined) => value ? <time dateTime={value}>{value}</time> : 'Unavailable';

type Observation = ReturnType<typeof useScopedMarketObservation>;

function ScopedFinancialDetails({ selection, record, observation, canResolve }: {
  selection: ScopedObservationSelection;
  record: ScopedMarketRecord;
  observation: Observation;
  canResolve: boolean;
}) {
  const visible = useMarketEvidenceVisible();
  const queryClient = useQueryClient();
  const queryKey = ['explorer-scoped-financial', selection] as const;
  const financialQuery = useQuery({
    queryKey,
    queryFn: ({ signal }) => api.scopedPaperProfile(selection, true, signal),
    enabled: false, retry: false, gcTime: 0,
  });
  const [, tick] = useState(0);
  const profile = financialQuery.isError ? undefined : financialQuery.data;
  const deadline = profile?.financial.valid_until;
  useEffect(() => {
    if (!visible && financialQuery.isFetching) void queryClient.cancelQueries({ queryKey, exact: true });
  }, [visible, financialQuery.isFetching, queryClient, queryKey]);
  useEffect(() => {
    if (!visible || !deadline) return;
    const timer = window.setTimeout(() => tick(previous => previous + 1), Math.max(0, Date.parse(deadline) - Date.now()));
    return () => clearTimeout(timer);
  }, [deadline, visible]);

  const capability = observation.result?.capability;
  const captured = observation.current(capability?.financial_valid_until) ? capability?.financial_source : undefined;
  const source = record.financial;
  const collateralIndex = source?.collateral_token_index ?? capability?.readiness.collateral_token_index;
  const collateral = captured?.collateral;
  const margin = captured?.margin ?? source?.margin;

  return <>
    {profile ? <PaperFinancialEvidence evidence={profile.financial} current={financialEvidenceIsCurrent(profile.financial)}
      loading={financialQuery.isFetching} error={financialQuery.error?.message} embedded /> : <>
      <dl className="researchDetails">
        <div><dt>Collateral identity</dt><dd>{collateral ? <>{collateral.symbol} · <code>{collateral.token_id}</code></> :
          source ? codeLabel(source.collateral_status) : capability ? codeLabel(capability.readiness.collateral) : 'Unavailable'}</dd></div>
        <div><dt>Collateral token index</dt><dd>{collateralIndex ?? 'Unavailable'}</dd></div>
        <div><dt>Reported margin mode</dt><dd>{margin ? marginModeLabels[margin.mode] : 'Unavailable'}</dd></div>
        <div><dt>Margin evidence</dt><dd>{source ? codeLabel(source.margin_status) : 'Unavailable'}</dd></div>
        <div><dt>Reference-price denomination</dt><dd>{captured?.documented_units?.price_denomination ?? 'Provider quote denomination unverified'}</dd></div>
        <div><dt>Financial evidence valid until</dt><dd>{captured ? timestamp(capability?.financial_valid_until) : 'Unqualified'}</dd></div>
      </dl>
      {margin && <ObservedMarginSchedule margin={margin} thresholds={margin.tiers.length > 1 ?
        capability?.readiness.margin === 'TIERS_QUALIFIED' && collateral?.symbol === 'USDC' ?
          'published thresholds in USDC' : 'threshold denomination unqualified' : undefined} />}
      <p className="muted">Source-constrained PAPER requires qualified collateral and margin evidence. Hypothetical PAPER uses operator-declared assumptions.</p>
    </>}
    {canResolve && <div className="explorerCardActions">
      <button type="button" disabled={financialQuery.isFetching} onClick={() => {
        if (!document.hidden && Date.now() < Date.parse(selection.generation.expires_at))
          void financialQuery.refetch({ cancelRefetch: false });
      }}>Resolve financial evidence</button>
      {!profile && (financialQuery.isFetching || financialQuery.error) && <span role="status">
        {financialQuery.isFetching ? 'Loading public financial evidence…' : financialQuery.error?.message}
      </span>}
    </div>}
  </>;
}

export function ScopedMarketDetails({ selection, record, observation, mode, canOpenResearch, onOpenResearch }: {
  selection: ScopedObservationSelection;
  record: ScopedMarketRecord;
  observation: Observation;
  mode: ExperienceMode;
  canOpenResearch: boolean;
  onOpenResearch: () => void;
}) {
  const { generation, metadata, metadataFingerprint } = selection;
  const { identity } = metadata;
  const { capability, context, book } = observation.result ?? {};
  const institutional = mode === 'Institutional';
  const lifecycle = record.changes.map(code => lifecycleLabels[code as keyof typeof lifecycleLabels] ?? codeLabel(code));
  const researchRestricted = capability?.decisions.PAPER_ELIGIBLE.status === 'RESTRICTED';
  return <section id="market-explorer-details" className="explorerSelection scopedMarketDetails"
    tabIndex={-1} aria-label="Selected market details">
    <div className="explorerCardHead">
      <h3>{metadata.source_coin} details</h3>
      <Badge tone={metadata.listed ? 'blue' : 'warn'}>{metadata.listed ? 'Listed' : 'Delisted'}</Badge>
    </div>
    <div className="explorerCardActions">
      <button type="button" disabled={observation.isFetching} onClick={observation.refresh}>
        Refresh public observations
      </button>
    </div>
    <dl className="researchDetails">
      <div><dt>Canonical market</dt><dd><code>{marketUniverseKey(identity)}</code></dd></div>
      <div><dt>Network and DEX</dt><dd>{identity.network} · {identity.dex || 'Core'}</dd></div>
      <div><dt>Instrument type</dt><dd>{identity.instrument_type === 'CORE_PERP' ? 'Core perpetual' : 'HIP-3 perpetual'}</dd></div>
      <div><dt>Reported trading state</dt><dd>{codeLabel(record.trading_state)}</dd></div>
      {mode !== 'Starter' && <>
        <div><dt>Provider-local asset index</dt><dd>{metadata.universe_index}</dd></div>
        <div><dt>Size precision</dt><dd>{metadata.sz_decimals} decimals</dd></div>
        <div><dt>Perpetual price precision</dt><dd>{metadata.sz_decimals <= 6 ?
          <>Fractional prices allow up to {6 - metadata.sz_decimals} decimal places and five significant digits. Integer prices are supported.</> :
          'Outside the supported PAPER precision.'}</dd></div>
        <div><dt>Hypothetical payoff</dt><dd>{record.research_payoff === 'LINEAR_HYPOTHETICAL' ?
          'Linear' : record.research_payoff === 'UNSUPPORTED' ? 'Unsupported' : 'Unavailable'}</dd></div>
      </>}
    </dl>
    <h4>Research preparation</h4>
    <p className="muted">{canOpenResearch && !researchRestricted ?
      'Prepare a hypothetical scenario with Constant Product or Concentrated Liquidity. Admission and simulation submission are separate actions in PAPER.' :
      'Qualified metadata, a supported payoff and precision, and a listing free of reported trading restrictions are required.'}</p>
    <div className="explorerCardActions">
      <button type="button" className="primary" disabled={!canOpenResearch || researchRestricted} onClick={onOpenResearch}>
        Open Research for {metadata.source_coin}
      </button>
    </div>
    <ScopedObservedMarketSummary observation={observation} mode={mode} showCollateral={false} />
    <h4>Metadata lifecycle</h4>
    <p>{lifecycle.length ? lifecycle.join(' · ') : 'No confirmed change in this generation.'}</p>
    {lifecycle.length > 0 && <p className="muted">Observed for {identity.dex || 'Core'} perpetuals at {timestamp(metadata.observed_at)}.</p>}
    {mode !== 'Starter' && <>
      <h4>Collateral and margin</h4>
      <ScopedFinancialDetails selection={selection} record={record} observation={observation}
        canResolve={canOpenResearch && !researchRestricted} />
    </>}
    <details open={institutional} className="scopedMarketProvenance">
      <summary>Source provenance</summary>
      <dl className="researchDetails">
        <div><dt>Metadata source</dt><dd>{metadata.metadata_source === 'OFFICIAL_SDK_CORE_META' ? 'Hyperliquid Core metadata' : 'Hyperliquid HIP-3 metadata'}</dd></div>
        <div><dt>Metadata observation time</dt><dd>{timestamp(metadata.observed_at)}</dd></div>
        <div><dt>Generation expiry</dt><dd>{timestamp(generation.expires_at)}</dd></div>
        <div><dt>Discovery generation</dt><dd><code>{generation.generation_id}</code></dd></div>
        <div><dt>Namespace source fingerprint</dt><dd><code>{generation.source_fingerprint ?? 'Unavailable'}</code></dd></div>
        <div><dt>Metadata fingerprint</dt><dd><code>{metadataFingerprint}</code></dd></div>
        <div><dt>Context fingerprint</dt><dd><code>{context?.observation_fingerprint ?? 'Unavailable'}</code></dd></div>
        <div><dt>Context receipt / expiry</dt><dd>{timestamp(context?.observed_at)} / {timestamp(context?.valid_until)}</dd></div>
        <div><dt>Book fingerprint</dt><dd><code>{book?.observation_fingerprint ?? 'Unavailable'}</code></dd></div>
        <div><dt>Book receipt / expiry</dt><dd>{timestamp(book?.observed_at)} / {timestamp(book?.valid_until)}</dd></div>
        {capability && Object.entries(capability.decisions).map(([key, decision]) => <div key={key}>
          <dt>{key}</dt><dd><code>{decision.reason}</code>{decision.evidence?.map(fingerprint =>
            <code key={fingerprint}>{fingerprint}</code>)}</dd>
        </div>)}
      </dl>
    </details>
  </section>;
}

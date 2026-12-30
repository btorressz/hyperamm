import { useEffect, useState } from 'react';
import { useMarketSummaries, type useScopedMarketObservation } from '../../hooks/useMarketSummaries';
import type { MarketCapability } from '../../types/marketUniverse';
import { observedNumber, type MarketSummaryScope } from '../../utils/marketSummaries';
import type { ExperienceMode } from '../../utils/navigation';

export function ObservedMarketSummary({ scope, active }: {
  scope: MarketSummaryScope | null;
  active: boolean;
}) {
  const observations = useMarketSummaries(scope, active);
  const row = scope && observations.rows.get(scope.markets[0].key);
  const current = observations.current(row || undefined);
  return <div className="selectedMarketObservation">
    <strong>Public market observation</strong>
    {current ? <dl>
      <div><dt>Mark price</dt><dd>{observedNumber(current.mark_price)}{current.mark_price && ' provider quote / base'}</dd></div>
      <div><dt>Funding / hour</dt><dd>{observedNumber(current.funding_rate, '%')}</dd></div>
      {current.observed_at && <div><dt>Server receipt</dt><dd>
        <time dateTime={current.observed_at}>{new Date(current.observed_at).toLocaleTimeString()}</time>
      </dd></div>}
    </dl> : <p className="muted">{observations.isFetching ? 'Updating…' :
      row && (row.status === 'STALE' || row.status === 'CURRENT') ? 'Stale' : 'Unavailable'}</p>}
  </div>;
}

const capLabels: Record<MarketCapability, string> = {
  DISCOVERED: 'Discovered', OBSERVED: 'Observed', PAPER_ELIGIBLE: 'PAPER admission',
  OPERATIONAL_ELIGIBLE: 'Operational authority', VENUE_ACCEPTED: 'Signed venue acceptance',
};
const capDescriptions: Record<MarketCapability, string> = {
  DISCOVERED: 'Qualified listing and contract metadata for the selected generation.',
  OBSERVED: 'Current qualified public context or selected order-book evidence.',
  PAPER_ELIGIBLE: 'Admission applies to the exact hypothetical scenario and AMM curve checked in PAPER.',
  OPERATIONAL_ELIGIBLE: 'Operating authority is evaluated by the existing native execution controls.',
  VENUE_ACCEPTED: 'Phase 22 requires separate signed venue evidence.',
};
const contextLabels = {
  mark_price: 'Mark price', oracle_price: 'Oracle price', previous_day_price: 'Previous-day reference',
  funding_rate: 'Funding / hour', day_notional_volume: '24h notional volume', open_interest_base: 'Open interest · base',
  mark_change_vs_previous_day_percent: 'vs. previous-day reference',
} as const;
const bookLabels = {
  best_bid: 'Top bid', best_ask: 'Top ask', bid_size: 'Bid size · base', ask_size: 'Ask size · base',
  midpoint: 'Indicative midpoint', spread: 'Spread', spread_bps: 'Spread · bps',
} as const;
const text = (code: string) => code.replaceAll('_', ' ').toLowerCase();
const qualityLabel = (code: string) => ({ ERROR: 'Provider error' }[code] ?? `${code[0]}${text(code).slice(1)}`);
function receipt(at: string) {
  return <time dateTime={at} title={at}>{Math.max(0, Math.floor((Date.now() - Date.parse(at)) / 1000))}s ago</time>;
}

type ScopedObservationView = Pick<ReturnType<typeof useScopedMarketObservation>, 'result' | 'current' | 'error' | 'isFetching'>;

export function CapturedScopedObservation({ result }: { result: NonNullable<ScopedObservationView['result']> }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const update = () => tick(value => value + 1);
    const deadlines = [result.capability.valid_until, result.capability.financial_valid_until,
      result.context?.valid_until, result.book?.valid_until];
    const timers = deadlines.flatMap(deadline => deadline ? [window.setTimeout(update, Math.max(0, Date.parse(deadline) - Date.now()))] : []);
    document.addEventListener('visibilitychange', update);
    return () => {
      timers.forEach(clearTimeout);
      document.removeEventListener('visibilitychange', update);
    };
  }, [result]);
  return <ScopedObservedMarketSummary observation={{ result, current: deadline => !!deadline && Date.now() < Date.parse(deadline),
    isFetching: false, error: undefined }} />;
}

export function ScopedObservedMarketSummary({ observation, mode = 'Pro', showCollateral = true }: {
  observation: ScopedObservationView;
  mode?: ExperienceMode;
  showCollateral?: boolean;
}) {
  const { result, current, error, isFetching } = observation;
  if (!result) return <p role="status">{isFetching ? 'Loading public market evidence…' : error ?? 'Public market evidence unavailable.'}</p>;
  const { capability, context, book } = result;
  const { readiness, decisions } = capability;
  const contextCurrent = current(context?.valid_until);
  const bookCurrent = current(book?.valid_until);
  const financialStale = capability.financial_valid_until !== null && !current(capability.financial_valid_until);
  const field = (value: string | null, status: string, fresh: boolean, unit?: '%' | 'compact') =>
    status === 'CURRENT' ? fresh ? observedNumber(value, unit) : 'Stale' : qualityLabel(status);
  const contextFields = (Object.keys(contextLabels) as (keyof typeof contextLabels)[]).filter(key =>
    mode !== 'Starter' || key === 'mark_price' || key === 'funding_rate');
  return <>
    <h4>Public market observations</h4>
    <dl className="researchDetails">
      {contextFields.map(key => <div key={key}>
        <dt>{contextLabels[key]}</dt><dd title={contextCurrent ? context?.[key] ?? undefined : undefined}>{context ?
          field(context[key], context.field_quality[key], contextCurrent, key === 'funding_rate' ? '%' :
            key === 'day_notional_volume' ? 'compact' : undefined) : 'Unavailable'}{
          key === 'mark_change_vs_previous_day_percent' && contextCurrent && context?.[key] != null ? '%' : ''}</dd>
      </div>)}
      <div><dt>Context source</dt><dd>Hyperliquid Info · metaAndAssetCtxs{context?.observed_at && <> · {receipt(context.observed_at)}</>}</dd></div>
      <div><dt>Price units</dt><dd>Provider quote per base</dd></div>
      {mode !== 'Starter' && <div><dt>Volume units</dt><dd>Provider notional quote</dd></div>}
    </dl>
    {mode !== 'Starter' && <>
      <h4>Selected order book</h4>
      <dl className="researchDetails">
        {(Object.keys(bookLabels) as (keyof typeof bookLabels)[]).map(key => <div key={key}>
          <dt>{bookLabels[key]}</dt><dd title={bookCurrent ? book?.[key] ?? undefined : undefined}>{book ?
            field(book[key], book.field_status[key], bookCurrent) : 'Unavailable'}</dd>
        </div>)}
        <div><dt>Book source</dt><dd>Hyperliquid Info · l2Book{book?.observed_at && <> · {receipt(book.observed_at)}</>}</dd></div>
        <div><dt>Book event time</dt><dd>{book?.provider_event_at ?
          <time dateTime={book.provider_event_at}>{book.provider_event_at}</time> : 'Unavailable'}</dd></div>
      </dl>
    </>}
    <p className="muted">Public prices are indicative and retain their provider denominations. Context and book evidence expire separately.</p>
    <h4>Market capabilities</h4>
    <dl className="researchDetails">
      {(Object.keys(capLabels) as MarketCapability[]).map(key => {
        const decision = decisions[key];
        const expired = decision.valid_until !== null && !current(decision.valid_until);
        return <div key={key}><dt>{capLabels[key]}</dt><dd><span>{expired ? 'Stale' : <>
          {key === 'PAPER_ELIGIBLE' && readiness.scenario === 'REQUIRED' ? 'Candidate · ' : ''}
          {qualityLabel(decision.status)} · {text(decision.reason)}
        </>}</span>{mode === 'Institutional' && <small className="muted capabilityDescription">{capDescriptions[key]}</small>}</dd></div>;
      })}
      <div><dt>Metadata qualification</dt><dd>{current(capability.valid_until) ? qualityLabel(readiness.metadata) : 'Stale'}</dd></div>
      {mode !== 'Starter' && <>
        <div><dt>Mark quality</dt><dd>{readiness.price === 'CURRENT' && !contextCurrent ? 'Stale' : qualityLabel(readiness.price)}</dd></div>
        <div><dt>Funding quality</dt><dd>{readiness.funding === 'CURRENT' && !contextCurrent ? 'Stale' : qualityLabel(readiness.funding)}</dd></div>
        <div><dt>PAPER scenario</dt><dd>{qualityLabel(readiness.scenario)} · {text(readiness.paper_admission)}</dd></div>
        <div><dt>Precision readiness</dt><dd>{qualityLabel(readiness.precision)}</dd></div>
        <div><dt>Constant Product</dt><dd>{qualityLabel(readiness.curves.CONSTANT_PRODUCT)}</dd></div>
        <div><dt>Concentrated Liquidity</dt><dd>{qualityLabel(readiness.curves.CONCENTRATED)}</dd></div>
        <div><dt>Operating mode</dt><dd>{readiness.operating_mode.replace('_', ' / ')} · {text(readiness.execution_authorization)}</dd></div>
      </>}
      {showCollateral && <>
      <div><dt>Collateral identity</dt><dd>{financialStale ? 'Stale' : qualityLabel(readiness.collateral)}{readiness.collateral_token_index !== null &&
        ` · provider token index ${readiness.collateral_token_index}`}</dd></div>
      <div><dt>Margin policy</dt><dd>{financialStale ? 'Stale' : qualityLabel(readiness.margin)}</dd></div>
      <div><dt>Reference units</dt><dd>{readiness.reference_units === 'DOCUMENTED_CORE_UNITS' && !financialStale ?
        'Documented Core units' : 'Provider denominations only'}</dd></div>
      </>}
    </dl>
  </>;
}

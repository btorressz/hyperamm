import { useId } from 'react';
import { useMobileNavigation } from '../../hooks/useMobileNavigation';
import type { useScopedMarketCohort } from '../../hooks/useMarketSummaries';
import type { ScopedMarketGeneration, ScopedMarketQuery, ScopedMarketRecord } from '../../types/marketUniverse';
import type { ExperienceMode } from '../../utils/navigation';
import { compareScopedFinancial, observedNumber, scopedFinancialValue, type ScopedFinancialSort } from '../../utils/marketSummaries';
import { marketUniverseKey } from '../../utils/marketUniverse';
import { Badge } from '../Badge';

export const lifecycleLabels: Record<NonNullable<ScopedMarketQuery['lifecycle']>, string> = {
  CHANGED: 'Any confirmed change', NEWLY_LISTED: 'New listing', DELISTED: 'Confirmed delisting',
  ASSET_INDEX_CHANGED: 'Asset index changed', PRECISION_CHANGED: 'Precision changed',
  COLLATERAL_CHANGED: 'Collateral changed', MARGIN_CHANGED: 'Margin changed', HALTED: 'Explicit halt',
  PAUSED: 'Explicit pause', TRADING_STATE_CHANGED: 'Trading state changed',
};

export const financialColumns: Record<ScopedFinancialSort, { label: string; unit?: '%' | 'compact'; starter?: true }> = {
  mark_price: { label: 'Mark / base', starter: true },
  funding_rate: { label: 'Hourly funding', unit: '%', starter: true },
  mark_change_vs_previous_day_percent: { label: 'Vs. previous day' },
  day_notional_volume: { label: 'Day notional', unit: 'compact' },
  open_interest_base: { label: 'Open interest · base' },
};

type Cohort = ReturnType<typeof useScopedMarketCohort>;

export function ScopedMarketResults({ records, selectedKey, restartRequired, mode, retained,
  cohort, generationFor, metadataSort, metadataDirection, financialSort, financialDirection, onDetails }: {
  records: ScopedMarketRecord[];
  selectedKey?: string;
  restartRequired: boolean;
  mode: ExperienceMode;
  retained: boolean;
  cohort: Cohort;
  generationFor: (record: ScopedMarketRecord) => ScopedMarketGeneration | undefined;
  metadataSort: ScopedMarketQuery['sort'];
  metadataDirection: ScopedMarketQuery['direction'];
  financialSort: ScopedFinancialSort | '';
  financialDirection: 'ASC' | 'DESC';
  onDetails: (record: ScopedMarketRecord) => void;
}) {
  const compact = useMobileNavigation();
  const unitsId = useId();
  const starter = mode === 'Starter';
  const financial = (Object.entries(financialColumns) as [ScopedFinancialSort, typeof financialColumns[ScopedFinancialSort]][])
    .filter(([, column]) => !starter || column.starter);
  const keyFor = (record: ScopedMarketRecord) => marketUniverseKey(record.metadata.identity);
  if (!records.length || restartRequired) return null;
  const sorted = !financialSort || retained ? records : [...records].sort((a, b) =>
    compareScopedFinancial(cohort.rows.get(keyFor(a)), cohort.rows.get(keyFor(b)),
      financialSort, financialDirection, cohort.current));

  const rows = sorted.map(record => {
    const data = record.metadata;
    const key = keyFor(record);
    const generation = generationFor(record);
    const listed = data.listed ? 'Listed' : 'Delisted';
    const verified = generation?.namespace_metadata_complete === true && data.metadata_status === 'EXCHANGE_VERIFIED';
    const restriction = record.trading_state === 'HALTED' ? 'Explicit halt' : record.trading_state === 'PAUSED' ? 'Explicit pause' : '';
    const research = !data.listed || record.research_payoff === 'UNSUPPORTED' ? 'Unsupported' : restriction ? 'Restricted' :
      verified ? 'Candidate · scenario required' : 'Evidence unavailable';
    const changes = record.changes.map(code => lifecycleLabels[code as keyof typeof lifecycleLabels] ?? code);
    const result = cohort.rows.get(key);
    const context = result?.context;
    const current = !!context && context.status === 'CURRENT' && cohort.current(context.valid_until);
    const age = current && context.observed_at ? Math.max(0, Math.floor((Date.now() - Date.parse(context.observed_at)) / 1000)) : null;
    const observation = age !== null ? `${age}s ago` : context?.status === 'STALE' || context?.status === 'CURRENT' ? 'Stale' :
      cohort.isFetching ? 'Updating' : context?.status === 'ERROR' ? 'Provider error' : 'Unavailable';
    const value = (field: ScopedFinancialSort) => {
      const number = scopedFinancialValue(result, field, cohort.current);
      const formatted = observedNumber(number, financialColumns[field].unit);
      return <span title={number ?? undefined}>{formatted}{number != null && field === 'mark_change_vs_previous_day_percent' ? '%' : ''}</span>;
    };
    const selected = selectedKey === key;
    const details = <button type="button" aria-label={`Details for ${data.source_coin}`} aria-pressed={selected}
      aria-controls={selected ? 'market-explorer-details' : undefined} disabled={!generation} onClick={() => onDetails(record)}>Details</button>;
    const venue = <>{data.identity.dex || 'Core'} · {data.identity.instrument_type === 'CORE_PERP' ? 'Core perpetual' : 'HIP-3 perpetual'}</>;
    return { key, data, venue, listed, verified, research, restriction, changes, observation, value, details, selected };
  });
  return <>
    <p className="muted explorerUnits" id={unitsId}>{retained ? 'Open Details to observe a market from retained scopes.' :
      'Financial sorting uses this page’s current observations in as-reported units. Quote denominations are unverified. Open interest uses instrument-specific base units.'}</p>
    {compact ? <div className="explorerCards">{rows.map(row => <article key={row.key} className="explorerCard" data-selected={row.selected}>
      <div className="explorerCardHead"><h3>{row.data.source_coin}</h3><Badge tone={row.verified ? 'good' : 'neutral'}>
        {row.verified ? 'Current metadata' : 'Metadata unavailable'}
      </Badge></div>
      <p className="explorerContext">{row.venue} · {row.listed}{row.restriction && ` · ${row.restriction}`}</p>
      <dl className="explorerMetrics">{financial.map(([field, column]) => <div key={field}>
        <dt>{column.label}</dt><dd>{row.value(field)}</dd>
      </div>)}</dl>
      <p className="explorerContext">{row.research}{!starter && ` · Observation ${row.observation.toLowerCase()}`}</p>
      {row.changes.length > 0 && <p className="explorerContext">{row.changes.join(' · ')}</p>}
      <div className="explorerCardActions">{row.details}</div>
    </article>)}</div> : <div className="tableWrap explorerTable" role="region" aria-label="Scoped market results" tabIndex={0}>
      <table aria-label="Market results" aria-describedby={unitsId}>
        <thead><tr>
          <th scope="col" aria-sort={!financialSort && !metadataSort ? (metadataDirection === 'DESC' ? 'descending' : 'ascending') : undefined}>Market</th>
          <th scope="col">Listing &amp; metadata</th>
          {financial.map(([field, column]) => <th key={field} scope="col" className="explorerNumber"
            aria-sort={financialSort === field ? (financialDirection === 'ASC' ? 'ascending' : 'descending') : undefined}>{column.label}</th>)}
          {!starter && <th scope="col">Observation</th>}
          <th scope="col">Research readiness</th>
          {!starter && <th scope="col">Lifecycle</th>}
          <th scope="col">Details</th>
        </tr></thead>
        <tbody>{rows.map(row => <tr key={row.key} data-selected={row.selected}>
          <th scope="row"><strong>{row.data.source_coin}</strong><small>{row.venue}</small></th>
          <td>{row.listed} <small>{row.verified ? 'Current' : 'Unavailable'}{row.restriction && ` · ${row.restriction}`}</small></td>
          {financial.map(([field]) => <td className="explorerNumber" key={field}>{row.value(field)}</td>)}
          {!starter && <td>{row.observation}</td>}
          <td>{row.research}</td>
          {!starter && <td>{row.changes.length ? row.changes.join(' · ') : '—'}</td>}
          <td>{row.details}</td>
        </tr>)}</tbody>
      </table>
    </div>}
  </>;
}

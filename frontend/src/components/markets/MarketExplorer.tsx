import { compareDecimal } from '../../utils/format';
import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { generalizedDiscoveryQuery, useGeneralizedMarketSelection } from '../../stores/researchMarkets';
import { marketCatalogDeadline, marketResearchAvailability, marketUniverseKey, matchesMarketResearchHandoff } from '../../utils/marketUniverse';
import { workspaceHref } from '../../utils/navigation';
import { useMarketSummaries, useScopedMarketObservation } from '../../hooks/useMarketSummaries';
import { useScopedMarketPages } from '../../hooks/useScopedMarketPages';
import { observedNumber, type MarketSummary } from '../../utils/marketSummaries';
import type { MarketUniverseEligibility, MarketUniverseMetadata, ScopedMarketGeneration } from '../../types/marketUniverse';
import { Badge } from '../Badge';
import { Panel, StatusBanner } from '../TerminalPrimitives';
import { ScopedObservedMarketSummary } from './ObservedMarketSummary';

const pageSize = 12;
const emptyFilters = { search: '', venue: '', listing: '', metadata: '', research: '' };
const availabilityLabels = {
  'check-required': 'PAPER check required',
  unsupported: 'Unsupported',
  unavailable: 'Evidence unavailable',
};

const sorts = {
  alphabetical: 'Symbol',
  day_notional_volume: '24h volume',
  funding_rate: 'Hourly funding',
  mark_price: 'Mark price',
} as const;
type Sort = keyof typeof sorts;
type ExplorerRow = {
  record: MarketUniverseMetadata;
  key: string;
  fingerprint: string;
  decision?: MarketUniverseEligibility;
  research: keyof typeof availabilityLabels;
  tradingState?: 'UNKNOWN' | 'DELISTED' | 'HALTED' | 'PAUSED';
  researchPayoff?: 'LINEAR_HYPOTHETICAL' | 'UNSUPPORTED';
};

const metadataSources = {
  OFFICIAL_SDK_CORE_META: 'Hyperliquid Core metadata',
  OFFICIAL_SDK_HIP3_META: 'Hyperliquid HIP-3 metadata',
};

function sourceStatus(row: MarketSummary | undefined, current: boolean, loading: boolean, fresh: boolean, error?: string) {
  if (!fresh) return 'Stale catalog';
  if (error) return error;
  if (loading) return 'Updating';
  if (!row) return 'Unavailable';
  if (row.error === 'CATALOG_CHANGED') return 'Catalog changed · refresh discovery';
  if (row.error === 'CAPACITY') return 'Unavailable · namespace budget';
  if (row.error === 'RATE_LIMITED') return 'Provider rate limit';
  if (row.error === 'TIMEOUT') return 'Provider timeout';
  if (row.status === 'ERROR') return `Provider error · ${row.error?.toLowerCase().replaceAll('_', ' ')}`;
  if (row.status === 'CURRENT') return current ? 'Current' : 'Stale';
  return row.status[0] + row.status.slice(1).toLowerCase();
}

export function MarketExplorer() {
  const [dex, setDex] = useState<string | null>('');
  const researchCatalog = dex === null;
  const discovery = useQuery({ ...generalizedDiscoveryQuery, enabled: researchCatalog });
  const scoped = useScopedMarketPages(dex, pageSize);
  const launch = useGeneralizedMarketSelection(state => state.select);
  const catalog = researchCatalog ? discovery.data : undefined;
  const marketPage = scoped.markets.data;
  const [filters, setFilters] = useState(emptyFilters);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState('');
  const [scopedSelection, setScopedSelection] = useState<{ row: ExplorerRow; generation: ScopedMarketGeneration }>();
  const [launchError, setLaunchError] = useState(false);
  const [sort, setSort] = useState<Sort>('alphabetical');
  const [, tick] = useState(0);
  const catalogDeadline = marketCatalogDeadline(catalog);
  const refreshDiscovery = discovery.refetch;
  const fresh = researchCatalog ? !discovery.isError && Date.now() < catalogDeadline :
    !scoped.restartRequired && marketPage?.generation != null;
  useEffect(() => {
    if (!catalogDeadline || discovery.isError) return;
    const check = () => {
      tick(previous => previous + 1);
      if (!document.hidden && Date.now() >= catalogDeadline) void refreshDiscovery({ cancelRefetch: false });
    };
    const timer = window.setTimeout(check, Math.max(0, catalogDeadline - Date.now()));
    document.addEventListener('visibilitychange', check);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', check);
    };
  }, [catalogDeadline, discovery.isError, refreshDiscovery]);
  const records = useMemo<ExplorerRow[]>(() => {
    if (!researchCatalog) return (marketPage?.records ?? []).map(row => ({
      record: row.metadata, key: marketUniverseKey(row.metadata.identity), fingerprint: row.metadata_fingerprint,
      research: 'unavailable', tradingState: row.trading_state, researchPayoff: row.research_payoff,
    }));
    if (!catalog?.catalog) return [];
    return catalog.catalog.records.map((record, index) => ({
      record, key: marketUniverseKey(record.identity), decision: catalog.eligibility[index],
      fingerprint: catalog.eligibility[index].metadata_fingerprint,
      research: marketResearchAvailability(catalog, index, fresh),
    }));
  }, [catalog, fresh, marketPage, researchCatalog]);
  const filtered = useMemo(() => {
    const query = filters.search.trim().toLowerCase();
    const matches = records.filter(({ record, research }) =>
      (!query || [record.source_coin, record.identity.dex || 'core', record.identity.instrument_name]
        .some(value => value.toLowerCase().includes(query))) &&
      (!filters.venue || record.identity.instrument_type === filters.venue) &&
      (!filters.listing || record.listed === (filters.listing === 'listed')) &&
      (!filters.metadata || (fresh && record.metadata_status === 'EXCHANGE_VERIFIED') === (filters.metadata === 'verified')) &&
      (!filters.research || research === filters.research));
    return researchCatalog ? matches.sort((a, b) => a.record.source_coin.localeCompare(b.record.source_coin)) : matches;
  }, [records, filters, fresh, researchCatalog]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pageCount - 1);
  const visible = researchCatalog ? filtered.slice(current * pageSize, (current + 1) * pageSize) : filtered;
  const scopedSelectedRow = scopedSelection && records.find(row => row.key === scopedSelection.row.key);
  const scopedSelectionChanged = !!scopedSelection &&
    ((!!scoped.marketGenerationId && scoped.marketGenerationId !== scopedSelection.generation.generation_id) ||
      (!!scopedSelectedRow && scopedSelectedRow.fingerprint !== scopedSelection.row.fingerprint));
  useEffect(() => {
    if (scopedSelectionChanged) setScopedSelection(undefined);
  }, [scopedSelectionChanged]);
  const scopedDetail = !researchCatalog && !scoped.restartRequired && !scopedSelectionChanged &&
    scopedSelection?.generation.generation_id === scoped.marketGenerationId ? scopedSelection : undefined;
  const observationSelection = scopedDetail ? {
    generation: scopedDetail.generation, metadata: scopedDetail.row.record, metadataFingerprint: scopedDetail.row.fingerprint,
  } : null;
  const scopedObservation = useScopedMarketObservation(observationSelection, scoped.attempt);
  const restartRequired = scoped.restartRequired || scopedObservation.restartRequired;
  const retireGeneration = scoped.retireGeneration;
  const retiredGeneration = scopedObservation.restartRequired ? scopedDetail?.generation.generation_id : undefined;
  useEffect(() => {
    if (retiredGeneration) retireGeneration(retiredGeneration);
  }, [retireGeneration, retiredGeneration]);
  const detail = researchCatalog ? records.find(row => row.key === selected) :
    restartRequired ? undefined : scopedDetail?.row;
  const requested = detail && !visible.some(row => row.key === selected) ? [...visible, detail] : visible;
  const observations = useMarketSummaries(catalog?.catalog_fingerprint ? {
    catalogFingerprint: catalog.catalog_fingerprint,
    network: catalog.network,
    markets: requested.map(({ key, record, fingerprint }) => ({
      key, metadataFingerprint: fingerprint, universeIndex: record.universe_index, listed: record.listed,
    })),
  } : null, fresh);
  const detailSummary = observations.rows.get(selected);
  const detailCurrent = discovery.isFetching ? undefined : observations.current(detailSummary);
  const displayed = sort === 'alphabetical' ? visible : [...visible].sort((a, b) => {
    const first = observations.current(observations.rows.get(a.key))?.[sort];
    const second = observations.current(observations.rows.get(b.key))?.[sort];
    if (first == null) return second == null ? 0 : 1;
    return second == null ? -1 : compareDecimal(second, first);
  });
  function filter(name: keyof typeof emptyFilters, value: string) {
    setFilters(previous => ({ ...previous, [name]: value }));
    setPage(0);
  }
  function changeScope(value: string) {
    setDex(value === 'research' ? null : value.slice(4));
    setSelected('');
    setScopedSelection(undefined);
    setLaunchError(false);
    setFilters(emptyFilters);
    setSort('alphabetical');
    setPage(0);
    scoped.resetMarkets();
  }
  function restartDiscovery() {
    setLaunchError(false);
    if (researchCatalog) {
      void discovery.refetch();
    } else {
      setScopedSelection(undefined);
      scoped.restart();
    }
  }
  function selectDetails(row: ExplorerRow) {
    if (researchCatalog) {
      setSelected(selected === row.key ? '' : row.key);
    } else if (marketPage?.generation) {
      setScopedSelection(detail?.key === row.key ? undefined : { row, generation: marketPage.generation });
    }
  }
  function openResearch(row: ExplorerRow) {
    const handoff = {
      key: row.key,
      catalogFingerprint: catalog?.catalog_fingerprint ?? '',
      metadataFingerprint: row.fingerprint,
    };
    if (discovery.isError || discovery.isFetching || !matchesMarketResearchHandoff(catalog, handoff)) {
      setLaunchError(true);
      return;
    }
    launch(handoff);
    window.location.hash = workspaceHref('paper');
  }

  const scopedResearchCandidate = !!observationSelection && !!detail && !restartRequired &&
    observationSelection.generation.namespace_metadata_complete === true &&
    detail.record.listed && detail.record.metadata_status === 'EXCHANGE_VERIFIED' &&
    detail.tradingState === 'UNKNOWN' && detail.researchPayoff !== 'UNSUPPORTED';

  function openScopedResearch() {
    if (!scopedResearchCandidate || !observationSelection || !detail ||
        Date.now() >= Date.parse(observationSelection.generation.expires_at)) {
      setLaunchError(true);
      return;
    }
    launch({ key: detail.key, selection: observationSelection, observation: scopedObservation.result });
    window.location.hash = workspaceHref('paper');
  }

  const namespacePage = scoped.namespaces.data;
  const inventoryStatus = scoped.inventory.data?.status;
  const marketLoading = !scoped.restartRequired && (scoped.inventory.isFetching || scoped.markets.isFetching);
  const refreshing = researchCatalog ? discovery.isFetching : marketLoading;
  const namespace = dex || 'Core';
  const scopeNetwork = marketPage?.network ?? namespacePage?.network ?? scoped.inventory.data?.network;
  const namespaces = namespacePage?.records.filter(row => row.dex !== '') ?? [];
  const marketCount = marketPage?.total_count;
  const inventoryCount = namespacePage?.total_count;
  const unavailable = scoped.markets.isError || marketPage?.status === 'UNAVAILABLE';

  return <div className="stack marketExplorer">
    <div className="experienceIntro">
      <div>
        <h1>Market Explorer</h1>
        <p>Browse Hyperliquid Core and HIP-3 perpetuals. Open market details to prepare a hypothetical PAPER scenario.</p>
      </div>
      <div className="explorerCardActions">
        <button type="button" disabled={refreshing} onClick={restartDiscovery}>
          {researchCatalog ? 'Refresh discovery' : 'Restart discovery'}
        </button>
        {researchCatalog && <button type="button" className="primary" disabled={!fresh || !requested.length || observations.isFetching}
          onClick={observations.refresh}>Refresh observations</button>}
        {!researchCatalog && detail && <button type="button" disabled={scopedObservation.isFetching}
          onClick={scopedObservation.refresh}>Refresh public observations</button>}
      </div>
    </div>
    <Panel title="Discovered markets" meta={researchCatalog ? catalog?.network : scopeNetwork}>
      <div className="explorerFilters explorerScope">
        <label>Namespace<select value={researchCatalog ? 'research' : `dex:${dex}`} onChange={event => changeScope(event.target.value)}>
          <option value="dex:">Core</option>
          {dex && !namespaces.some(row => row.dex === dex) && <option value={`dex:${dex}`}>{dex}</option>}
          {namespaces.map(row => <option value={`dex:${row.dex}`} key={row.dex}>
            {row.dex}{row.status === 'CONFLICT' ? ' (conflicting identity)' : ''}
          </option>)}
          <option value="research">All (research catalog)</option>
        </select></label>
        {!researchCatalog && (scoped.inventoryPage > 1 || scoped.canAdvanceInventory) &&
          <nav className="explorerPagination" aria-label="Namespace inventory pages">
            <button type="button" disabled={scoped.inventoryPage === 1 || scoped.restartRequired}
              onClick={scoped.previousInventory}>Previous namespaces</button>
            <span role="status">{scoped.namespaces.isFetching ? 'Loading namespaces…' :
              `Namespace page ${scoped.inventoryPage} · ${inventoryCount == null
                ? 'Namespace total unknown' : `${inventoryCount.toLocaleString()} namespaces`}`}</span>
            <button type="button" disabled={!scoped.canAdvanceInventory || scoped.namespaces.isFetching}
              onClick={scoped.advanceInventory}>Next namespaces</button>
          </nav>}
      </div>
      <div className={researchCatalog ? 'explorerFilters' : 'explorerFilters explorerPageFilters'}>
        <label>{researchCatalog ? 'Market or DEX' : 'Market on this page'}<input type="search" placeholder="Symbol or DEX" value={filters.search}
          onChange={event => filter('search', event.target.value)} /></label>
        {researchCatalog && <label>Instrument type<select value={filters.venue} onChange={event => filter('venue', event.target.value)}>
          <option value="">All instruments</option><option value="CORE_PERP">Core</option><option value="HIP3_PERP">HIP-3</option>
        </select></label>}
        <label>{researchCatalog ? 'Listing' : 'Listing on this page'}<select value={filters.listing} onChange={event => filter('listing', event.target.value)}>
          <option value="">All listings</option><option value="listed">Listed</option><option value="delisted">Delisted</option>
        </select></label>
        {researchCatalog && <>
        <label>Metadata<select value={filters.metadata} onChange={event => filter('metadata', event.target.value)}>
          <option value="">All metadata</option><option value="verified">Current</option><option value="stale">Stale or unavailable</option>
        </select></label>
        <label>Research<select value={filters.research} onChange={event => filter('research', event.target.value)}>
          <option value="">All research states</option>
          {Object.entries(availabilityLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <label>Sort by<select value={sort} onChange={event => setSort(event.target.value as Sort)}>
          {Object.entries(sorts).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select></label>
        </>}
        <button type="button" onClick={() => { setFilters(emptyFilters); setPage(0); }}>Clear filters</button>
      </div>
      {researchCatalog ? <p role="status" aria-live="polite">{discovery.isFetching ? 'Refreshing discovery metadata…' :
        `${filtered.length.toLocaleString()} of ${records.length.toLocaleString()} discovered markets`}</p> :
        <p role="status" aria-live="polite">{marketLoading ? 'Loading scoped discovery…' :
          `${filtered.length.toLocaleString()} of ${records.length.toLocaleString()} markets on this page · ${marketCount == null
            ? `Market total for ${namespace} unknown` : `${marketCount.toLocaleString()} total in ${namespace}`}`}</p>}
      {!researchCatalog && restartRequired && <StatusBanner tone="bad">
        Discovery generation expired or is unavailable. Restart discovery to continue.
      </StatusBanner>}
      {!researchCatalog && !restartRequired && <>
        {(scoped.namespaces.isError || namespacePage?.status === 'UNAVAILABLE' || inventoryStatus === 'UNAVAILABLE') &&
          <StatusBanner>Namespace inventory unavailable. The total number of namespaces is unknown.</StatusBanner>}
        {(namespacePage?.status === 'PARTIAL' || inventoryStatus === 'PARTIAL') &&
          <StatusBanner>Namespace inventory is partial. Other namespaces may be missing.</StatusBanner>}
        {unavailable && <StatusBanner tone="bad">Market metadata for {namespace} is unavailable.</StatusBanner>}
        {marketPage?.status === 'PARTIAL' && marketPage.generation?.records_complete === false &&
          <StatusBanner>Market discovery for {namespace} is partial. Some records may be missing.</StatusBanner>}
      </>}
      {researchCatalog && discovery.isError && <StatusBanner tone="bad">Discovery could not be loaded. Refresh discovery to try again.</StatusBanner>}
      {researchCatalog && !discovery.isError && catalog && !fresh && <StatusBanner>
        {catalog.availability === 'AVAILABLE' ? 'Catalog evidence expired.' :
          `Discovery is ${catalog.availability.toLowerCase()}.`} Research requires a current catalog.
      </StatusBanner>}
      {launchError && <StatusBanner tone="bad">The selection is out of date. Refresh discovery and select it again.</StatusBanner>}
      {researchCatalog && <p className="muted">Hyperliquid public observations are informational. The 24h mark comparison uses the provider’s previous-day reference. Financial sorting covers current observations on this page, in as-reported units.</p>}
      {detail && <section className="explorerSelection" aria-label="Selected market details">
        <h3>{detail.record.source_coin} details</h3>
        <dl className="researchDetails">
          <div><dt>Canonical market</dt><dd><code>{detail.key}</code></dd></div>
          {researchCatalog && <>
            <div><dt>Mark price</dt><dd title={detailCurrent?.mark_price ?? undefined}>{observedNumber(detailCurrent?.mark_price)}</dd></div>
            <div><dt>Funding / hour</dt><dd>{observedNumber(detailCurrent?.funding_rate, '%')}</dd></div>
            <div><dt>Funding interval</dt><dd>1 hour</dd></div>
          </>}
          <div><dt>Observed metadata</dt><dd><time dateTime={detail.record.observed_at}>{detail.record.observed_at}</time></dd></div>
          <div><dt>Metadata source</dt><dd>{metadataSources[detail.record.metadata_source] ?? 'Unavailable'}</dd></div>
          {researchCatalog ? <div><dt>Catalog fingerprint</dt><dd><code>{catalog?.catalog_fingerprint}</code></dd></div> :
            <div><dt>Discovery generation</dt><dd><code>{scopedSelection?.generation.generation_id}</code></dd></div>}
          <div><dt>Size precision</dt><dd>{detail.record.sz_decimals} decimals</dd></div>
          <div><dt>Metadata status</dt><dd>{fresh ? detail.record.metadata_status : 'STALE'}</dd></div>
          <div><dt>Metadata fingerprint</dt><dd><code>{detail.fingerprint}</code></dd></div>
          {detail.tradingState && <div><dt>Reported trading state</dt><dd>{detail.tradingState.replaceAll('_', ' ').toLowerCase()}</dd></div>}
          {researchCatalog && <>
          <div><dt>Observation status</dt><dd>{sourceStatus(detailSummary, !!detailCurrent, discovery.isFetching || observations.isFetching, fresh, observations.error)}</dd></div>
          <div><dt>Observation source</dt><dd>Hyperliquid public Info · metaAndAssetCtxs</dd></div>
          {detailSummary?.observed_at && <div><dt>Server receipt time</dt><dd><time dateTime={detailSummary.observed_at}>{detailSummary.observed_at}</time></dd></div>}
          <div><dt>Provider event time</dt><dd>Unavailable</dd></div>
          <div><dt>Price units</dt><dd>Provider quote per base · denomination not independently verified</dd></div>
          <div><dt>Volume units</dt><dd>Provider notional quote · denomination unverified</dd></div>
          <div><dt>Oracle price</dt><dd>{observedNumber(detailCurrent?.oracle_price)}</dd></div>
          <div><dt>Previous-day reference</dt><dd>{observedNumber(detailCurrent?.previous_day_price)}</dd></div>
          <div><dt>Mark / oracle basis</dt><dd>Unavailable · compatible denominations unverified</dd></div>
          {detailSummary?.observation_fingerprint && <div><dt>Observation fingerprint</dt><dd><code>{detailSummary.observation_fingerprint}</code></dd></div>}
          {!!detailSummary?.limitations.length && <div><dt>Source limitations</dt><dd>{detailSummary.limitations.join(' · ')}</dd></div>}
          <div><dt>Discovery decision</dt><dd>{detail.decision?.reason.replaceAll('_', ' ').toLowerCase()}</dd></div>
          </>}
        </dl>
        {!researchCatalog && <>
          <div className="explorerCardActions">
            <button type="button" className="primary" disabled={!scopedResearchCandidate} onClick={openScopedResearch}>
              Open Research for {detail.record.source_coin}
            </button>
          </div>
          <ScopedObservedMarketSummary observation={scopedObservation} />
        </>}
      </section>}
      {filtered.length === 0 && !refreshing &&
        (researchCatalog ? !discovery.isError : marketPage != null && !unavailable && !scoped.restartRequired) && <p>
        {records.length ? 'No markets match your filters.' : 'No market records are available.'}
      </p>}
      <div className="explorerCards">
        {displayed.map(row => {
          const { record, key, research } = row;
          const core = record.identity.instrument_type === 'CORE_PERP';
          const observed = observations.rows.get(key);
          const live = observations.current(observed);
          const status = record.listed ? sourceStatus(observed, !!live, observations.isFetching, fresh, observations.error) : 'Unsupported';
          const age = live?.observed_at ? Math.max(0, Math.floor((Date.now() - Date.parse(live.observed_at)) / 1000)) : null;
          return <article key={key} className="explorerCard">
            <div className="explorerCardHead">
              <h3>{record.source_coin}</h3><Badge tone={core ? 'blue' : 'neutral'}>{core ? 'Core' : 'HIP-3'}</Badge>
            </div>
            <p className="explorerContext">{record.identity.dex || 'Core'} · {record.identity.network === 'MAINNET' ? 'Mainnet' : 'Testnet'} · {record.listed ? 'Listed' : 'Delisted'}</p>
            {researchCatalog && <><dl className="explorerMetrics">
              <div className="explorerMark"><dt>Mark price</dt><dd title={live?.mark_price ?? undefined}>{observedNumber(live?.mark_price)}</dd></div>
              <div><dt>vs. previous-day ref.</dt><dd>{live?.mark_change_vs_previous_day_percent == null ? 'Unavailable' :
                `${observedNumber(live.mark_change_vs_previous_day_percent)}%`}</dd></div>
              <div><dt>Funding / hour</dt><dd>{observedNumber(live?.funding_rate, '%')}</dd></div>
              <div><dt>24h notional volume</dt><dd>{observedNumber(live?.day_notional_volume, 'compact')}</dd></div>
              <div><dt>Open interest · base</dt><dd>{observedNumber(live?.open_interest_base)}</dd></div>
            </dl>
            <p className="explorerObservation"><Badge tone={live ? 'good' : 'neutral'}>{status}</Badge>
              {age !== null && <span>Public Info · {age}s ago</span>}
            </p></>}
            <p className="explorerContext">{metadataSources[record.metadata_source] ?? 'Metadata unavailable'} · {
              fresh && record.metadata_status === 'EXCHANGE_VERIFIED' ? 'Current' : 'Stale'}<br />
              {researchCatalog ? availabilityLabels[research] : 'Scoped discovery'}</p>
            <div className="explorerCardActions">
              <button type="button" aria-label={`Details for ${record.source_coin}`} aria-pressed={detail?.key === key}
                disabled={!researchCatalog && scoped.restartRequired} onClick={() => selectDetails(row)}>Details</button>
              {researchCatalog && <button type="button" className="primary" aria-label={`Open Research for ${record.source_coin}`}
                disabled={discovery.isFetching || research !== 'check-required'}
                onClick={() => openResearch(row)}>Open Research</button>}
            </div>
          </article>;
        })}
      </div>
      {researchCatalog && pageCount > 1 && <nav className="explorerPagination" aria-label="Market results pages">
        <button type="button" disabled={current === 0} onClick={() => setPage(current - 1)}>Previous</button>
        <span role="status">Page {current + 1} of {pageCount}</span>
        <button type="button" disabled={current + 1 === pageCount} onClick={() => setPage(current + 1)}>Next</button>
      </nav>}
      {!researchCatalog && (scoped.marketPage > 1 || scoped.canAdvanceMarkets) &&
        <nav className="explorerPagination" aria-label="Market results pages">
          <button type="button" disabled={scoped.marketPage === 1 || scoped.restartRequired} onClick={scoped.previousMarkets}>Previous</button>
          <span role="status">Page {scoped.marketPage}{marketCount == null ? '' : ` of ${Math.max(1, Math.ceil(marketCount / pageSize))}`}</span>
          <button type="button" disabled={!scoped.canAdvanceMarkets || marketLoading} onClick={scoped.advanceMarkets}>Next</button>
        </nav>}
    </Panel>
  </div>;
}

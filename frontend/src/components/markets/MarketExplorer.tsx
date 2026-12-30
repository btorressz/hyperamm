import { compareDecimal } from '../../utils/format';
import { useEffect, useId, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { generalizedDiscoveryQuery, useGeneralizedMarketSelection } from '../../stores/researchMarkets';
import { marketCatalogDeadline, marketResearchAvailability, marketUniverseKey, matchesMarketResearchHandoff } from '../../utils/marketUniverse';
import { workspaceHref } from '../../utils/navigation';
import { useMarketSummaries, useScopedMarketCohort, useScopedMarketObservation } from '../../hooks/useMarketSummaries';
import { useScopedMarketPages } from '../../hooks/useScopedMarketPages';
import { observedNumber, type MarketSummary, type ScopedFinancialSort } from '../../utils/marketSummaries';
import { useDisplayStore } from '../../stores/display';
import type { MarketUniverseEligibility, MarketUniverseMetadata, ScopedMarketQuery, ScopedMarketRecord,
  ScopedObservationSelection } from '../../types/marketUniverse';
import { Badge } from '../Badge';
import { Metrics, Panel, StatusBanner } from '../TerminalPrimitives';
import { ScopedMarketDetails } from './ScopedMarketDetails';
import { ScopedMarketResults, financialColumns, lifecycleLabels } from './ScopedMarketResults';

const pageSize = 12;
const searchLimit = 128;
const searchSyntax = /^[A-Za-z0-9._: -]*$/;
const exactIdentity = /^HYPERLIQUID:(MAINNET|TESTNET):(CORE_PERP::|HIP3_PERP:[A-Za-z0-9][A-Za-z0-9._-]{0,31}:)[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const emptyScopedFilters: ScopedMarketQuery = {};
const unknown = 'Unknown';
const count = (value: number | null | undefined) => value?.toLocaleString() ?? unknown;

type ExplorerScope = 'research' | 'retained' | `dex:${string}`;
type PageCapability = '' | 'OBSERVED' | 'SCENARIO_REQUIRED' | 'OPERATIONAL_RESTRICTION';
type SelectedScopedMarket = { record: ScopedMarketRecord; selection: ScopedObservationSelection };

function useDebouncedSearch(value: string) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), 250);
    return () => window.clearTimeout(timer);
  }, [value]);
  return value ? debounced : '';
}

function evidenceAge(date: string): string {
  const seconds = Math.max(0, Math.floor((Date.now() - Date.parse(date)) / 1000));
  return seconds < 60 ? `${seconds}s ago` : `${Math.floor(seconds / 60)}m ago`;
}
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
  const [scope, setScope] = useState<ExplorerScope>('dex:');
  const researchCatalog = scope === 'research';
  const retained = scope === 'retained';
  const dex = researchCatalog ? null : scope.startsWith('dex:') ? scope.slice(4) : '';
  const mode = useDisplayStore(state => state.experienceMode);
  const [namespaceSearch, setNamespaceSearch] = useState('');
  const [scopedSearch, setScopedSearch] = useState('');
  const [scopedFilters, setScopedFilters] = useState<ScopedMarketQuery>(emptyScopedFilters);
  const namespaceInput = namespaceSearch.trim().toLowerCase();
  const marketInput = scopedSearch.trim();
  const validNamespaceSearch = searchSyntax.test(namespaceInput);
  const validMarketSearch = searchSyntax.test(marketInput);
  const debouncedNamespace = useDebouncedSearch(validNamespaceSearch ? namespaceInput : '');
  const marketSearchTerm = validMarketSearch ? (exactIdentity.test(marketInput) ? marketInput : marketInput.toLowerCase()) : '';
  const debouncedMarket = useDebouncedSearch(marketSearchTerm);
  const marketSearch = exactIdentity.test(debouncedMarket) ? { exactIdentity: debouncedMarket } : { search: debouncedMarket || undefined };
  const scoped = useScopedMarketPages(dex, pageSize, debouncedNamespace, { ...scopedFilters, ...marketSearch }, retained ? 'RETAINED' : undefined);
  const discovery = useQuery({ ...generalizedDiscoveryQuery, enabled: researchCatalog });
  const launch = useGeneralizedMarketSelection(state => state.select);
  const catalog = researchCatalog ? discovery.data : undefined;
  const marketPage = scoped.markets.data;
  const [filters, setFilters] = useState(emptyFilters);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState('');
  const [scopedSelection, setScopedSelection] = useState<SelectedScopedMarket>();
  const [launchError, setLaunchError] = useState(false);
  const [sort, setSort] = useState<Sort>('alphabetical');
  const [financialSort, setFinancialSort] = useState<ScopedFinancialSort | ''>('');
  const [financialDirection, setFinancialDirection] = useState<'ASC' | 'DESC'>('DESC');
  const [pageCapability, setPageCapability] = useState<PageCapability>('');
  const [, tick] = useState(0);
  const searchHelpId = useId();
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
    if (!catalog?.catalog) return [];
    return catalog.catalog.records.map((record, index) => ({
      record, key: marketUniverseKey(record.identity), decision: catalog.eligibility[index],
      fingerprint: catalog.eligibility[index].metadata_fingerprint,
      research: marketResearchAvailability(catalog, index, fresh),
    }));
  }, [catalog, fresh]);
  const filtered = useMemo(() => {
    const query = filters.search.trim().toLowerCase();
    const matches = records.filter(({ record, research }) =>
      (!query || [record.source_coin, record.identity.dex || 'core', record.identity.instrument_name]
        .some(value => value.toLowerCase().includes(query))) &&
      (!filters.venue || record.identity.instrument_type === filters.venue) &&
      (!filters.listing || record.listed === (filters.listing === 'listed')) &&
      (!filters.metadata || (fresh && record.metadata_status === 'EXCHANGE_VERIFIED') === (filters.metadata === 'verified')) &&
      (!filters.research || research === filters.research));
    return matches.sort((a, b) => a.record.source_coin.localeCompare(b.record.source_coin));
  }, [records, filters, fresh]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pageCount - 1);
  const visible = filtered.slice(current * pageSize, (current + 1) * pageSize);
  const awaitingMarketSearch = debouncedMarket !== marketSearchTerm;
  const scopedRecords = validMarketSearch && !awaitingMarketSearch ? marketPage?.records ?? [] : [];
  function generationFor(record: ScopedMarketRecord) {
    if (retained) return scoped.searchedScopes?.find(item => item.dex === record.metadata.identity.dex);
    return scoped.marketGeneration ?? undefined;
  }
  const scopedSelectionChanged = !!scopedSelection && (
    generationFor(scopedSelection.record)?.generation_id !== scopedSelection.selection.generation.generation_id ||
    scopedRecords.some(row => marketUniverseKey(row.metadata.identity) === marketUniverseKey(scopedSelection.record.metadata.identity) &&
      row.metadata_fingerprint !== scopedSelection.record.metadata_fingerprint)
  );
  useEffect(() => {
    if (scopedSelectionChanged) setScopedSelection(undefined);
  }, [scopedSelectionChanged]);
  const scopedDetail = !researchCatalog && !scoped.restartRequired && !scopedSelectionChanged ? scopedSelection : undefined;
  const observationSelection = scopedDetail?.selection ?? null;
  const scopedObservation = useScopedMarketObservation(observationSelection, scoped.attempt);
  const cohort = useScopedMarketCohort(!retained && !scoped.restartRequired && scoped.marketGeneration ?
    scopedRecords.filter(record => record.metadata.listed).map(record => ({
      generation: scoped.marketGeneration!, metadata: record.metadata, metadataFingerprint: record.metadata_fingerprint,
    })) : [], scoped.attempt);
  const activePageCapability = mode !== 'Starter' && !retained ? pageCapability : '';
  const displayScopedRecords = activePageCapability ? scopedRecords.filter(record => {
    const capability = cohort.rows.get(marketUniverseKey(record.metadata.identity))?.capability;
    if (!capability || !cohort.current(capability.valid_until)) return false;
    if (activePageCapability === 'SCENARIO_REQUIRED') return capability.readiness.scenario === 'REQUIRED';
    if (activePageCapability === 'OPERATIONAL_RESTRICTION') return capability.decisions.OPERATIONAL_ELIGIBLE.status === 'RESTRICTED';
    const observed = capability.decisions.OBSERVED;
    return observed.status === 'AVAILABLE' && cohort.current(observed.valid_until);
  }) : scopedRecords;
  const restartRequired = scoped.restartRequired || scopedObservation.restartRequired || cohort.restartRequired;
  const retireGeneration = scoped.retireGeneration;
  const retiredGeneration = scopedObservation.restartRequired ? observationSelection?.generation.generation_id :
    cohort.restartRequired ? scoped.marketGeneration?.generation_id : undefined;
  useEffect(() => {
    if (retiredGeneration) retireGeneration(retiredGeneration);
  }, [retireGeneration, retiredGeneration]);
  const detail = records.find(row => row.key === selected);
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
  function changeScope(value: ExplorerScope) {
    setScope(value);
    setSelected('');
    setScopedSelection(undefined);
    setLaunchError(false);
    setFilters(emptyFilters);
    setScopedSearch('');
    setScopedFilters(emptyScopedFilters);
    setSort('alphabetical');
    setFinancialSort('');
    setPageCapability('');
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
  function selectScopedDetails(record: ScopedMarketRecord) {
    const generation = generationFor(record);
    const key = marketUniverseKey(record.metadata.identity);
    if (!generation || restartRequired) return;
    setLaunchError(false);
    if (observationSelection && key === marketUniverseKey(observationSelection.metadata.identity)) {
      setScopedSelection(undefined);
      return;
    }
    setScopedSelection({ record, selection: { generation, metadata: record.metadata, metadataFingerprint: record.metadata_fingerprint } });
  }
  useEffect(() => {
    if (!observationSelection) return;
    document.getElementById('market-explorer-details')?.focus();
  }, [observationSelection]);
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

  const scopedRecord = scopedDetail?.record;
  const scopedResearchCandidate = !!observationSelection && !!scopedRecord && !restartRequired &&
    observationSelection.generation.namespace_metadata_complete === true &&
    scopedRecord.metadata.listed && scopedRecord.metadata.metadata_status === 'EXCHANGE_VERIFIED' &&
    scopedRecord.trading_state === 'UNKNOWN' && scopedRecord.research_payoff !== 'UNSUPPORTED';

  function openScopedResearch() {
    if (!scopedResearchCandidate || !observationSelection ||
        Date.now() >= Date.parse(observationSelection.generation.expires_at)) {
      setLaunchError(true);
      return;
    }
    launch({ key: marketUniverseKey(observationSelection.metadata.identity), selection: observationSelection, observation: scopedObservation.result });
    window.location.hash = workspaceHref('paper');
  }

  function scopedFilter(name: keyof ScopedMarketQuery, value: string) {
    setScopedFilters(previous => ({ ...previous, [name]: value || undefined }));
  }

  const namespacePage = scoped.namespaces.data;
  const inventory = scoped.inventory.data;
  const inventoryStatus = inventory?.status;
  const marketLoading = !restartRequired && (scoped.inventory.isFetching || scoped.markets.isFetching || awaitingMarketSearch);
  const refreshing = researchCatalog ? discovery.isFetching : marketLoading;
  const namespace = retained ? 'retained scopes' : dex || 'Core';
  const scopeNetwork = marketPage?.network ?? inventory?.network;
  const namespaces = validNamespaceSearch && debouncedNamespace === namespaceInput ?
    namespacePage?.records.filter(row => row.dex !== '') ?? [] : [];
  const marketCount = scoped.marketEvidence?.total_count;
  const matchCount = marketPage?.match_count ?? marketPage?.total_count;
  const inventoryCount = inventory?.total_count;
  const observed = scoped.marketGeneration?.observed_at;
  const expiresAt = scoped.marketGeneration?.expires_at;
  const unavailable = scoped.markets.isError || marketPage?.status === 'UNAVAILABLE';
  const metadataComplete = scoped.marketGeneration?.namespace_metadata_complete;
  const selectedKey = observationSelection && !restartRequired ? marketUniverseKey(observationSelection.metadata.identity) : undefined;
  const activeFinancialSort = mode === 'Starter' || retained ? '' : financialSort;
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
      </div>
    </div>
    <Panel title="Discovered markets" meta={researchCatalog ? catalog?.network : scopeNetwork}>
      <div className="explorerFilters explorerScope">
        {!researchCatalog && <label>Search namespaces<input type="search" placeholder="Core or DEX name" maxLength={searchLimit}
          aria-invalid={!validNamespaceSearch || undefined} value={namespaceSearch}
          onChange={event => setNamespaceSearch(event.target.value)} /></label>}
        <label>Namespace<select value={scope} onChange={event => changeScope(event.target.value as ExplorerScope)}>
          <option value="dex:">Core</option>
          {dex && !namespaces.some(row => row.dex === dex) && <option value={`dex:${dex}`}>{dex}</option>}
          {namespaces.map(row => <option value={`dex:${row.dex}`} key={row.dex}>
            {row.dex}{row.status === 'CONFLICT' ? ` (conflicting identity · position ${row.provider_index})` : ''}
          </option>)}
          <option value="retained">Qualified retained scopes</option>
          <option value="research">All (research catalog)</option>
        </select></label>
        {!researchCatalog && (scoped.inventoryPage > 1 || scoped.canAdvanceInventory || !!namespaceInput) &&
          <nav className="explorerPagination" aria-label="Namespace inventory pages">
            <button type="button" disabled={scoped.inventoryPage === 1 || restartRequired || !validNamespaceSearch}
              onClick={scoped.previousInventory}>Previous namespaces</button>
            <span role="status">{!validNamespaceSearch ? 'Search using namespace name characters.' :
              scoped.namespaces.isFetching || debouncedNamespace !== namespaceInput ? 'Loading namespaces…' :
              `Namespace page ${scoped.inventoryPage} · ${namespaceInput ? `${count(namespacePage?.match_count)} retained matches` :
                inventoryCount == null ? 'Namespace total unknown' : `${count(inventoryCount)} namespaces`}`}</span>
            <button type="button" disabled={!scoped.canAdvanceInventory || scoped.namespaces.isFetching || debouncedNamespace !== namespaceInput}
              onClick={scoped.advanceInventory}>Next namespaces</button>
          </nav>}
      </div>
      {!researchCatalog && <div className="explorerUniverse">
        <Metrics items={[
          ['Scope', retained ? 'Qualified retained scopes' : `${namespace} · ${dex ? 'HIP-3' : 'Core perpetuals'}`],
          ['Namespace inventory', inventoryCount == null ? inventory?.retained_count == null ? unknown :
            `${count(inventory.retained_count)} retained · total unknown` : count(inventoryCount)],
          [retained ? 'Qualified retained records' : 'Qualified namespace records', restartRequired || unavailable ? unknown : count(scoped.marketEvidence?.qualified_count)],
          [retained ? 'Scope coverage' : 'Namespace market inventory', retained ? `${scoped.searchedScopes?.length ?? 0} qualified scopes` : count(marketCount)],
          ['Metadata observed', observed ? <time dateTime={observed} title={observed}>{evidenceAge(observed)}</time> : 'Unavailable'],
          ['Generation expires', expiresAt ? <time dateTime={expiresAt} title={expiresAt}>{new Date(expiresAt).toLocaleTimeString()}</time> : 'Unavailable'],
          ['Discovery', restartRequired ? 'Restart required' : marketLoading ? 'Loading' : unavailable ? 'Unavailable' :
            retained ? 'Retained evidence' : metadataComplete ? 'Namespace complete' : 'Partial evidence'],
        ]} />
        {retained && <details className="explorerCoverage"><summary>Namespaces searched</summary>
          {scoped.searchedScopes?.length ? <p>{scoped.searchedScopes.map(item => item.dex || 'Core').join(' · ')}</p> :
            <p>No qualified namespaces available in retained evidence.</p>}
        </details>}
      </div>}
      {researchCatalog ? <div className="explorerFilters">
        <label>Market or DEX<input type="search" placeholder="Symbol or DEX" value={filters.search}
          onChange={event => filter('search', event.target.value)} /></label>
        <label>Instrument type<select value={filters.venue} onChange={event => filter('venue', event.target.value)}>
          <option value="">All instruments</option><option value="CORE_PERP">Core</option><option value="HIP3_PERP">HIP-3</option>
        </select></label>
        <label>Listing<select value={filters.listing} onChange={event => filter('listing', event.target.value)}>
          <option value="">All listings</option><option value="listed">Listed</option><option value="delisted">Delisted</option>
        </select></label>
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
        <button type="button" onClick={() => { setFilters(emptyFilters); setPage(0); }}>Clear filters</button>
      </div> : <>
        <div className="explorerFilters explorerScopedFilters">
          <label>Market search<input type="search" placeholder="Instrument or source coin" maxLength={searchLimit}
            aria-describedby={searchHelpId} aria-invalid={!validMarketSearch || undefined} value={scopedSearch}
            onChange={event => setScopedSearch(event.target.value)} /></label>
          {retained && <label>Instrument type<select value={scopedFilters.instrumentType ?? ''} onChange={event => scopedFilter('instrumentType', event.target.value)}>
            <option value="">All instruments</option><option value="CORE_PERP">Core</option><option value="HIP3_PERP">HIP-3</option>
          </select></label>}
          <label>Listing<select value={scopedFilters.listing ?? ''} onChange={event => scopedFilter('listing', event.target.value)}>
            <option value="">All listings</option><option value="LISTED">Listed</option><option value="DELISTED">Delisted</option>
          </select></label>
          {mode !== 'Starter' && <>
            <label>Metadata<select value={scopedFilters.metadataStatus ?? ''} onChange={event => scopedFilter('metadataStatus', event.target.value)}>
              <option value="">All metadata</option><option value="CURRENT">Current</option><option value="UNAVAILABLE">Unavailable</option>
            </select></label>
            <label>Trading state<select value={scopedFilters.tradingState ?? ''} onChange={event => scopedFilter('tradingState', event.target.value)}>
              <option value="">All states</option><option value="UNKNOWN">Unknown</option><option value="RESTRICTED">Halted or paused</option>
              <option value="HALTED">Explicitly halted</option><option value="PAUSED">Explicitly paused</option><option value="DELISTED">Delisted</option>
            </select></label>
            <label>Payoff<select value={scopedFilters.researchPayoff ?? ''} onChange={event => scopedFilter('researchPayoff', event.target.value)}>
              <option value="">All payoffs</option><option value="LINEAR_HYPOTHETICAL">Linear hypothetical</option><option value="UNSUPPORTED">Unsupported</option>
            </select></label>
            <label>Lifecycle<select value={scopedFilters.lifecycle ?? ''} onChange={event => scopedFilter('lifecycle', event.target.value)}>
              <option value="">All lifecycle states</option>
              {Object.entries(lifecycleLabels).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
            </select></label>
            <label>Sort metadata by<select value={scopedFilters.sort ?? ''} onChange={event => scopedFilter('sort', event.target.value)}>
              <option value="">Canonical identity</option><option value="ASSET_INDEX">Provider asset index</option><option value="SIZE_DECIMALS">Size decimals</option>
            </select></label>
            <label>Order<select value={scopedFilters.direction ?? ''} onChange={event => scopedFilter('direction', event.target.value)}>
              <option value="">Ascending</option><option value="DESC">Descending</option>
            </select></label>
          </>}
          <button type="button" onClick={() => { setScopedSearch(''); setScopedFilters(emptyScopedFilters); setFinancialSort('');
            setPageCapability(''); }}>Clear filters</button>
        </div>
        <p className="muted" id={searchHelpId}>{!validMarketSearch ? 'Use letters, numbers, periods, underscores, hyphens or colons.' :
          retained ? 'Search covers already qualified retained namespaces.' : 'Search by instrument, source coin or full case-sensitive canonical identity.'}</p>
      </>}
      {researchCatalog ? <p role="status" aria-live="polite">{discovery.isFetching ? 'Refreshing discovery metadata…' :
        `${filtered.length.toLocaleString()} of ${records.length.toLocaleString()} discovered markets`}</p> :
        <p role="status" aria-live="polite">{marketLoading ? 'Loading scoped discovery…' : !restartRequired && validMarketSearch && !unavailable ?
          `${count(displayScopedRecords.length)} visible · ${matchCount == null ? 'matches unknown' : `${count(matchCount)} retained matches`} in ${namespace}` : ''}</p>}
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
      {researchCatalog && detail && <section className="explorerSelection" aria-label="Selected market details">
        <h3>{detail.record.source_coin} details</h3>
        <dl className="researchDetails">
          <div><dt>Canonical market</dt><dd><code>{detail.key}</code></dd></div>
            <div><dt>Mark price</dt><dd title={detailCurrent?.mark_price ?? undefined}>{observedNumber(detailCurrent?.mark_price)}</dd></div>
            <div><dt>Funding / hour</dt><dd>{observedNumber(detailCurrent?.funding_rate, '%')}</dd></div>
            <div><dt>Funding interval</dt><dd>1 hour</dd></div>
          <div><dt>Observed metadata</dt><dd><time dateTime={detail.record.observed_at}>{detail.record.observed_at}</time></dd></div>
          <div><dt>Metadata source</dt><dd>{metadataSources[detail.record.metadata_source] ?? 'Unavailable'}</dd></div>
          <div><dt>Catalog fingerprint</dt><dd><code>{catalog?.catalog_fingerprint}</code></dd></div>
          <div><dt>Size precision</dt><dd>{detail.record.sz_decimals} decimals</dd></div>
          <div><dt>Metadata status</dt><dd>{fresh ? detail.record.metadata_status : 'STALE'}</dd></div>
          <div><dt>Metadata fingerprint</dt><dd><code>{detail.fingerprint}</code></dd></div>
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
        </dl>
      </section>}
      {researchCatalog && filtered.length === 0 && !refreshing && !discovery.isError && <p>
        {records.length ? 'No markets match your filters.' : 'No market records are available.'}
      </p>}
      {researchCatalog && <div className="explorerCards">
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
            <dl className="explorerMetrics">
              <div className="explorerMark"><dt>Mark price</dt><dd title={live?.mark_price ?? undefined}>{observedNumber(live?.mark_price)}</dd></div>
              <div><dt>vs. previous-day ref.</dt><dd>{live?.mark_change_vs_previous_day_percent == null ? 'Unavailable' :
                `${observedNumber(live.mark_change_vs_previous_day_percent)}%`}</dd></div>
              <div><dt>Funding / hour</dt><dd>{observedNumber(live?.funding_rate, '%')}</dd></div>
              <div><dt>24h notional volume</dt><dd>{observedNumber(live?.day_notional_volume, 'compact')}</dd></div>
              <div><dt>Open interest · base</dt><dd>{observedNumber(live?.open_interest_base)}</dd></div>
            </dl>
            <p className="explorerObservation"><Badge tone={live ? 'good' : 'neutral'}>{status}</Badge>
              {age !== null && <span>Public Info · {age}s ago</span>}
            </p>
            <p className="explorerContext">{metadataSources[record.metadata_source] ?? 'Metadata unavailable'} · {
              fresh && record.metadata_status === 'EXCHANGE_VERIFIED' ? 'Current' : 'Stale'}<br />
              {availabilityLabels[research]}</p>
            <div className="explorerCardActions">
              <button type="button" aria-label={`Details for ${record.source_coin}`} aria-pressed={detail?.key === key}
                onClick={() => setSelected(selected === key ? '' : key)}>Details</button>
              <button type="button" className="primary" aria-label={`Open Research for ${record.source_coin}`}
                disabled={discovery.isFetching || research !== 'check-required'}
                onClick={() => openResearch(row)}>Open Research</button>
            </div>
          </article>;
        })}
      </div>}
      {researchCatalog && pageCount > 1 && <nav className="explorerPagination" aria-label="Market results pages">
        <button type="button" disabled={current === 0} onClick={() => setPage(current - 1)}>Previous</button>
        <span role="status">Page {current + 1} of {pageCount}</span>
        <button type="button" disabled={current + 1 === pageCount} onClick={() => setPage(current + 1)}>Next</button>
      </nav>}
      {!researchCatalog && !retained && !restartRequired && scopedRecords.length > 0 && !unavailable &&
        <div className="explorerFilters explorerFinancialControls">
          <button type="button" disabled={cohort.isFetching || !scopedRecords.some(row => row.metadata.listed)}
            onClick={cohort.refresh}>{cohort.isFetching ? 'Observing page…' : 'Observe this page'}</button>
          {mode !== 'Starter' && <>
            <label>Financial sort<select value={financialSort} onChange={event => setFinancialSort(event.target.value as ScopedFinancialSort | '')}>
              <option value="">Metadata order</option>
              {Object.entries(financialColumns).map(([key, column]) => <option key={key} value={key}>{column.label}</option>)}
            </select></label>
            <label>Financial order<select value={financialDirection} disabled={!financialSort}
              onChange={event => setFinancialDirection(event.target.value as 'ASC' | 'DESC')}>
              <option value="DESC">Descending</option><option value="ASC">Ascending</option>
            </select></label>
            <label>Page capability<select value={pageCapability} onChange={event => setPageCapability(event.target.value as PageCapability)}>
              <option value="">All page rows</option><option value="OBSERVED">Observed · current</option>
              <option value="SCENARIO_REQUIRED">Scenario required</option><option value="OPERATIONAL_RESTRICTION">Operationally restricted</option>
            </select></label>
          </>}
        </div>}
      {cohort.error && !restartRequired && <StatusBanner tone="bad">{cohort.error}</StatusBanner>}
      {!researchCatalog && validMarketSearch && !marketLoading && !unavailable && !restartRequired && marketPage &&
        !scopedRecords.length && <p>{retained || !metadataComplete ?
          'No markets match within the available retained evidence.' : 'No markets match your filters.'}</p>}
      {activePageCapability && scopedRecords.length > 0 && !displayScopedRecords.length &&
        <p role="status">No rows match the capability filter within this page’s evaluated evidence.</p>}
      {!researchCatalog && <ScopedMarketResults records={displayScopedRecords} generationFor={generationFor} retained={retained}
        selectedKey={selectedKey} restartRequired={restartRequired} mode={mode} cohort={cohort} metadataSort={scopedFilters.sort}
        metadataDirection={scopedFilters.direction} financialSort={activeFinancialSort} financialDirection={financialDirection}
        onDetails={selectScopedDetails} />}
      {!researchCatalog && (scoped.marketPage > 1 || scoped.canAdvanceMarkets) &&
        <nav className="explorerPagination" aria-label="Market results pages">
          <button type="button" disabled={scoped.marketPage === 1 || restartRequired || awaitingMarketSearch}
            onClick={scoped.previousMarkets}>Previous</button>
          <span role="status">Page {scoped.marketPage}{matchCount == null ? '' : ` of ${Math.max(1, Math.ceil(matchCount / pageSize))}`}</span>
          <button type="button" disabled={!scoped.canAdvanceMarkets || marketLoading || !validMarketSearch}
            onClick={scoped.advanceMarkets}>Next</button>
        </nav>}
      {!researchCatalog && observationSelection && scopedRecord && !restartRequired &&
        <ScopedMarketDetails selection={observationSelection} record={scopedRecord} observation={scopedObservation}
          mode={mode} canOpenResearch={scopedResearchCandidate} onOpenResearch={openScopedResearch} />}
    </Panel>
  </div>;
}

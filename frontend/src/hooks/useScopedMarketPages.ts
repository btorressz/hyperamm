import { useEffect, useId, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { DiscoveryPageRequest, ScopedMarketPage, ScopedMarketPageRequest, ScopedMarketQuery } from '../types/marketUniverse';

const namespacePageSize = 50;
const cachedInactivePages = 12;
const immutablePage = {
  staleTime: Infinity,
  gcTime: 60_000,
  retry: false,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
} as const;
type Continuation = Pick<DiscoveryPageRequest, 'cursor' | 'expectedGenerationId' | 'network'>;
type PageHistory = { key: string; links: Continuation[] };

function nextPage(page: ScopedMarketPage<unknown> | undefined): Continuation | undefined {
  if (page?.generation && page.next_cursor) {
    return { cursor: page.next_cursor, expectedGenerationId: page.generation.generation_id, network: page.network };
  }
}

function changePage(history: PageHistory, key: string, next?: Continuation): PageHistory {
  const links = history.key === key ? history.links : [{}];
  if (!next) return { key, links: links.length > 1 ? links.slice(0, -1) : links };
  if (links.at(-1)?.cursor === next.cursor) return history;
  return { key, links: [...links, next] };
}

export function useScopedMarketPages(
  dex: string | null, pageSize: number, namespaceSearch: string, marketQuery: ScopedMarketQuery,
  coverage?: ScopedMarketPageRequest['coverage'],
) {
  const viewId = useId();
  const queryClient = useQueryClient();
  const [attempt, setAttempt] = useState(0);
  const [retainedVisit, setRetainedVisit] = useState(0);
  const [namespaceHistory, setNamespaceHistory] = useState<PageHistory>({ key: '', links: [{}] });
  const [marketHistory, setMarketHistory] = useState<PageHistory>({ key: '', links: [{}] });
  const [retiredGeneration, setRetiredGeneration] = useState<string>();
  const [, setClock] = useState(0);
  const scopeKey = ['market-universe-scoped', viewId, attempt] as const;
  const inventory = useQuery({
    ...immutablePage,
    queryKey: [...scopeKey, 'inventory'],
    queryFn: ({ signal }) => api.marketNamespaces({ pageSize: namespacePageSize }, signal),
    enabled: dex !== null,
  });
  const inventoryGenerationId = inventory.data?.generation?.generation_id;
  const network = inventory.data?.network;
  const inventoryExpired = inventory.data?.generation ? Date.now() >= Date.parse(inventory.data.generation.expires_at) : false;
  const namespaceKey = JSON.stringify([inventoryGenerationId, namespaceSearch]);
  const namespacePath = namespaceHistory.key === namespaceKey ? namespaceHistory.links : [{}];
  const namespaceLink = namespacePath.at(-1)!;
  const namespaceRequest = {
    pageSize: namespacePageSize, expectedGenerationId: inventoryGenerationId, network,
    search: namespaceSearch || undefined, ...namespaceLink,
  };
  const namespaceFiltered = useQuery({
    ...immutablePage,
    queryKey: [...scopeKey, 'inventory', namespaceRequest],
    queryFn: ({ signal }) => api.marketNamespaces(namespaceRequest, signal),
    enabled: dex !== null && !!inventoryGenerationId && !inventoryExpired && (!!namespaceSearch || !!namespaceLink.cursor),
  });
  const namespaces = inventoryGenerationId && (namespaceSearch || namespaceLink.cursor) ? namespaceFiltered : inventory;

  const marketBaseRequest = { dex: dex ?? '', coverage, pageSize, inventoryGenerationId, network };
  const marketScopeKey = [...scopeKey, 'markets', coverage ? retainedVisit : null];
  const marketBase = useQuery({
    ...immutablePage,
    queryKey: [...marketScopeKey, marketBaseRequest],
    queryFn: ({ signal }) => api.scopedMarkets(marketBaseRequest, signal),
    enabled: dex !== null && !inventoryExpired && (!!inventoryGenerationId || (dex === '' && !inventory.isPending)),
  });
  const marketGenerationId = marketBase.data?.generation?.generation_id;
  const marketKey = JSON.stringify([marketGenerationId, marketBaseRequest, marketQuery]);
  const marketPath = marketHistory.key === marketKey ? marketHistory.links : [{}];
  const marketLink = marketPath.at(-1)!;
  const marketRequest = { ...marketBaseRequest, expectedGenerationId: marketGenerationId, ...marketQuery, ...marketLink };
  const usesMarketQuery = Object.values(marketQuery).some(Boolean) || !!marketLink.cursor;
  const marketExpired = marketBase.data?.generation ? Date.now() >= Date.parse(marketBase.data.generation.expires_at) : false;
  const marketFiltered = useQuery({
    ...immutablePage,
    queryKey: [...marketScopeKey, marketRequest],
    queryFn: ({ signal }) => api.scopedMarkets(marketRequest, signal),
    enabled: dex !== null && !inventoryExpired && !marketExpired && !!marketGenerationId &&
      marketBase.data?.status !== 'UNAVAILABLE' && usesMarketQuery,
  });
  const markets = marketGenerationId && marketBase.data?.status !== 'UNAVAILABLE' && usesMarketQuery ? marketFiltered : marketBase;
  useEffect(() => {
    setNamespaceHistory(history => history.key === namespaceKey ? history : { key: namespaceKey, links: [{}] });
  }, [namespaceKey]);
  useEffect(() => {
    setMarketHistory(history => history.key === marketKey ? history : { key: marketKey, links: [{}] });
  }, [marketKey]);
  const expiry = Math.min(...[inventory.data, marketBase.data]
    .flatMap(page => page?.generation ? [Date.parse(page.generation.expires_at)] : []));
  useEffect(() => {
    if (dex === null || !Number.isFinite(expiry) || expiry <= Date.now()) return;
    let timer: number | undefined;
    const update = () => {
      window.clearTimeout(timer);
      if (document.hidden) return;
      setClock(value => value + 1);
      const remaining = expiry - Date.now();
      if (remaining > 0) timer = window.setTimeout(update, Math.min(5000, remaining));
    };
    update();
    document.addEventListener('visibilitychange', update);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, [dex, expiry]);
  useEffect(() => {
    const cache = queryClient.getQueryCache();
    const inactive = cache.findAll({ queryKey: ['market-universe-scoped', viewId], type: 'inactive' });
    inactive.sort((a, b) => b.state.dataUpdatedAt - a.state.dataUpdatedAt);
    inactive.slice(cachedInactivePages).forEach(query => cache.remove(query));
  }, [queryClient, viewId, attempt, namespaceKey, marketKey, namespaceLink.cursor, marketLink.cursor]);
  const retired = !!retiredGeneration && (marketGenerationId === retiredGeneration ||
    marketBase.data?.searched_scopes?.some(scope => scope.generation_id === retiredGeneration));
  const restartRequired = Date.now() >= expiry || retired ||
    namespaces.data?.status === 'RESTART_REQUIRED' || markets.data?.status === 'RESTART_REQUIRED';
  const namespaceNext = restartRequired ? undefined : nextPage(namespaces.data);
  const marketNext = restartRequired ? undefined : nextPage(markets.data);

  return {
    namespaces, markets, restartRequired, inventory, attempt,
    inventoryPage: namespacePath.length,
    marketPage: marketPath.length,
    marketEvidence: marketBase.data,
    marketGeneration: marketBase.data?.generation,
    searchedScopes: marketBase.data?.searched_scopes,
    retireGeneration: setRetiredGeneration,
    canAdvanceInventory: !!namespaceNext,
    canAdvanceMarkets: !!marketNext,
    advanceInventory: () => namespaceNext && setNamespaceHistory(history => changePage(history, namespaceKey, namespaceNext)),
    advanceMarkets: () => marketNext && setMarketHistory(history => changePage(history, marketKey, marketNext)),
    previousInventory: () => setNamespaceHistory(history => changePage(history, namespaceKey)),
    previousMarkets: () => setMarketHistory(history => changePage(history, marketKey)),
    resetMarkets: () => {
      setMarketHistory({ key: '', links: [{}] });
      setRetainedVisit(value => value + 1);
    },
    restart: () => {
      setRetiredGeneration(undefined);
      setNamespaceHistory({ key: '', links: [{}] });
      setMarketHistory({ key: '', links: [{}] });
      setAttempt(value => value + 1);
    },
  };
}

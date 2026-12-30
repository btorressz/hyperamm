import { useEffect, useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type { DiscoveryPageRequest, ScopedMarketPage } from '../types/marketUniverse';

const namespacePageSize = 50;
const immutablePage = {
  staleTime: Infinity,
  gcTime: 60_000,
  retry: false,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
} as const;
type Continuation = Pick<DiscoveryPageRequest, 'cursor' | 'expectedGenerationId' | 'network'>;
const firstPage: Continuation[] = [{}];

function nextPage(page: ScopedMarketPage<unknown> | undefined): Continuation | undefined {
  if (page?.generation && page.next_cursor) {
    return { cursor: page.next_cursor, expectedGenerationId: page.generation.generation_id, network: page.network };
  }
}

function advance(path: Continuation[], next: Continuation) {
  if (!next.cursor || path.at(-1)?.cursor === next.cursor) return path;
  if (path.length === 1) {
    return [{ expectedGenerationId: next.expectedGenerationId, network: next.network }, next];
  }
  return [...path, next];
}

function previous(path: Continuation[]) {
  return path.length > 1 ? path.slice(0, -1) : path;
}

export function useScopedMarketPages(dex: string | null, pageSize: number) {
  const viewId = useId();
  const [attempt, setAttempt] = useState(0);
  const [namespacePath, setNamespacePath] = useState(firstPage);
  const [marketPath, setMarketPath] = useState(firstPage);
  const [retiredGeneration, setRetiredGeneration] = useState<string>();
  const [, setClock] = useState(0);
  const namespaceLink = namespacePath.at(-1)!;
  const marketLink = marketPath.at(-1)!;
  const scopeKey = ['market-universe-scoped', viewId, attempt] as const;
  const inventory = useQuery({
    ...immutablePage,
    queryKey: [...scopeKey, 'inventory'],
    queryFn: ({ signal }) => api.marketNamespaces({ pageSize: namespacePageSize, ...namespacePath[0] }, signal),
    enabled: dex !== null,
  });
  const inventoryContinuation = useQuery({
    ...immutablePage,
    queryKey: [...scopeKey, 'inventory', namespaceLink],
    queryFn: ({ signal }) => api.marketNamespaces({ pageSize: namespacePageSize, ...namespaceLink }, signal),
    enabled: dex !== null && !!namespaceLink.cursor,
  });
  const inventoryGenerationId = inventory.data?.generation?.generation_id;
  const namespaces = namespaceLink.cursor ? inventoryContinuation : inventory;
  const marketRequest = {
    dex: dex ?? '', pageSize, inventoryGenerationId, network: inventory.data?.network, ...marketLink,
  };
  const markets = useQuery({
    ...immutablePage,
    queryKey: [...scopeKey, 'markets', dex, inventoryGenerationId, marketRequest.network, pageSize, marketLink.cursor],
    queryFn: ({ signal }) => api.scopedMarkets(marketRequest, signal),
    enabled: dex !== null && (!!inventoryGenerationId || (dex === '' && !inventory.isPending)),
  });
  const expiry = Math.min(...[inventory.data, markets.data]
    .flatMap(page => page?.generation ? [Date.parse(page.generation.expires_at)] : []));
  useEffect(() => {
    if (dex === null || !Number.isFinite(expiry) || expiry <= Date.now()) return;
    const notify = () => setClock(value => value + 1);
    const timer = window.setTimeout(notify, expiry - Date.now());
    document.addEventListener('visibilitychange', notify);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', notify);
    };
  }, [dex, expiry]);
  const marketGenerationId = markets.data?.generation?.generation_id ?? marketLink.expectedGenerationId;
  const restartRequired = Date.now() >= expiry || (!!retiredGeneration && marketGenerationId === retiredGeneration) ||
    namespaces.data?.status === 'RESTART_REQUIRED' || markets.data?.status === 'RESTART_REQUIRED';
  const namespaceNext = restartRequired ? undefined : nextPage(namespaces.data);
  const marketNext = restartRequired ? undefined : nextPage(markets.data);

  return {
    namespaces, markets, restartRequired, inventory, attempt,
    inventoryPage: namespacePath.length,
    marketPage: marketPath.length,
    marketGenerationId,
    retireGeneration: setRetiredGeneration,
    canAdvanceInventory: !!namespaceNext,
    canAdvanceMarkets: !!marketNext,
    advanceInventory: () => namespaceNext && setNamespacePath(path => advance(path, namespaceNext)),
    advanceMarkets: () => marketNext && setMarketPath(path => advance(path, marketNext)),
    previousInventory: () => setNamespacePath(previous),
    previousMarkets: () => setMarketPath(previous),
    resetMarkets: () => setMarketPath(firstPage),
    restart: () => {
      setRetiredGeneration(undefined);
      setNamespacePath(firstPage);
      setMarketPath(firstPage);
      setAttempt(value => value + 1);
    },
  };
}

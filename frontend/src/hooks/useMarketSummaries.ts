import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { ScopedObservationSelection } from '../types/marketUniverse';
import { marketSummaryLifetimeMs, marketSummaryRefreshMs, scopedObservationCohortSize,
  type MarketSummary, type MarketSummaryScope } from '../utils/marketSummaries';
import { marketUniverseKey } from '../utils/marketUniverse';

function evidenceTimeLeft(expiry: number, evaluatedAt: string, requestedAt: number) {
  return Math.min(expiry - Date.now(), requestedAt + expiry - Date.parse(evaluatedAt) - performance.now());
}

export function useMarketSummaries(scope: MarketSummaryScope | null, active: boolean) {
  const refreshRequested = useRef(false);
  const [, tick] = useState(0);
  const enabled = active && !!scope?.markets.length;
  const query = useQuery({
    queryKey: ['market-summaries', scope],
    queryFn: async ({ signal }) => {
      const requestedAt = performance.now();
      const refresh = refreshRequested.current;
      refreshRequested.current = false;
      return { wire: await api.marketSummaries(scope!, refresh, signal), requestedAt };
    },
    enabled,
    retry: false,
    refetchInterval: enabled ? marketSummaryRefreshMs : false,
    staleTime: marketSummaryRefreshMs / 2,
    gcTime: marketSummaryLifetimeMs * 2,
  });
  useEffect(() => {
    if (!enabled || !query.data) return;
    const { wire, requestedAt } = query.data;
    const deadlines = wire.results.flatMap(row => row.status === 'CURRENT' && row.valid_until
      ? [Date.parse(row.valid_until)] : []);
    const notify = () => tick(previous => previous + 1);
    const expirations = [...new Set(deadlines)].map(expiry => window.setTimeout(notify,
      Math.max(0, evidenceTimeLeft(expiry, wire.evaluated_at, requestedAt))));
    const timer = window.setInterval(notify, 1000);
    window.addEventListener('pageshow', notify);
    document.addEventListener('visibilitychange', notify);
    return () => {
      expirations.forEach(clearTimeout);
      window.clearInterval(timer);
      window.removeEventListener('pageshow', notify);
      document.removeEventListener('visibilitychange', notify);
    };
  }, [enabled, query.data]);

  const rows = new Map(query.data?.wire.results.map(row => [marketUniverseKey(row.identity), row]));
  function current(row: MarketSummary | undefined): MarketSummary | undefined {
    if (!enabled || query.isError || row?.status !== 'CURRENT' || !row.valid_until || !query.data) return;
    const expires = Date.parse(row.valid_until);
    if (evidenceTimeLeft(expires, query.data.wire.evaluated_at, query.data.requestedAt) > 0) return row;
  }
  return {
    rows, current, isFetching: query.isFetching, error: query.error?.message,
    refresh: () => {
      if (!enabled || query.isFetching) return;
      refreshRequested.current = true;
      void query.refetch();
    },
  };
}

function observeVisibility(update: () => void) {
  document.addEventListener('visibilitychange', update);
  return () => document.removeEventListener('visibilitychange', update);
}

export function useMarketEvidenceVisible() {
  return useSyncExternalStore(observeVisibility, () => !document.hidden, () => false);
}

function useScopedObservations(selections: readonly ScopedObservationSelection[], discoveryAttempt: number, includeBook: boolean) {
  const refreshRequested = useRef(false);
  const [, tick] = useState(0);
  const visible = useMarketEvidenceVisible();
  const queryClient = useQueryClient();
  const queryKey = ['scoped-market-observation', discoveryAttempt, includeBook, selections] as const;
  const active = selections.length > 0;
  const query = useQuery({
    queryKey,
    queryFn: async ({ signal }) => {
      const requestedAt = performance.now();
      const refresh = refreshRequested.current;
      refreshRequested.current = false;
      const wire = await (includeBook ? api.scopedObservations(selections[0], refresh, signal) :
        api.scopedObservationCohort(selections, refresh, signal));
      return { wire, requestedAt };
    },
    enabled: active && visible && includeBook,
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const packet = active && !query.isError ? query.data : undefined;
  const results = packet?.wire?.results;

  useEffect(() => {
    if (!visible && query.isFetching) void queryClient.cancelQueries({ queryKey, exact: true });
  }, [visible, query.isFetching, queryClient, queryKey]);

  function current(validUntil: string | null | undefined) {
    return !!validUntil && !!packet?.wire &&
      evidenceTimeLeft(Date.parse(validUntil), packet.wire.evaluated_at, packet.requestedAt) > 0;
  }
  useEffect(() => {
    if (!visible || !packet?.wire) return;
    const { wire, requestedAt } = packet;
    const notify = () => tick(previous => previous + 1);
    const deadlines = new Set(wire.results.flatMap(result => [result.capability.valid_until,
      result.capability.financial_valid_until, result.context?.valid_until, result.book?.valid_until]));
    const timers = [...deadlines].flatMap(deadline => deadline ? [window.setTimeout(notify,
      Math.max(0, evidenceTimeLeft(Date.parse(deadline), wire.evaluated_at, requestedAt)))] : []);
    const age = window.setInterval(notify, 1000);
    window.addEventListener('pageshow', notify);
    return () => {
      timers.forEach(clearTimeout);
      window.clearInterval(age);
      window.removeEventListener('pageshow', notify);
    };
  }, [visible, packet]);
  return {
    results, current, error: active ? query.error?.message : undefined, isFetching: query.isFetching,
    restartRequired: packet?.wire === null,
    refresh: () => {
      if (!active || document.hidden || packet?.wire === null ||
          queryClient.getQueryState(queryKey)?.fetchStatus === 'fetching') return;
      refreshRequested.current = includeBook || query.isFetched;
      void query.refetch({ cancelRefetch: false });
    },
  };
}

export function useScopedMarketObservation(selection: ScopedObservationSelection | null, discoveryAttempt: number) {
  const { results, ...observation } = useScopedObservations(selection ? [selection] : [], discoveryAttempt, true);
  return { ...observation, result: results?.[0] };
}

export function useScopedMarketCohort(visible: readonly ScopedObservationSelection[], discoveryAttempt: number) {
  const { results, ...observation } = useScopedObservations(visible.slice(0, scopedObservationCohortSize), discoveryAttempt, false);
  return { ...observation, rows: new Map(results?.map(result => [marketUniverseKey(result.capability.identity), result])) };
}

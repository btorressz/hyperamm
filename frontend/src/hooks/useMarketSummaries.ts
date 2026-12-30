import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type { ScopedObservationSelection } from '../types/marketUniverse';
import { marketSummaryLifetimeMs, marketSummaryRefreshMs, type MarketSummary, type MarketSummaryScope } from '../utils/marketSummaries';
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

export function useScopedMarketObservation(selection: ScopedObservationSelection | null, discoveryAttempt: number) {
  const refreshRequested = useRef(false);
  const [, tick] = useState(0);
  const query = useQuery({
    queryKey: ['scoped-market-observation', discoveryAttempt, selection],
    queryFn: async ({ signal }) => {
      const requestedAt = performance.now();
      const refresh = refreshRequested.current;
      refreshRequested.current = false;
      return { wire: await api.scopedObservations(selection!, refresh, signal), requestedAt };
    },
    enabled: selection !== null,
    retry: false,
    staleTime: 0,
    gcTime: marketSummaryLifetimeMs,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const result = selection && !query.isError ? query.data?.wire?.results[0] : undefined;

  function current(validUntil: string | null | undefined) {
    return !!validUntil && !!query.data?.wire &&
      evidenceTimeLeft(Date.parse(validUntil), query.data.wire.evaluated_at, query.data.requestedAt) > 0;
  }
  useEffect(() => {
    if (!result || !query.data?.wire) return;
    const { wire, requestedAt } = query.data;
    const notify = () => tick(previous => previous + 1);
    const deadlines = [result.capability.valid_until, result.capability.financial_valid_until,
      result.context?.valid_until, result.book?.valid_until];
    const timers = deadlines.flatMap(deadline => deadline ? [window.setTimeout(notify,
      Math.max(0, evidenceTimeLeft(Date.parse(deadline), wire.evaluated_at, requestedAt)))] : []);
    const age = window.setInterval(notify, 1000);
    document.addEventListener('visibilitychange', notify);
    window.addEventListener('pageshow', notify);
    return () => {
      timers.forEach(clearTimeout);
      window.clearInterval(age);
      document.removeEventListener('visibilitychange', notify);
      window.removeEventListener('pageshow', notify);
    };
  }, [result, query.data]);
  return {
    result, current, error: query.error?.message, isFetching: query.isFetching,
    restartRequired: selection !== null && query.data?.wire === null,
    refresh: () => {
      if (!selection || query.isFetching) return;
      refreshRequested.current = true;
      void query.refetch();
    },
  };
}

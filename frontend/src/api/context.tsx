import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { createHttpClient } from './httpClient';
import { createMockClient } from './mockClient';
import type { EventFilter, NightWatchApiClient } from './types';

export type ApiMode = 'demo' | 'live';

interface ApiContextValue {
  mode: ApiMode;
  setMode: (mode: ApiMode) => void;
  baseUrl: string;
  setBaseUrl: (url: string) => void;
  client: NightWatchApiClient;
  liveClient: NightWatchApiClient;
}

const ApiContext = createContext<ApiContextValue | null>(null);

export function createAppQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        refetchOnWindowFocus: false,
        refetchIntervalInBackground: false,
        staleTime: 4000,
      },
    },
  });
}

export function ApiProvider({
  children,
  initialMode = 'demo',
  initialBaseUrl = '',
  customClient,
}: {
  children: ReactNode;
  initialMode?: ApiMode;
  initialBaseUrl?: string;
  customClient?: NightWatchApiClient;
}) {
  const [queryClient] = useState(() => createAppQueryClient());
  const [mode, setMode] = useState<ApiMode>(initialMode);
  const [baseUrl, setBaseUrl] = useState<string>(initialBaseUrl);

  const mockClient = useMemo(() => createMockClient(), []);
  const liveClient = useMemo(() => createHttpClient(baseUrl), [baseUrl]);
  const client = customClient ?? (mode === 'demo' ? mockClient : liveClient);

  const value = useMemo<ApiContextValue>(
    () => ({ mode, setMode, baseUrl, setBaseUrl, client, liveClient }),
    [mode, baseUrl, client, liveClient]
  );

  return (
    <QueryClientProvider client={queryClient}>
      <ApiContext.Provider value={value}>{children}</ApiContext.Provider>
    </QueryClientProvider>
  );
}

export function useApi(): ApiContextValue {
  const ctx = useContext(ApiContext);
  if (!ctx) throw new Error('useApi must be used inside ApiProvider');
  return ctx;
}

export function useHealth() {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['health', mode],
    queryFn: () => client.getHealth(),
    refetchInterval: 10000,
  });
}

export function useOverview() {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['overview', mode],
    queryFn: () => client.getOverview(),
    refetchInterval: 5000,
  });
}

export function useSessions() {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['sessions', mode],
    queryFn: () => client.getSessions(),
    refetchInterval: 5000,
  });
}

export function useSessionDetail(sessionId: string) {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['session', mode, sessionId],
    queryFn: () => client.getSessionDetail(sessionId),
    enabled: Boolean(sessionId),
  });
}

export function useEvents(filter: EventFilter) {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['events', mode, filter],
    queryFn: () => client.getEvents(filter),
  });
}

export function useEventDetail(sessionId: string | null, seq: number | null) {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['eventDetail', mode, sessionId, seq],
    queryFn: () => client.getEventDetail(sessionId!, seq!),
    enabled: Boolean(sessionId) && seq !== null,
  });
}

export function useRuleset(sessionId: string) {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['ruleset', mode, sessionId],
    queryFn: () => client.getRuleset(sessionId),
    enabled: Boolean(sessionId),
  });
}

export function useLedger(sessionId: string) {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['ledger', mode, sessionId],
    queryFn: () => client.getLedger(sessionId),
    enabled: Boolean(sessionId),
  });
}

export function useDiagnostics() {
  const { mode, client } = useApi();
  return useQuery({
    queryKey: ['diagnostics', mode],
    queryFn: () => client.getDiagnostics(),
    refetchInterval: 10000,
  });
}

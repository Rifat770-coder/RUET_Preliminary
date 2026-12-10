import {
  ApiRequestError,
  type CompiledRulesetView,
  type DiagnosticsSnapshot,
  type EventDetail,
  type EventFilter,
  type HealthResponse,
  type LedgerResponse,
  type NightWatchApiClient,
  type OverviewMetrics,
  type PaginatedEvents,
  type ReplayResponse,
  type SessionDetail,
  type SessionSummary,
} from './types';

async function fetchJson<T>(baseUrl: string, path: string): Promise<T> {
  const url = `${baseUrl}${path}`;
  let res: Response;
  try {
    res = await fetch(url, { headers: { Accept: 'application/json' } });
  } catch (err) {
    throw new ApiRequestError(
      path,
      0,
      'NETWORK_ERROR',
      err instanceof Error ? `Network error reaching ${path}: ${err.message}` : `Network error reaching ${path}`
    );
  }

  let parsed: unknown = null;
  try {
    parsed = await res.json();
  } catch {
    // non-JSON body handled below
  }

  if (!res.ok) {
    const errCode =
      parsed && typeof parsed === 'object' && 'error' in parsed && typeof (parsed as { error: unknown }).error === 'string'
        ? (parsed as { error: string }).error
        : `HTTP_${res.status}`;
    const detail =
      parsed && typeof parsed === 'object' && 'detail' in parsed && typeof (parsed as { detail: unknown }).detail === 'string'
        ? (parsed as { detail: string }).detail
        : null;
    const msg =
      detail
        ? `${detail} (${path}, HTTP ${res.status})`
        : res.status === 404 && path.startsWith('/api/admin')
          ? `Resource ${path} not found (404). If the backend has no sessions yet, run Replay lab or send SESSION_START to POST /decide.`
          : `Request to ${path} failed with HTTP ${res.status} (${errCode}).`;
    throw new ApiRequestError(path, res.status, errCode, msg);
  }

  return parsed as T;
}

export function createHttpClient(baseUrl = ''): NightWatchApiClient {
  const cleanBase = baseUrl.replace(/\/+$/, '');

  return {
    isDemo: false,

    getHealth() {
      return fetchJson<HealthResponse>(cleanBase, '/health');
    },

    getOverview() {
      return fetchJson<OverviewMetrics>(cleanBase, '/api/admin/overview');
    },

    getSessions() {
      return fetchJson<SessionSummary[]>(cleanBase, '/api/admin/sessions');
    },

    getSessionDetail(sessionId: string) {
      return fetchJson<SessionDetail>(cleanBase, `/api/admin/sessions/${encodeURIComponent(sessionId)}`);
    },

    getEvents(filter: EventFilter = {}) {
      const qs = new URLSearchParams();
      if (filter.sessionId) qs.set('session_id', filter.sessionId);
      if (filter.type && filter.type !== 'ALL') qs.set('type', filter.type);
      if (filter.state && filter.state !== 'ALL') qs.set('state', filter.state);
      if (filter.decision && filter.decision !== 'ALL') qs.set('decision', filter.decision);
      if (filter.search) qs.set('search', filter.search);
      if (filter.page) qs.set('page', String(filter.page));
      if (filter.pageSize) qs.set('page_size', String(filter.pageSize));
      const suffix = qs.toString() ? `?${qs.toString()}` : '';
      return fetchJson<PaginatedEvents>(cleanBase, `/api/admin/events${suffix}`);
    },

    getEventDetail(sessionId: string, seq: number) {
      return fetchJson<EventDetail>(
        cleanBase,
        `/api/admin/events/${encodeURIComponent(sessionId)}/${seq}`
      );
    },

    getRuleset(sessionId: string) {
      return fetchJson<CompiledRulesetView>(
        cleanBase,
        `/api/admin/sessions/${encodeURIComponent(sessionId)}/ruleset`
      );
    },

    getLedger(sessionId: string) {
      return fetchJson<LedgerResponse>(
        cleanBase,
        `/api/admin/sessions/${encodeURIComponent(sessionId)}/ledger`
      );
    },

    async sendDecideEvent(payload: Record<string, unknown>): Promise<ReplayResponse> {
      const url = `${cleanBase}/decide`;
      const t0 = performance.now();
      let res: Response;
      try {
        res = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify(payload),
        });
      } catch (err) {
        throw new ApiRequestError(
          '/decide',
          0,
          'NETWORK_ERROR',
          err instanceof Error ? err.message : 'Network error calling POST /decide'
        );
      }
      const latencyMs = Math.round((performance.now() - t0) * 100) / 100;
      const body = (await res.json()) as Record<string, unknown>;
      return { status: res.status, body, latencyMs };
    },

    getDiagnostics() {
      return fetchJson<DiagnosticsSnapshot>(cleanBase, '/api/admin/diagnostics');
    },
  };
}

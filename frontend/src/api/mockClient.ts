import {
  DEMO_DIAGNOSTICS,
  DEMO_EVENTS,
  DEMO_LEDGERS,
  DEMO_OVERVIEW,
  DEMO_RULESETS,
  DEMO_SESSIONS,
  getDemoEventDetail,
} from './demoData';
import {
  ApiRequestError,
  type EventFilter,
  type NightWatchApiClient,
  type ReplayResponse,
} from './types';

export function createMockClient(): NightWatchApiClient {
  return {
    isDemo: true,

    async getHealth() {
      return { status: 'ok' };
    },

    async getOverview() {
      return DEMO_OVERVIEW;
    },

    async getSessions() {
      return DEMO_SESSIONS;
    },

    async getSessionDetail(sessionId: string) {
      const summary = DEMO_SESSIONS.find((s) => s.sessionId === sessionId);
      if (!summary) {
        throw new ApiRequestError(`/api/admin/sessions/${sessionId}`, 404, 'UNKNOWN_SESSION', `Session ${sessionId} not found in demo dataset.`);
      }
      return {
        summary,
        events: DEMO_EVENTS.filter((e) => e.sessionId === sessionId),
        ledger: DEMO_LEDGERS[sessionId] ?? {
          sessionId,
          accounts: [],
          holds: [],
          timeline: [],
          holdCapacityPerHour: 5,
          confirmedFraudPayees: [],
        },
        ruleset: DEMO_RULESETS[sessionId] ?? null,
      };
    },

    async getEvents(filter: EventFilter = {}) {
      const page = filter.page ?? 1;
      const pageSize = filter.pageSize ?? 50;
      let items = [...DEMO_EVENTS];
      if (filter.sessionId && filter.sessionId !== 'ALL') {
        items = items.filter((e) => e.sessionId === filter.sessionId);
      }
      if (filter.type && filter.type !== 'ALL') {
        items = items.filter((e) => e.type === filter.type);
      }
      if (filter.state && filter.state !== 'ALL') {
        items = items.filter((e) => e.processingState === filter.state);
      }
      if (filter.decision && filter.decision !== 'ALL') {
        items = items.filter((e) => e.decision === filter.decision);
      }
      if (filter.search) {
        const q = filter.search.toLowerCase();
        items = items.filter(
          (e) =>
            e.sessionId.toLowerCase().includes(q) ||
            e.type.toLowerCase().includes(q) ||
            (e.accountId?.toLowerCase().includes(q) ?? false) ||
            (e.customerId?.toLowerCase().includes(q) ?? false) ||
            String(e.seq) === q
        );
      }
      const start = (page - 1) * pageSize;
      return {
        items: items.slice(start, start + pageSize),
        total: items.length,
        page,
        pageSize,
      };
    },

    async getEventDetail(sessionId: string, seq: number) {
      const detail = getDemoEventDetail(sessionId, seq);
      if (!detail) {
        throw new ApiRequestError(`/api/admin/events/${sessionId}/${seq}`, 404, 'NOT_FOUND', `Event ${sessionId} seq ${seq} not found.`);
      }
      return detail;
    },

    async getRuleset(sessionId: string) {
      const rs = DEMO_RULESETS[sessionId];
      if (!rs) {
        throw new ApiRequestError(`/api/admin/sessions/${sessionId}/ruleset`, 404, 'NOT_FOUND', `Ruleset unavailable for session ${sessionId}.`);
      }
      return rs;
    },

    async getLedger(sessionId: string) {
      const ledger = DEMO_LEDGERS[sessionId];
      if (!ledger) {
        throw new ApiRequestError(`/api/admin/sessions/${sessionId}/ledger`, 404, 'NOT_FOUND', `Ledger unavailable for session ${sessionId}.`);
      }
      return ledger;
    },

    async sendDecideEvent(_payload: Record<string, unknown>): Promise<ReplayResponse> {
      throw new ApiRequestError(
        '/decide',
        400,
        'DEMO_MODE_READONLY',
        'Demo mode does not execute fraud rules in the browser. Switch to Live API mode to replay events against the real Night Watch backend.'
      );
    },

    async getDiagnostics() {
      return DEMO_DIAGNOSTICS;
    },
  };
}

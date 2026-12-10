import { useEffect, useState } from 'react';
import { useEvents } from '../api/context';
import type { Decision, EventProcessingState } from '../api/types';
import { EventDetailDrawer } from '../components/EventDetailDrawer';
import { EmptyState, ErrorState, LoadingState, StatusBadge, type BadgeTone } from '../components/Primitives';

function stateTone(state: EventProcessingState): BadgeTone {
  if (state === 'OUT_OF_ORDER' || state === 'GAP_WAITING') return 'signal';
  if (state === 'STALE_SEQ' || state === 'VALIDATION_ERROR' || state === 'COMPILATION_FAILED') return 'risk';
  if (state === 'DUPLICATE') return 'hold';
  return 'neutral';
}

function decisionTone(d: Decision | null, status: number): BadgeTone {
  if (status >= 400) return 'risk';
  if (d === 'APPROVE') return 'healthy';
  if (d === 'HOLD') return 'hold';
  if (d === 'DECLINE') return 'risk';
  return 'neutral';
}

export function EventStreamPage({ selectedSession }: { selectedSession: string }) {
  const [sessionScope, setSessionScope] = useState<'ALL' | 'SELECTED'>('ALL');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [stateFilter, setStateFilter] = useState<EventProcessingState | 'ALL'>('ALL');
  const [decisionFilter, setDecisionFilter] = useState<Decision | 'ALL'>('ALL');
  const [rawSearch, setRawSearch] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [inspected, setInspected] = useState<{ sessionId: string; seq: number } | null>(null);

  useEffect(() => {
    const id = window.setTimeout(() => {
      setSearch(rawSearch);
      setPage(1);
    }, 200);
    return () => window.clearTimeout(id);
  }, [rawSearch]);

  const { data, isLoading, isError, error, refetch } = useEvents({
    sessionId: sessionScope === 'SELECTED' ? selectedSession : 'ALL',
    type: typeFilter,
    state: stateFilter,
    decision: decisionFilter,
    search,
    page,
    pageSize: 50,
  });

  if (isLoading) return <LoadingState rows={6} label="Loading event stream" />;
  if (isError || !data) {
    return (
      <ErrorState
        title="Event stream unavailable"
        message={error instanceof Error ? error.message : 'Failed to load events.'}
        onRetry={() => void refetch()}
      />
    );
  }

  return (
    <section aria-labelledby="events-heading">
      <div className="page-header">
        <div>
          <h1 id="events-heading" className="page-title">
            Event stream
          </h1>
          <p className="page-subtitle">Select any row to inspect payload, response, facts read, rule trace, and ledger effect</p>
        </div>
        <span className="section-meta mono">{data.total} matching events</span>
      </div>

      <div className="filter-bar" role="search" aria-label="Filter events">
        <input
          type="search"
          className="filter-input mono"
          placeholder="Search session, account, seq, type…"
          aria-label="Search events"
          value={rawSearch}
          onChange={(e) => setRawSearch(e.target.value)}
        />
        <select
          className="filter-select"
          aria-label="Session scope"
          value={sessionScope}
          onChange={(e) => setSessionScope(e.target.value as 'ALL' | 'SELECTED')}
        >
          <option value="ALL">All sessions</option>
          <option value="SELECTED">Selected ({selectedSession})</option>
        </select>
        <select
          className="filter-select mono"
          aria-label="Event type filter"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
        >
          <option value="ALL">All types</option>
          {['SESSION_START', 'SESSION_END', 'RULES_UPDATE', 'TRANSFER', 'MFS_CASHOUT', 'CARD_TXN', 'BILL_PAY', 'SALARY_CREDIT', 'REMITTANCE_IN', 'LOGIN', 'SIM_SWAP', 'DEVICE_CHANGE', 'PASSWORD_RESET', 'BENEFICIARY_ADD', 'ANALYST_VERDICT'].map((t) => (
            <option key={t} value={t}>{t}</option>
          ))}
        </select>
        <select
          className="filter-select"
          aria-label="Processing state filter"
          value={stateFilter}
          onChange={(e) => setStateFilter(e.target.value as EventProcessingState | 'ALL')}
        >
          <option value="ALL">All states</option>
          <option value="PROCESSED">Processed</option>
          <option value="OUT_OF_ORDER">Out of order</option>
          <option value="DUPLICATE">Duplicate</option>
          <option value="GAP_WAITING">Gap waiting</option>
          <option value="STALE_SEQ">409 Stale seq</option>
          <option value="VALIDATION_ERROR">400 Validation</option>
          <option value="COMPILATION_FAILED">422 Compile fail</option>
        </select>
        <select
          className="filter-select"
          aria-label="Decision filter"
          value={decisionFilter}
          onChange={(e) => setDecisionFilter(e.target.value as Decision | 'ALL')}
        >
          <option value="ALL">All decisions</option>
          <option value="APPROVE">APPROVE</option>
          <option value="HOLD">HOLD</option>
          <option value="DECLINE">DECLINE</option>
          <option value="ACK">ACK</option>
        </select>
      </div>

      {data.items.length === 0 ? (
        <EmptyState
          title="No events match current filters"
          description="Clear or widen one of the active event filters."
          actionLabel="Clear filters"
          onAction={() => {
            setSessionScope('ALL');
            setTypeFilter('ALL');
            setStateFilter('ALL');
            setDecisionFilter('ALL');
            setRawSearch('');
            setSearch('');
          }}
        />
      ) : (
        <div className="table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th scope="col">Arrival</th>
                <th scope="col">Event ts</th>
                <th scope="col" className="num">Seq</th>
                <th scope="col">Type</th>
                <th scope="col">Session</th>
                <th scope="col">Account</th>
                <th scope="col">Customer</th>
                <th scope="col">State</th>
                <th scope="col">Decision</th>
                <th scope="col">Reasons</th>
                <th scope="col">Matched rules</th>
                <th scope="col" className="num">Balance after</th>
                <th scope="col" className="num">Latency</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((ev) => {
                const isSelected = inspected?.sessionId === ev.sessionId && inspected?.seq === ev.seq;
                return (
                  <tr
                    key={`${ev.sessionId}-${ev.seq}-${ev.arrivalTime}`}
                    className={`clickable${isSelected ? ' selected' : ''}`}
                    tabIndex={0}
                    onClick={() => setInspected({ sessionId: ev.sessionId, seq: ev.seq })}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setInspected({ sessionId: ev.sessionId, seq: ev.seq });
                      }
                    }}
                  >
                    <td className="mono">{ev.arrivalTime.slice(11, 19)}</td>
                    <td className="mono">{ev.eventTs.slice(11, 19)}</td>
                    <td className="num">{ev.seq}</td>
                    <td className="mono">{ev.type}</td>
                    <td className="mono">{ev.sessionId}</td>
                    <td className="mono">{ev.accountId ?? '—'}</td>
                    <td className="mono">{ev.customerId ?? '—'}</td>
                    <td>
                      <StatusBadge tone={stateTone(ev.processingState)} label={ev.processingState} mono />
                    </td>
                    <td>
                      <StatusBadge
                        tone={decisionTone(ev.decision, ev.httpStatus)}
                        label={ev.decision ?? `${ev.httpStatus} ${ev.errorCode ?? ''}`}
                        mono
                      />
                      {ev.hasFreezeAction && (
                        <span style={{ marginLeft: 4 }}>
                          <StatusBadge tone="risk" label="FREEZE" mono />
                        </span>
                      )}
                    </td>
                    <td className="mono">{ev.reasonCodes.join(', ') || '—'}</td>
                    <td className="mono">{ev.matchedRules.join(', ') || '—'}</td>
                    <td className="num">{ev.balanceAfter !== null ? ev.balanceAfter.toLocaleString() : '—'}</td>
                    <td className="num">{ev.latencyMs.toFixed(1)} ms</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <EventDetailDrawer
        sessionId={inspected?.sessionId ?? null}
        seq={inspected?.seq ?? null}
        onClose={() => setInspected(null)}
      />
    </section>
  );
}

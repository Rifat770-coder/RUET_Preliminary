import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { useEventDetail } from '../api/context';
import { EmptyState, ErrorState, LoadingState, StatusBadge } from './Primitives';

const TABS = [
  { id: 'payload', label: 'Event payload' },
  { id: 'response', label: 'Response' },
  { id: 'facts', label: 'Facts read' },
  { id: 'trace', label: 'Rule trace' },
  { id: 'ledger', label: 'Ledger effect' },
  { id: 'timing', label: 'Timing' },
] as const;

type TabId = (typeof TABS)[number]['id'];

export function EventDetailDrawer({
  sessionId,
  seq,
  onClose,
}: {
  sessionId: string | null;
  seq: number | null;
  onClose: () => void;
}) {
  const [activeTab, setActiveTab] = useState<TabId>('payload');
  const { data, isLoading, isError, error, refetch } = useEventDetail(sessionId, seq);

  useEffect(() => {
    if (!sessionId || seq === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sessionId, seq, onClose]);

  if (!sessionId || seq === null) return null;

  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} aria-hidden="true" />
      <aside
        className="detail-drawer"
        role="dialog"
        aria-modal="true"
        aria-label={`Event detail for ${sessionId} seq ${seq}`}
      >
        <div className="drawer-header">
          <div>
            <div className="mono" style={{ fontWeight: 600, fontSize: 'var(--text-sm)' }}>
              {sessionId} · seq {seq}
            </div>
            <div style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
              {data?.record.type ?? 'Inspecting event'}
            </div>
          </div>
          <button type="button" className="btn" onClick={onClose} aria-label="Close event detail drawer">
            <X size={14} aria-hidden="true" />
            Close
          </button>
        </div>

        <div className="drawer-tabs" role="tablist" aria-label="Event inspection tabs">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={activeTab === t.id}
              className="drawer-tab"
              onClick={() => setActiveTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="drawer-body" role="tabpanel">
          {isLoading && <LoadingState rows={4} label="Loading event details" />}
          {isError && (
            <ErrorState
              title="Event details unavailable"
              message={error instanceof Error ? error.message : 'Could not load event detail.'}
              onRetry={() => void refetch()}
            />
          )}
          {data && activeTab === 'payload' && (
            <pre className="code-block">{JSON.stringify(data.payload, null, 2)}</pre>
          )}
          {data && activeTab === 'response' && (
            <pre className="code-block">{JSON.stringify(data.response, null, 2)}</pre>
          )}
          {data && activeTab === 'facts' && (
            data.factsRead ? (
              <div className="table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th scope="col">Fact / feature</th>
                      <th scope="col">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.factsRead).map(([k, v]) => (
                      <tr key={k}>
                        <td className="mono">{k}</td>
                        <td className="mono">{v === null ? 'null (missing)' : JSON.stringify(v)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState
                title="No facts read"
                description="This event did not reach the rule engine, or fact telemetry is unavailable from the backend."
              />
            )
          )}
          {data && activeTab === 'trace' && (
            data.ruleTrace ? (
              <div className="table-wrap">
                <table className="ops-table">
                  <thead>
                    <tr>
                      <th scope="col">Rule ID</th>
                      <th scope="col" className="num">Priority</th>
                      <th scope="col">Result</th>
                      <th scope="col">Outcome</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.ruleTrace.map((r) => (
                      <tr key={r.ruleId}>
                        <td className="mono">{r.ruleId}</td>
                        <td className="num">{r.priority}</td>
                        <td>
                          <StatusBadge
                            tone={r.matched ? (r.decision === 'DECLINE' ? 'risk' : 'hold') : 'neutral'}
                            label={r.matched ? 'Matched' : 'No match'}
                          />
                        </td>
                        <td className="mono">
                          {r.decision} / {r.reason}
                          {r.freeze ? ' + FREEZE' : ''}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState
                title="Rule trace unavailable"
                description="Backend did not return a per-rule evaluation trace for this event."
              />
            )
          )}
          {data && activeTab === 'ledger' && (
            data.ledgerEffect ? (
              <div className="metric-strip">
                <div className="metric-tile">
                  <span className="metric-label">Account</span>
                  <span className="metric-value mono">{data.ledgerEffect.accountId}</span>
                </div>
                <div className="metric-tile">
                  <span className="metric-label">Before</span>
                  <span className="metric-value mono">{data.ledgerEffect.before.toLocaleString()}</span>
                </div>
                <div className="metric-tile">
                  <span className="metric-label">Delta</span>
                  <span className="metric-value mono">{data.ledgerEffect.delta.toLocaleString()}</span>
                </div>
                <div className="metric-tile">
                  <span className="metric-label">After</span>
                  <span className="metric-value mono">{data.ledgerEffect.after.toLocaleString()}</span>
                </div>
                <div className="metric-tile">
                  <span className="metric-label">Effect</span>
                  <span className="metric-sub">{data.ledgerEffect.effect}</span>
                </div>
              </div>
            ) : (
              <EmptyState
                title="No ledger mutation"
                description="Non-money event or rejected request with no balance change."
              />
            )
          )}
          {data && activeTab === 'timing' && (
            <div className="metric-strip">
              <div className="metric-tile">
                <span className="metric-label">Event ts (logical)</span>
                <span className="metric-sub mono">{data.timing.eventTs}</span>
              </div>
              <div className="metric-tile">
                <span className="metric-label">Received at (network)</span>
                <span className="metric-sub mono">{data.timing.receivedAt}</span>
              </div>
              <div className="metric-tile">
                <span className="metric-label">Processing latency</span>
                <span className="metric-value mono">{data.timing.processingMs.toFixed(2)} ms</span>
              </div>
              <div className="metric-tile">
                <span className="metric-label">OOO wait</span>
                <span className="metric-value mono">
                  {data.timing.outOfOrderWaitMs !== null ? `${data.timing.outOfOrderWaitMs} ms` : 'Unavailable'}
                </span>
              </div>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}

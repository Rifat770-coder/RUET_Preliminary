import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { useSessionDetail } from '../api/context';
import { ErrorState, LoadingState, StatusBadge } from '../components/Primitives';

export function SessionWorkspacePage() {
  const { sessionId = '' } = useParams();
  const { data, isLoading, isError, error, refetch } = useSessionDetail(sessionId);

  if (isLoading) return <LoadingState rows={6} label={`Loading session ${sessionId}`} />;
  if (isError || !data) {
    return (
      <ErrorState
        title={`Session ${sessionId} unavailable`}
        message={error instanceof Error ? error.message : 'Failed to load session workspace.'}
        onRetry={() => void refetch()}
      />
    );
  }

  const { summary, events, ledger, ruleset } = data;

  return (
    <section aria-labelledby="ws-heading">
      <div className="page-header">
        <div>
          <Link to="/sessions" className="section-meta" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginBottom: 4 }}>
            <ArrowLeft size={12} aria-hidden="true" />
            All sessions
          </Link>
          <h1 id="ws-heading" className="page-title">
            Session <span className="mono">{summary.sessionId}</span>
          </h1>
          <p className="page-subtitle">{summary.night ?? 'Simulated night workspace'}</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <Link to="/events" className="btn">Event stream</Link>
          <Link to="/rules" className="btn">Ruleset</Link>
          <Link to="/ledger" className="btn">Ledger</Link>
        </div>
      </div>

      {/* Summary strip */}
      <div className="ops-section metric-strip">
        <div className="metric-tile">
          <span className="metric-label">Status</span>
          <span className="metric-value">
            <StatusBadge tone={summary.status === 'error' ? 'risk' : summary.status === 'active' ? 'healthy' : 'neutral'} label={summary.status} />
          </span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Next expected seq</span>
          <span className="metric-value mono">{summary.nextExpectedSeq}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Active ruleset</span>
          <span className="metric-value mono">{ruleset?.version ?? summary.rulesetVersion ?? '—'}</span>
          <span className="metric-sub">{ruleset?.compileStatus ?? 'Unavailable'}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Open holds</span>
          <span className="metric-value mono">{summary.openHolds}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Frozen accounts</span>
          <span className="metric-value mono">{summary.frozenAccountCount}</span>
        </div>
      </div>

      {/* Accounts & timeline */}
      <div className="ops-section split-grid">
        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Account balances</h2>
            <span className="section-meta mono">{ledger.accounts.length} accounts</span>
          </div>
          <div className="table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th scope="col">Account</th>
                  <th scope="col" className="num">Opening</th>
                  <th scope="col" className="num">Reserved</th>
                  <th scope="col" className="num">Available</th>
                  <th scope="col">State</th>
                </tr>
              </thead>
              <tbody>
                {ledger.accounts.map((a) => (
                  <tr key={a.accountId}>
                    <td className="mono">{a.accountId}</td>
                    <td className="num">{a.openingBalance.toLocaleString()}</td>
                    <td className="num">{a.reservedAmount.toLocaleString()}</td>
                    <td className="num">{a.availableBalance.toLocaleString()}</td>
                    <td>
                      <StatusBadge tone={a.frozen ? 'risk' : 'healthy'} label={a.frozen ? 'FROZEN' : 'Active'} mono={a.frozen} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Event timeline</h2>
            <span className="section-meta mono">{events.length} events</span>
          </div>
          <div className="table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th scope="col" className="num">Seq</th>
                  <th scope="col">Type</th>
                  <th scope="col">State</th>
                  <th scope="col">Decision</th>
                  <th scope="col" className="num">Latency</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.seq}>
                    <td className="num">{e.seq}</td>
                    <td className="mono">{e.type}</td>
                    <td>
                      <StatusBadge
                        tone={e.processingState === 'OUT_OF_ORDER' ? 'signal' : e.httpStatus >= 400 ? 'risk' : 'neutral'}
                        label={e.processingState}
                        mono
                      />
                    </td>
                    <td className="mono">{e.decision ?? e.errorCode ?? '—'}</td>
                    <td className="num">{e.latencyMs.toFixed(1)} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}

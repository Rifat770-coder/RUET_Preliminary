import { useMemo, useState } from 'react';
import { useDiagnostics } from '../api/context';
import { ErrorState, LoadingState, StatusBadge } from '../components/Primitives';

export function DiagnosticsPage() {
  const { data, isLoading, isError, error, refetch } = useDiagnostics();
  const [sessionFilter, setSessionFilter] = useState('');
  const [levelFilter, setLevelFilter] = useState<'ALL' | 'INFO' | 'WARN' | 'ERROR'>('ALL');

  const filteredLogs = useMemo(() => {
    if (!data) return [];
    return data.recentLogs.filter((l) => {
      if (levelFilter !== 'ALL' && l.level !== levelFilter) return false;
      if (sessionFilter && !l.sessionId.toLowerCase().includes(sessionFilter.toLowerCase())) return false;
      return true;
    });
  }, [data, levelFilter, sessionFilter]);

  if (isLoading) return <LoadingState rows={6} label="Loading diagnostics" />;
  if (isError || !data) {
    return (
      <ErrorState
        title="Diagnostics unavailable"
        message={error instanceof Error ? error.message : 'Failed to load diagnostics.'}
        onRetry={() => void refetch()}
      />
    );
  }

  const maxBucket = Math.max(1, ...data.latencyHistogram.map((b) => b.count));

  return (
    <section aria-labelledby="diag-heading">
      <div className="page-header">
        <div>
          <h1 id="diag-heading" className="page-title">
            Diagnostics
          </h1>
          <p className="page-subtitle">Latency histogram, error distribution, ordering rates, and redacted structured logs</p>
        </div>
        <span className="section-meta">Secrets and raw credentials are never displayed</span>
      </div>

      {/* Key rate tiles */}
      <div className="ops-section metric-strip">
        <div className="metric-tile">
          <span className="metric-label">Duplicate rate</span>
          <span className="metric-value mono">{data.duplicateRatePct.toFixed(1)}%</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Out-of-order rate</span>
          <span className="metric-value mono">{data.outOfOrderRatePct.toFixed(1)}%</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Stale seq rate</span>
          <span className="metric-value mono">{data.staleSeqRatePct.toFixed(1)}%</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Compile failures</span>
          <span className="metric-value mono" style={{ color: data.compileFailures > 0 ? 'var(--status-risk)' : undefined }}>
            {data.compileFailures}
          </span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Active sessions</span>
          <span className="metric-value mono">{data.activeSessionCount}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Events in memory</span>
          <span className="metric-value mono">{data.totalEventsInMemory}</span>
        </div>
      </div>

      {/* Histogram + Status/Error distributions */}
      <div className="ops-section split-grid">
        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Request latency histogram</h2>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {data.latencyHistogram.map((b) => (
              <div key={b.bucket} style={{ display: 'grid', gridTemplateColumns: '64px 1fr 36px', alignItems: 'center', gap: 8, fontSize: 'var(--text-xs)' }}>
                <span className="mono">{b.bucket}</span>
                <div style={{ height: 10, background: 'var(--bg-subtle)', border: '1px solid var(--border-hairline)' }}>
                  <div style={{ height: '100%', width: `${(b.count / maxBucket) * 100}%`, background: 'var(--status-healthy)' }} />
                </div>
                <span className="num">{b.count}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Status and error distribution</h2>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
            {data.statusDistribution.map((s) => (
              <StatusBadge
                key={s.status}
                tone={s.status.startsWith('2') ? 'healthy' : 'risk'}
                label={`HTTP ${s.status}: ${s.count}`}
                mono
              />
            ))}
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {data.errorDistribution.length === 0 ? (
              <span className="section-meta">No error codes recorded.</span>
            ) : (
              data.errorDistribution.map((e) => (
                <StatusBadge key={e.code} tone="risk" label={`${e.code}: ${e.count}`} mono />
              ))
            )}
          </div>
        </div>
      </div>

      {/* Slowest requests */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">Slowest requests</h2>
        </div>
        <div className="table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th scope="col">Session</th>
                <th scope="col" className="num">Seq</th>
                <th scope="col">Type</th>
                <th scope="col">Status</th>
                <th scope="col">Ruleset</th>
                <th scope="col" className="num">Latency</th>
              </tr>
            </thead>
            <tbody>
              {data.slowestRequests.map((r) => (
                <tr key={`${r.sessionId}-${r.seq}`}>
                  <td className="mono">{r.sessionId}</td>
                  <td className="num">{r.seq}</td>
                  <td className="mono">{r.type}</td>
                  <td className="mono">{r.httpStatus}</td>
                  <td className="mono">{r.rulesetVersion ?? '—'}</td>
                  <td className="num">{r.latencyMs.toFixed(1)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Recent structured logs */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">Recent structured logs</h2>
        </div>
        <div className="filter-bar" role="search" aria-label="Filter logs">
          <input
            type="search"
            className="filter-input mono"
            placeholder="Filter logs by session ID…"
            aria-label="Filter logs by session ID"
            value={sessionFilter}
            onChange={(e) => setSessionFilter(e.target.value)}
          />
          <select
            className="filter-select"
            aria-label="Log level filter"
            value={levelFilter}
            onChange={(e) => setLevelFilter(e.target.value as typeof levelFilter)}
          >
            <option value="ALL">All levels</option>
            <option value="INFO">INFO</option>
            <option value="WARN">WARN</option>
            <option value="ERROR">ERROR</option>
          </select>
        </div>
        <div className="table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Level</th>
                <th scope="col">Session</th>
                <th scope="col" className="num">Seq</th>
                <th scope="col">Status</th>
                <th scope="col" className="num">Latency</th>
                <th scope="col">Message</th>
              </tr>
            </thead>
            <tbody>
              {filteredLogs.map((l, idx) => (
                <tr key={`${l.ts}-${idx}`}>
                  <td className="mono">{l.ts.slice(11, 19)}</td>
                  <td>
                    <StatusBadge tone={l.level === 'INFO' ? 'neutral' : l.level === 'WARN' ? 'signal' : 'risk'} label={l.level} mono />
                  </td>
                  <td className="mono">{l.sessionId}</td>
                  <td className="num">{l.seq ?? '—'}</td>
                  <td className="mono">{l.status}</td>
                  <td className="num">{l.latencyMs.toFixed(1)} ms</td>
                  <td>{l.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

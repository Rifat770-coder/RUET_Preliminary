import { Link, useNavigate } from 'react-router-dom';
import { AlertTriangle, ChevronRight } from 'lucide-react';
import { useOverview } from '../api/context';
import type { Decision, LatencyPoint } from '../api/types';
import { ErrorState, LoadingState, StatusBadge, type BadgeTone } from '../components/Primitives';

function decisionTone(d: Decision | null, status: number): BadgeTone {
  if (status >= 400) return 'risk';
  if (d === 'APPROVE') return 'healthy';
  if (d === 'HOLD') return 'hold';
  if (d === 'DECLINE') return 'risk';
  return 'neutral';
}

function LatencyChart({ series }: { series: LatencyPoint[] }) {
  if (!series.length) {
    return <p className="section-meta">Latency series unavailable.</p>;
  }
  const w = 420;
  const h = 112;
  const padL = 28;
  const padR = 8;
  const padT = 8;
  const padB = 20;
  const maxVal = Math.max(4, ...series.map((p) => p.p99)) * 1.15;
  const stepX = series.length > 1 ? (w - padL - padR) / (series.length - 1) : 0;

  const toPath = (key: 'p50' | 'p95' | 'p99') =>
    series
      .map((pt, i) => {
        const x = padL + i * stepX;
        const y = padT + (1 - pt[key] / maxVal) * (h - padT - padB);
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');

  return (
    <div>
      <svg
        viewBox={`0 0 ${w} ${h}`}
        width="100%"
        height="112"
        role="img"
        aria-label="API latency time series for p50, p95, and p99 in milliseconds"
      >
        {[0, 0.5, 1].map((frac) => {
          const y = padT + (1 - frac) * (h - padT - padB);
          const val = (frac * maxVal).toFixed(1);
          return (
            <g key={frac}>
              <line x1={padL} x2={w - padR} y1={y} y2={y} stroke="var(--border-hairline)" strokeWidth="1" />
              <text x={padL - 4} y={y + 3} textAnchor="end" fill="var(--text-muted)" fontSize="9" fontFamily="var(--font-mono)">
                {val}
              </text>
            </g>
          );
        })}
        <path d={toPath('p99')} fill="none" stroke="var(--status-risk)" strokeWidth="1.5" />
        <path d={toPath('p95')} fill="none" stroke="var(--accent-signal)" strokeWidth="1.5" />
        <path d={toPath('p50')} fill="none" stroke="var(--status-healthy)" strokeWidth="1.75" />
        {series.map((pt, i) => (
          <text
            key={pt.time}
            x={padL + i * stepX}
            y={h - 4}
            textAnchor="middle"
            fill="var(--text-muted)"
            fontSize="9"
            fontFamily="var(--font-mono)"
          >
            {pt.time}
          </text>
        ))}
      </svg>
      <div style={{ display: 'flex', gap: 14, fontSize: 'var(--text-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
        <span><span className="dist-dot" style={{ background: 'var(--status-healthy)' }} />p50</span>
        <span><span className="dist-dot" style={{ background: 'var(--accent-signal)' }} />p95</span>
        <span><span className="dist-dot" style={{ background: 'var(--status-risk)' }} />p99 (ms)</span>
      </div>
    </div>
  );
}

export function CommandCenterPage({ onSelectSession }: { onSelectSession: (sid: string) => void }) {
  const navigate = useNavigate();
  const { data, isLoading, isError, error, refetch } = useOverview();

  if (isLoading) return <LoadingState rows={6} label="Loading command center metrics" />;
  if (isError || !data) {
    return (
      <ErrorState
        title="Command center metrics unavailable"
        message={error instanceof Error ? error.message : 'Failed to load overview metrics.'}
        onRetry={() => void refetch()}
      />
    );
  }

  const dist = data.decisionDistribution;
  const totalDec = dist.APPROVE + dist.HOLD + dist.DECLINE + dist.ACK || 1;

  return (
    <section aria-labelledby="cc-heading">
      <div className="page-header">
        <div>
          <h1 id="cc-heading" className="page-title">
            Command center
          </h1>
          <p className="page-subtitle">Real-time Night Watch operational posture and risk attention</p>
        </div>
        <span className="section-meta mono">Updated {data.updatedAt}</span>
      </div>

      {/* Dense metric strip */}
      <div className="ops-section">
        <div className="metric-strip" role="region" aria-label="Operational metrics">
          <div className="metric-tile">
            <span className="metric-label">Service health</span>
            <span className="metric-value">
              <StatusBadge
                tone={data.health === 'healthy' ? 'healthy' : data.health === 'degraded' ? 'signal' : 'risk'}
                label={data.health === 'healthy' ? 'Healthy' : data.health === 'degraded' ? 'Degraded' : 'Offline'}
              />
            </span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">API latency (p95)</span>
            <span className="metric-value mono">{data.latencyMs.p95.toFixed(1)} ms</span>
            <span className="metric-sub mono">p50 {data.latencyMs.p50.toFixed(1)} · p99 {data.latencyMs.p99.toFixed(1)}</span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Requests / min</span>
            <span className="metric-value mono">{data.requestsPerMin}</span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Active sessions</span>
            <span className="metric-value mono">{data.activeSessions}</span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Events processed</span>
            <span className="metric-value mono">{data.eventsProcessed}</span>
            <span className="metric-sub mono">Dup {data.duplicateEvents} · OOO {data.outOfOrderEvents}</span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Open holds</span>
            <span className="metric-value mono" style={{ color: data.openHolds > 0 ? 'var(--status-hold)' : undefined }}>
              {data.openHolds}
            </span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Frozen accounts</span>
            <span className="metric-value mono" style={{ color: data.frozenAccounts > 0 ? 'var(--status-risk)' : undefined }}>
              {data.frozenAccounts}
            </span>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Compile failures</span>
            <span className="metric-value mono" style={{ color: data.compileFailures > 0 ? 'var(--status-risk)' : undefined }}>
              {data.compileFailures}
            </span>
          </div>
        </div>
      </div>

      {/* Latency chart + decision distribution */}
      <div className="ops-section split-grid">
        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Latency trend</h2>
            <span className="section-meta">Dhaka window</span>
          </div>
          <LatencyChart series={data.latencySeries} />
        </div>

        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Decision distribution</h2>
            <span className="section-meta mono">{totalDec} decisions</span>
          </div>
          <div className="dist-bar" role="img" aria-label="Decision distribution bar">
            <div style={{ width: `${(dist.APPROVE / totalDec) * 100}%`, background: 'var(--status-healthy)' }} />
            <div style={{ width: `${(dist.HOLD / totalDec) * 100}%`, background: 'var(--status-hold)' }} />
            <div style={{ width: `${(dist.DECLINE / totalDec) * 100}%`, background: 'var(--status-risk)' }} />
            <div style={{ width: `${(dist.ACK / totalDec) * 100}%`, background: 'var(--status-neutral)' }} />
          </div>
          <div className="dist-legend">
            {(
              [
                ['APPROVE', dist.APPROVE, 'var(--status-healthy)'],
                ['HOLD', dist.HOLD, 'var(--status-hold)'],
                ['DECLINE', dist.DECLINE, 'var(--status-risk)'],
                ['ACK', dist.ACK, 'var(--status-neutral)'],
              ] as const
            ).map(([label, count, color]) => (
              <div key={label} className="dist-row">
                <span>
                  <span className="dist-dot" style={{ background: color }} />
                  <span className="mono">{label}</span>
                </span>
                <span className="mono">{count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* What needs attention */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">What needs attention</h2>
          <span className="section-meta">{data.attentionItems.length} active signals</span>
        </div>
        <ul className="attention-list">
          {data.attentionItems.map((item) => (
            <li key={item.id} className="attention-item">
              <Link to={item.linkTo} className="attention-link">
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <StatusBadge
                    tone={item.severity}
                    label={item.severity === 'risk' ? 'Risk' : item.severity === 'hold' ? 'Capacity' : 'Ordering'}
                    icon={<AlertTriangle size={11} aria-hidden="true" />}
                  />
                  <div>
                    <div className="attention-summary">{item.summary}</div>
                    <div className="attention-detail">{item.detail}</div>
                  </div>
                </div>
                <ChevronRight size={15} color="var(--text-muted)" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      </div>

      {/* Recent activity */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">Recent activity</h2>
          <Link to="/events" className="section-meta">
            View full event stream →
          </Link>
        </div>
        <div className="table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th scope="col">Timestamp</th>
                <th scope="col">Session</th>
                <th scope="col" className="num">Seq</th>
                <th scope="col">Event type</th>
                <th scope="col">Decision / status</th>
                <th scope="col">Account</th>
                <th scope="col">Ruleset</th>
                <th scope="col" className="num">Latency</th>
              </tr>
            </thead>
            <tbody>
              {data.recentActivity.map((row) => (
                <tr
                  key={`${row.sessionId}-${row.seq}-${row.ts}`}
                  className="clickable"
                  tabIndex={0}
                  onClick={() => {
                    onSelectSession(row.sessionId);
                    navigate(`/sessions/${encodeURIComponent(row.sessionId)}`);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectSession(row.sessionId);
                      navigate(`/sessions/${encodeURIComponent(row.sessionId)}`);
                    }
                  }}
                >
                  <td className="mono">{row.ts.slice(11, 19)}</td>
                  <td className="mono">{row.sessionId}</td>
                  <td className="num">{row.seq}</td>
                  <td className="mono">{row.type}</td>
                  <td>
                    <StatusBadge
                      tone={decisionTone(row.decision, row.httpStatus)}
                      label={row.decision ?? `HTTP ${row.httpStatus}`}
                      mono
                    />
                  </td>
                  <td className="mono">{row.accountId ?? '—'}</td>
                  <td className="mono">{row.rulesetVersion ?? '—'}</td>
                  <td className="num">{row.latencyMs.toFixed(1)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

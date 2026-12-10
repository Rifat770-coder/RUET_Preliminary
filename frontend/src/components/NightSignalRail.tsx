export interface NightSignalProps {
  health: 'healthy' | 'degraded' | 'offline';
  activeSessions: number;
  openHolds: number;
  frozenAccounts: number;
  p50Ms: number;
  p95Ms: number;
  p99Ms: number;
}

export function NightSignalRail({
  health,
  activeSessions,
  openHolds,
  frozenAccounts,
  p50Ms,
  p95Ms,
  p99Ms,
}: NightSignalProps) {
  const healthLabel =
    health === 'healthy' ? 'Service healthy' : health === 'degraded' ? 'Service degraded' : 'Service offline';

  return (
    <div className="night-signal-rail" role="region" aria-label="Night signal telemetry">
      <span className="signal-item">
        <span className={`signal-dot ${health}`} aria-hidden="true" />
        <strong>{healthLabel}</strong>
      </span>
      <span className="signal-sep" aria-hidden="true">|</span>
      <span className="signal-item">
        Active sessions: <strong className="mono">{activeSessions}</strong>
      </span>
      <span className="signal-sep" aria-hidden="true">|</span>
      <span className="signal-item">
        Risk pressure:{' '}
        <strong className="mono" style={{ color: openHolds > 0 ? 'var(--status-hold)' : undefined }}>
          {openHolds} open hold{openHolds === 1 ? '' : 's'}
        </strong>
        {' · '}
        <strong className="mono" style={{ color: frozenAccounts > 0 ? 'var(--status-risk)' : undefined }}>
          {frozenAccounts} frozen
        </strong>
      </span>
      <span className="signal-sep" aria-hidden="true">|</span>
      <span className="signal-item">
        Latency:{' '}
        <span className="mono">
          p50 {p50Ms.toFixed(1)}ms · p95 {p95Ms.toFixed(1)}ms · p99 {p99Ms.toFixed(1)}ms
        </span>
      </span>
    </div>
  );
}

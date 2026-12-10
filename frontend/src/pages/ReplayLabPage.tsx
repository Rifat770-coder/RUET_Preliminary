import { useRef, useState } from 'react';
import { Download, Pause, Play, RotateCcw, ShieldAlert, StepForward, Upload } from 'lucide-react';
import { useApi } from '../api/context';
import { NIGHT_0_FIXTURE, type NightDelivery, type NightFile } from '../api/night0Fixture';
import { ErrorState, StatusBadge } from '../components/Primitives';

const GRADED_FIELDS = ['decision', 'reason_codes', 'matched_rules', 'actions', 'balance_after', 'facts'] as const;

interface StepResult {
  seq: number;
  type: string;
  expectedStatus: number;
  actualStatus: number;
  expectedBody: Record<string, unknown>;
  actualBody: Record<string, unknown>;
  latencyMs: number;
  diffs: string[];
}

function diffDelivery(d: NightDelivery, actualStatus: number, actualBody: Record<string, unknown>): string[] {
  const diffs: string[] = [];
  if (actualStatus !== d.status) {
    diffs.push(`status: got ${actualStatus}, expected ${d.status}`);
  }
  for (const field of GRADED_FIELDS) {
    if (field in d.body) {
      const want = JSON.stringify(d.body[field]);
      const got = JSON.stringify(actualBody[field]);
      if (want !== got) {
        diffs.push(`${field}: got ${got}, expected ${want}`);
      }
    }
  }
  return diffs;
}

export function ReplayLabPage() {
  const { liveClient } = useApi();
  const [nightFile, setNightFile] = useState<NightFile>(NIGHT_0_FIXTURE);
  const [orderView, setOrderView] = useState<'delivery' | 'logical'>('delivery');
  const [results, setResults] = useState<StepResult[]>([]);
  const [cursor, setCursor] = useState(0);
  const [running, setRunning] = useState(false);
  const [replayError, setReplayError] = useState<string | null>(null);
  const [selectedSeq, setSelectedSeq] = useState<number | null>(null);
  const [allowLocalAdversarial, setAllowLocalAdversarial] = useState(false);
  const [advLog, setAdvLog] = useState<string[]>([]);
  const pausedRef = useRef(false);

  // Give each replay run a fresh session_id suffix so repeated replays against a live server never collide on seq=1
  const [runTag, setRunTag] = useState(() => `R${Date.now().toString().slice(-4)}`);

  const deliveries =
    orderView === 'logical'
      ? [...nightFile.deliveries].sort((a, b) => a.event.seq - b.event.seq)
      : nightFile.deliveries;

  const rewriteSession = (ev: Record<string, unknown>) => ({
    ...ev,
    session_id: `${String(ev.session_id)}-${runTag}`,
  });

  async function executeIndex(idx: number): Promise<boolean> {
    const d = nightFile.deliveries[idx];
    if (!d) return false;
    setReplayError(null);
    try {
      const reply = await liveClient.sendDecideEvent(rewriteSession(d.event));
      const diffs = diffDelivery(d, reply.status, reply.body);
      const item: StepResult = {
        seq: d.event.seq,
        type: d.event.type,
        expectedStatus: d.status,
        actualStatus: reply.status,
        expectedBody: d.body,
        actualBody: reply.body,
        latencyMs: reply.latencyMs,
        diffs,
      };
      setResults((prev) => [...prev, item]);
      setSelectedSeq(d.event.seq);
      setCursor(idx + 1);
      return true;
    } catch (err) {
      setReplayError(err instanceof Error ? err.message : 'Failed to call POST /decide');
      return false;
    }
  }

  async function handleRunAll() {
    pausedRef.current = false;
    setRunning(true);
    for (let i = cursor; i < nightFile.deliveries.length; i++) {
      if (pausedRef.current) break;
      const ok = await executeIndex(i);
      if (!ok) break;
    }
    setRunning(false);
  }

  function handleReset() {
    pausedRef.current = true;
    setRunning(false);
    setResults([]);
    setCursor(0);
    setReplayError(null);
    setSelectedSeq(null);
    setRunTag(`R${Date.now().toString().slice(-4)}`);
  }

  async function handleFileUpload(file: File | undefined) {
    if (!file) return;
    setReplayError(null);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as NightFile;
      if (!parsed || !Array.isArray(parsed.deliveries)) {
        throw new Error('Uploaded JSON must contain a deliveries array.');
      }
      setNightFile(parsed);
      handleReset();
    } catch (err) {
      setReplayError(err instanceof Error ? err.message : 'Invalid JSON file.');
    }
  }

  function handleExportReport() {
    const report = {
      night: nightFile.night,
      runSessionSuffix: runTag,
      totalDeliveries: nightFile.deliveries.length,
      replayed: results.length,
      mismatches: results.filter((r) => r.diffs.length > 0).length,
      results,
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `night-watch-replay-${nightFile.night}-${runTag}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function runAdversarial(scenario: string) {
    if (!allowLocalAdversarial) return;
    const sid = `ADV-${scenario}-${Date.now().toString().slice(-4)}`;
    const ts = '2026-12-10T23:10:00+06:00';
    const start = {
      session_id: sid, seq: 1, type: 'SESSION_START', ts, received_at: ts,
      config: {
        night_start: '2026-12-10T22:30:00+06:00', night_end: '2026-12-11T04:00:00+06:00',
        hold_capacity_per_hour: 2, gap_timeout_ms: 1500,
        accounts: [{ account_id: 'A-1', customer_id: 'C-1', balance: 50000 }],
        rules: {
          version: 'R-ADV',
          default: { decision: 'APPROVE', reason: 'NONE' },
          rules: [{
            id: 'R-H', priority: 10, enabled: true,
            text: 'If the amount is 20000 Taka or more, then hold it for the analysts as an account takeover, and keep checking the rest.',
          }],
        },
      },
    };
    const tx = (seq: number, amount: number, sec = '10') => ({
      session_id: sid, seq, type: 'TRANSFER',
      ts: `2026-12-10T23:15:${sec}+06:00`, received_at: `2026-12-10T23:15:${sec}+06:00`,
      customer: { id: 'C-1', segment: 'SALARIED', age_band: '26-35', account_age_days: 365, last_active_days: 1, avg_monthly_out: 30000, home_geo: 'Dhaka' },
      account_id: 'A-1', amount, rail: 'NPSB', device_id: 'D-1', geo: 'Dhaka',
      counterparty: { account_id: 'X-1', bank: 'Bank', name: 'Payee', first_seen: null },
    });

    try {
      await liveClient.sendDecideEvent(start);
      if (scenario === 'duplicate') {
        const r1 = await liveClient.sendDecideEvent(tx(2, 5000));
        const r2 = await liveClient.sendDecideEvent(tx(2, 5000));
        setAdvLog((prev) => [`[duplicate ${sid}] 1st=${r1.body.balance_after}, 2nd=${r2.body.balance_after} (identical=${JSON.stringify(r1.body) === JSON.stringify(r2.body)})`, ...prev]);
      } else if (scenario === 'simultaneous') {
        const [a, b] = await Promise.all([
          liveClient.sendDecideEvent(tx(2, 40000, '01')),
          liveClient.sendDecideEvent(tx(3, 40000, '02')),
        ]);
        setAdvLog((prev) => [`[simultaneous ${sid}] seq2=${a.body.decision}(bal=${a.body.balance_after}), seq3=${b.body.decision}(${JSON.stringify(b.body.reason_codes)})`, ...prev]);
      } else if (scenario === 'ooo') {
        const p3 = liveClient.sendDecideEvent(tx(3, 1000, '02'));
        await new Promise((r) => setTimeout(r, 40));
        const r2 = await liveClient.sendDecideEvent(tx(2, 2000, '01'));
        const r3 = await p3;
        setAdvLog((prev) => [`[ooo 1,3,2 ${sid}] seq2 bal=${r2.body.balance_after}, seq3 bal=${r3.body.balance_after}`, ...prev]);
      } else if (scenario === 'verdict') {
        const h = await liveClient.sendDecideEvent(tx(2, 25000, '01'));
        const v = await liveClient.sendDecideEvent({ session_id: sid, seq: 3, type: 'ANALYST_VERDICT', ts: '2026-12-10T23:16:00+06:00', received_at: '2026-12-10T23:16:00+06:00', ref_seq: 2, verdict: 'FRAUD' });
        const after = await liveClient.sendDecideEvent(tx(4, 1000, '05'));
        setAdvLog((prev) => [`[hold+fraud ${sid}] hold bal=${h.body.balance_after} -> verdict=${v.body.decision} -> next bal=${after.body.balance_after}`, ...prev]);
      }
    } catch (err) {
      setAdvLog((prev) => [`[${scenario} ERROR] ${err instanceof Error ? err.message : 'Request failed'}`, ...prev]);
    }
  }

  const inspectedResult = results.find((r) => r.seq === selectedSeq) ?? results[results.length - 1] ?? null;
  const mismatchCount = results.filter((r) => r.diffs.length > 0).length;
  const lastBalance = [...results].reverse().find((r) => typeof r.actualBody.balance_after === 'number')?.actualBody.balance_after;

  return (
    <section aria-labelledby="replay-heading">
      <div className="page-header">
        <div>
          <h1 id="replay-heading" className="page-title">
            Replay lab
          </h1>
          <p className="page-subtitle">
            Replays deliveries against live <span className="mono">POST /decide</span> and diffs every graded field
          </p>
        </div>
        <StatusBadge tone="signal" label="Practice night — not the hidden test set" />
      </div>

      {/* Controls */}
      <div className="filter-bar">
        <button type="button" className="btn" onClick={() => void handleRunAll()} disabled={running || cursor >= nightFile.deliveries.length}>
          <Play size={14} aria-hidden="true" />
          Run all
        </button>
        <button type="button" className="btn" onClick={() => { pausedRef.current = true; setRunning(false); }} disabled={!running}>
          <Pause size={14} aria-hidden="true" />
          Pause
        </button>
        <button type="button" className="btn" onClick={() => void executeIndex(cursor)} disabled={running || cursor >= nightFile.deliveries.length}>
          <StepForward size={14} aria-hidden="true" />
          Step ({cursor}/{nightFile.deliveries.length})
        </button>
        <button type="button" className="btn" onClick={handleReset}>
          <RotateCcw size={14} aria-hidden="true" />
          Reset
        </button>
        <label className="btn" style={{ cursor: 'pointer' }}>
          <Upload size={14} aria-hidden="true" />
          Upload JSON
          <input
            type="file"
            accept=".json,application/json"
            className="sr-only"
            onChange={(e) => void handleFileUpload(e.target.files?.[0])}
          />
        </label>
        <button type="button" className="btn" onClick={handleExportReport} disabled={results.length === 0}>
          <Download size={14} aria-hidden="true" />
          Export report
        </button>
        <select
          className="filter-select"
          aria-label="Timeline order view"
          value={orderView}
          onChange={(e) => setOrderView(e.target.value as 'delivery' | 'logical')}
          style={{ marginLeft: 'auto' }}
        >
          <option value="delivery">Delivery order</option>
          <option value="logical">Logical seq order</option>
        </select>
      </div>

      {replayError && (
        <div className="ops-section">
          <ErrorState title="Replay request failed" message={replayError} onRetry={() => void executeIndex(cursor)} />
        </div>
      )}

      {/* Summary strip */}
      <div className="ops-section metric-strip">
        <div className="metric-tile">
          <span className="metric-label">Night file</span>
          <span className="metric-value mono">{nightFile.night}</span>
          <span className="metric-sub mono">Session suffix -{runTag}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Progress</span>
          <span className="metric-value mono">{results.length} / {nightFile.deliveries.length}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Field mismatches</span>
          <span className="metric-value mono" style={{ color: mismatchCount > 0 ? 'var(--status-risk)' : 'var(--status-healthy)' }}>
            {mismatchCount}
          </span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Final balance</span>
          <span className="metric-value mono">{typeof lastBalance === 'number' ? lastBalance.toLocaleString() : '—'}</span>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Reference Taka saved</span>
          <span className="metric-value mono">{nightFile.saved_reference ?? '—'}</span>
        </div>
      </div>

      {/* Timeline + Diff viewer */}
      <div className="ops-section split-grid">
        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">{orderView === 'delivery' ? 'Delivery timeline' : 'Logical seq timeline'}</h2>
            <span className="section-meta mono">{deliveries.length} deliveries</span>
          </div>
          <div className="table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th scope="col" className="num">Seq</th>
                  <th scope="col">Wave</th>
                  <th scope="col">Type</th>
                  <th scope="col">Expected</th>
                  <th scope="col">Actual</th>
                  <th scope="col">Match</th>
                </tr>
              </thead>
              <tbody>
                {deliveries.map((d) => {
                  const res = results.find((r) => r.seq === d.event.seq);
                  return (
                    <tr
                      key={d.event.seq}
                      className={`clickable${selectedSeq === d.event.seq ? ' selected' : ''}`}
                      tabIndex={0}
                      onClick={() => setSelectedSeq(d.event.seq)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          setSelectedSeq(d.event.seq);
                        }
                      }}
                    >
                      <td className="num">{d.event.seq}</td>
                      <td className="mono">{d.wave ?? 'seq'}</td>
                      <td className="mono">{d.event.type}</td>
                      <td className="mono">{String(d.body.decision ?? d.status)}</td>
                      <td className="mono">{res ? String(res.actualBody.decision ?? res.actualStatus) : 'Pending'}</td>
                      <td>
                        {!res ? (
                          <StatusBadge tone="neutral" label="Pending" />
                        ) : res.diffs.length === 0 ? (
                          <StatusBadge tone="healthy" label="Exact match" />
                        ) : (
                          <StatusBadge tone="risk" label={`${res.diffs.length} diff`} />
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Actual vs expected diff</h2>
            {inspectedResult && <span className="section-meta mono">seq {inspectedResult.seq} ({inspectedResult.latencyMs} ms)</span>}
          </div>
          {!inspectedResult ? (
            <p className="section-meta">Run a step to compare actual backend output against expected Night 0 responses.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {inspectedResult.diffs.length > 0 ? (
                <div className="state-panel error" style={{ padding: 10 }}>
                  <strong>Field differences detected</strong>
                  {inspectedResult.diffs.map((line) => (
                    <div key={line} className="mono" style={{ fontSize: 'var(--text-xs)' }}>{line}</div>
                  ))}
                </div>
              ) : (
                <StatusBadge tone="healthy" label="All graded fields matched exactly" />
              )}
              <div>
                <div className="section-meta" style={{ marginBottom: 4 }}>Actual response (HTTP {inspectedResult.actualStatus})</div>
                <pre className="code-block">{JSON.stringify(inspectedResult.actualBody, null, 2)}</pre>
              </div>
              <div>
                <div className="section-meta" style={{ marginBottom: 4 }}>Expected response (HTTP {inspectedResult.expectedStatus})</div>
                <pre className="code-block">{JSON.stringify(inspectedResult.expectedBody, null, 2)}</pre>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Local-only adversarial test runner */}
      <div className="ops-section state-panel">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <ShieldAlert size={16} color="var(--accent-signal)" aria-hidden="true" />
          <h2 className="section-title">Local-only adversarial scenarios</h2>
        </div>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 'var(--text-sm)', cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={allowLocalAdversarial}
            onChange={(e) => setAllowLocalAdversarial(e.target.checked)}
          />
          <span>I confirm the target backend is a local/test server (never enable on production)</span>
        </label>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 4 }}>
          <button type="button" className="btn" disabled={!allowLocalAdversarial} onClick={() => void runAdversarial('duplicate')}>
            Duplicate delivery
          </button>
          <button type="button" className="btn" disabled={!allowLocalAdversarial} onClick={() => void runAdversarial('ooo')}>
            Out-of-order (1, 3, 2)
          </button>
          <button type="button" className="btn" disabled={!allowLocalAdversarial} onClick={() => void runAdversarial('simultaneous')}>
            Simultaneous withdrawals
          </button>
          <button type="button" className="btn" disabled={!allowLocalAdversarial} onClick={() => void runAdversarial('verdict')}>
            HOLD + FRAUD verdict
          </button>
        </div>
        {advLog.length > 0 && (
          <pre className="code-block" style={{ width: '100%', marginTop: 8 }}>
            {advLog.join('\n')}
          </pre>
        )}
      </div>
    </section>
  );
}

import { useLedger } from '../api/context';
import { EmptyState, ErrorState, LoadingState, StatusBadge } from '../components/Primitives';

export function LedgerHoldsPage({ selectedSession }: { selectedSession: string }) {
  const { data, isLoading, isError, error, refetch } = useLedger(selectedSession);

  if (!selectedSession) {
    return (
      <section aria-labelledby="ledger-heading">
        <div className="page-header">
          <div>
            <h1 id="ledger-heading" className="page-title">Ledger and holds</h1>
            <p className="page-subtitle">Account balances, reservations, freezes, and analyst verdicts</p>
          </div>
        </div>
        <EmptyState
          title="No sessions recorded on this server yet"
          description="Send a SESSION_START event to POST /decide or open Replay lab and click Run all to inspect live account balances and holds."
        />
      </section>
    );
  }
  if (isLoading) return <LoadingState rows={5} label="Loading ledger and holds" />;
  if (isError || !data) {
    return (
      <ErrorState
        title={`Ledger unavailable for ${selectedSession}`}
        message={error instanceof Error ? error.message : 'Failed to load ledger state.'}
        onRetry={() => void refetch()}
      />
    );
  }

  return (
    <section aria-labelledby="ledger-heading">
      <div className="page-header">
        <div>
          <h1 id="ledger-heading" className="page-title">
            Ledger and holds
          </h1>
          <p className="page-subtitle">
            Account balances, open reservations, freeze status, and analyst verdict effects for{' '}
            <span className="mono">{data.sessionId}</span>
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <StatusBadge tone="hold" label={`Capacity: ${data.holdCapacityPerHour}/hr (Dhaka)`} mono />
          {data.confirmedFraudPayees.length > 0 && (
            <StatusBadge
              tone="risk"
              label={`Confirmed fraud payees: ${data.confirmedFraudPayees.join(', ')}`}
              mono
            />
          )}
        </div>
      </div>

      {/* Account conservation equation + Account table */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">Accounts and balance conservation</h2>
          <span className="section-meta mono">
            Opening + Credits − Approved debits − Open reservations = Available
          </span>
        </div>

        {data.accounts.length === 0 ? (
          <EmptyState title="No accounts" description="No accounts were returned for this session." />
        ) : (
          <div className="table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th scope="col">Account ID</th>
                  <th scope="col">Customer</th>
                  <th scope="col" className="num">Opening</th>
                  <th scope="col" className="num">+ Credits</th>
                  <th scope="col" className="num">− Debits</th>
                  <th scope="col" className="num">− Reserved</th>
                  <th scope="col" className="num">= Available</th>
                  <th scope="col">Conservation</th>
                  <th scope="col">State</th>
                  <th scope="col" className="num">Open holds</th>
                  <th scope="col">Last event</th>
                </tr>
              </thead>
              <tbody>
                {data.accounts.map((a) => {
                  const computed = a.openingBalance + a.incomingCredits - a.approvedDebits - a.reservedAmount;
                  const balanced = computed === a.availableBalance && a.availableBalance >= 0;
                  return (
                    <tr key={a.accountId}>
                      <td className="mono">{a.accountId}</td>
                      <td className="mono">{a.customerId}</td>
                      <td className="num">{a.openingBalance.toLocaleString()}</td>
                      <td className="num" style={{ color: 'var(--status-healthy)' }}>
                        +{a.incomingCredits.toLocaleString()}
                      </td>
                      <td className="num">−{a.approvedDebits.toLocaleString()}</td>
                      <td className="num" style={{ color: a.reservedAmount > 0 ? 'var(--status-hold)' : undefined }}>
                        −{a.reservedAmount.toLocaleString()}
                      </td>
                      <td className="num" style={{ fontWeight: 600 }}>
                        {a.availableBalance.toLocaleString()}
                      </td>
                      <td>
                        <StatusBadge
                          tone={balanced ? 'healthy' : 'risk'}
                          label={balanced ? 'Balanced' : 'Mismatch'}
                        />
                      </td>
                      <td>
                        <StatusBadge
                          tone={a.frozen ? 'risk' : 'healthy'}
                          label={a.frozen ? 'FROZEN' : 'Active'}
                          mono={a.frozen}
                        />
                      </td>
                      <td className="num">{a.openHolds}</td>
                      <td className="mono">{a.lastEventTs ? a.lastEventTs.slice(11, 19) : '—'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Hold table */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">Holds and analyst verdicts</h2>
          <span className="section-meta mono">{data.holds.length} hold records</span>
        </div>
        {data.holds.length === 0 ? (
          <EmptyState title="No holds recorded" description="No transactions were placed on HOLD in this session." />
        ) : (
          <div className="table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th scope="col" className="num">Hold seq</th>
                  <th scope="col">Session</th>
                  <th scope="col">Account</th>
                  <th scope="col" className="num">Amount</th>
                  <th scope="col">Event type</th>
                  <th scope="col">Created at</th>
                  <th scope="col">Capacity hour</th>
                  <th scope="col">Status</th>
                  <th scope="col">Verdict</th>
                  <th scope="col">Resolved at</th>
                </tr>
              </thead>
              <tbody>
                {data.holds.map((h) => (
                  <tr key={`${h.sessionId}-${h.seq}`}>
                    <td className="num">{h.seq}</td>
                    <td className="mono">{h.sessionId}</td>
                    <td className="mono">
                      {h.accountId}
                      {h.isInternal && h.receiverAccountId ? ` → ${h.receiverAccountId}` : ''}
                    </td>
                    <td className="num">{h.amount.toLocaleString()}</td>
                    <td className="mono">{h.eventType}</td>
                    <td className="mono">{h.createdAt.slice(11, 19)}</td>
                    <td className="mono">{h.capacityHour}</td>
                    <td>
                      <StatusBadge
                        tone={h.status === 'OPEN' ? 'hold' : h.status === 'CAPTURED' ? 'healthy' : 'signal'}
                        label={h.status}
                        mono
                      />
                    </td>
                    <td className="mono">{h.verdict ?? 'Pending'}</td>
                    <td className="mono">{h.resolutionTime ? h.resolutionTime.slice(11, 19) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Ledger timeline */}
      <div className="ops-section">
        <div className="section-bar">
          <h2 className="section-title">Ledger timeline</h2>
          <span className="section-meta mono">{data.timeline.length} entries</span>
        </div>
        {data.timeline.length === 0 ? (
          <EmptyState title="No ledger movements" description="No balance transitions recorded yet." />
        ) : (
          <div className="table-wrap">
            <table className="ops-table">
              <thead>
                <tr>
                  <th scope="col" className="num">Seq</th>
                  <th scope="col">Timestamp</th>
                  <th scope="col">Account</th>
                  <th scope="col">Event</th>
                  <th scope="col">Decision</th>
                  <th scope="col" className="num">Delta</th>
                  <th scope="col" className="num">Available after</th>
                  <th scope="col">Audit note</th>
                </tr>
              </thead>
              <tbody>
                {data.timeline.map((t) => (
                  <tr key={`${t.seq}-${t.accountId}`}>
                    <td className="num">{t.seq}</td>
                    <td className="mono">{t.ts.slice(11, 19)}</td>
                    <td className="mono">{t.accountId}</td>
                    <td className="mono">{t.type}</td>
                    <td className="mono">{t.decision}</td>
                    <td className="num">{t.delta >= 0 ? `+${t.delta.toLocaleString()}` : t.delta.toLocaleString()}</td>
                    <td className="num">{t.availableAfter.toLocaleString()}</td>
                    <td>{t.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

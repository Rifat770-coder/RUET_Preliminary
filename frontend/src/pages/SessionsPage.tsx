import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useSessions } from '../api/context';
import { EmptyState, ErrorState, LoadingState, StatusBadge, type BadgeTone } from '../components/Primitives';

function statusTone(status: 'active' | 'completed' | 'error'): BadgeTone {
  if (status === 'active') return 'healthy';
  if (status === 'error') return 'risk';
  return 'neutral';
}

export function SessionsPage({ onSelectSession }: { onSelectSession: (sid: string) => void }) {
  const navigate = useNavigate();
  const { data, isLoading, isError, error, refetch } = useSessions();

  const [statusFilter, setStatusFilter] = useState<'ALL' | 'active' | 'completed' | 'error'>('ALL');
  const [rulesetFilter, setRulesetFilter] = useState('ALL');
  const [riskFilter, setRiskFilter] = useState<'ALL' | 'holds' | 'frozen' | 'gap' | 'compile_error'>('ALL');
  const [search, setSearch] = useState('');

  const rulesetVersions = useMemo(() => {
    const set = new Set<string>();
    data?.forEach((s) => {
      if (s.rulesetVersion) set.add(s.rulesetVersion);
    });
    return Array.from(set).sort();
  }, [data]);

  const filtered = useMemo(() => {
    if (!data) return [];
    return data.filter((s) => {
      if (statusFilter !== 'ALL' && s.status !== statusFilter) return false;
      if (rulesetFilter !== 'ALL' && s.rulesetVersion !== rulesetFilter) return false;
      if (riskFilter === 'holds' && s.openHolds === 0) return false;
      if (riskFilter === 'frozen' && s.frozenAccountCount === 0) return false;
      if (riskFilter === 'gap' && !s.hasGapWait) return false;
      if (riskFilter === 'compile_error' && !s.hasCompileError) return false;
      if (search && !s.sessionId.toLowerCase().includes(search.toLowerCase())) return false;
      return true;
    });
  }, [data, statusFilter, rulesetFilter, riskFilter, search]);

  if (isLoading) return <LoadingState rows={5} label="Loading sessions" />;
  if (isError || !data) {
    return (
      <ErrorState
        title="Sessions unavailable"
        message={error instanceof Error ? error.message : 'Failed to load sessions.'}
        onRetry={() => void refetch()}
      />
    );
  }

  return (
    <section aria-labelledby="sessions-heading">
      <div className="page-header">
        <div>
          <h1 id="sessions-heading" className="page-title">
            Sessions
          </h1>
          <p className="page-subtitle">Isolated simulated banking nights; select a row to open its workspace</p>
        </div>
        <span className="section-meta mono">{filtered.length} of {data.length} shown</span>
      </div>

      <div className="filter-bar" role="search" aria-label="Filter sessions">
        <input
          type="search"
          className="filter-input mono"
          placeholder="Filter by session ID…"
          aria-label="Filter by session ID"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="filter-select"
          aria-label="Status filter"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
        >
          <option value="ALL">All statuses</option>
          <option value="active">Active</option>
          <option value="completed">Completed</option>
          <option value="error">Error</option>
        </select>
        <select
          className="filter-select mono"
          aria-label="Ruleset version filter"
          value={rulesetFilter}
          onChange={(e) => setRulesetFilter(e.target.value)}
        >
          <option value="ALL">All rulesets</option>
          {rulesetVersions.map((v) => (
            <option key={v} value={v}>
              {v}
            </option>
          ))}
        </select>
        <select
          className="filter-select"
          aria-label="Risk state filter"
          value={riskFilter}
          onChange={(e) => setRiskFilter(e.target.value as typeof riskFilter)}
        >
          <option value="ALL">All risk states</option>
          <option value="holds">Has open holds</option>
          <option value="frozen">Has frozen accounts</option>
          <option value="gap">Waiting on gap</option>
          <option value="compile_error">Compile failure</option>
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          title="No sessions match current filters"
          description="Adjust status, ruleset, risk state, or session ID search."
          actionLabel="Clear filters"
          onAction={() => {
            setStatusFilter('ALL');
            setRulesetFilter('ALL');
            setRiskFilter('ALL');
            setSearch('');
          }}
        />
      ) : (
        <div className="table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th scope="col">Session ID</th>
                <th scope="col">Night / path</th>
                <th scope="col">Status</th>
                <th scope="col" className="num">Next seq</th>
                <th scope="col" className="num">Last seq</th>
                <th scope="col">Ruleset</th>
                <th scope="col" className="num">Accounts</th>
                <th scope="col" className="num">Open holds</th>
                <th scope="col" className="num">Frozen</th>
                <th scope="col">Last activity</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => (
                <tr
                  key={s.sessionId}
                  className="clickable"
                  tabIndex={0}
                  onClick={() => {
                    onSelectSession(s.sessionId);
                    navigate(`/sessions/${encodeURIComponent(s.sessionId)}`);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectSession(s.sessionId);
                      navigate(`/sessions/${encodeURIComponent(s.sessionId)}`);
                    }
                  }}
                >
                  <td className="mono">{s.sessionId}</td>
                  <td>{s.night ?? '—'}</td>
                  <td>
                    <StatusBadge tone={statusTone(s.status)} label={s.status} />
                    {s.hasGapWait && (
                      <span style={{ marginLeft: 6 }}>
                        <StatusBadge tone="signal" label="Gap wait" />
                      </span>
                    )}
                    {s.hasCompileError && (
                      <span style={{ marginLeft: 6 }}>
                        <StatusBadge tone="risk" label="422" mono />
                      </span>
                    )}
                  </td>
                  <td className="num">{s.nextExpectedSeq}</td>
                  <td className="num">{s.lastProcessedSeq}</td>
                  <td className="mono">{s.rulesetVersion ?? '—'}</td>
                  <td className="num">{s.accountCount}</td>
                  <td className="num">{s.openHolds}</td>
                  <td className="num">{s.frozenAccountCount}</td>
                  <td className="mono">{s.lastActivity.slice(11, 19)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

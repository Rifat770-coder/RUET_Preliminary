import { useRuleset } from '../api/context';
import { EmptyState, ErrorState, LoadingState, StatusBadge } from '../components/Primitives';
import { RuleTree } from '../components/RuleTree';

export function RulesCompilerPage({ selectedSession }: { selectedSession: string }) {
  const { data, isLoading, isError, error, refetch } = useRuleset(selectedSession);

  if (!selectedSession) {
    return (
      <section aria-labelledby="rules-heading">
        <div className="page-header">
          <div>
            <h1 id="rules-heading" className="page-title">Rules and compiler</h1>
            <p className="page-subtitle">Active ruleset, English text, and canonical compiled AST</p>
          </div>
        </div>
        <EmptyState
          title="No sessions recorded on this server yet"
          description="Send a SESSION_START event to POST /decide or open Replay lab and click Run all to inspect compiled rulesets live."
        />
      </section>
    );
  }
  if (isLoading) return <LoadingState rows={5} label="Loading active ruleset" />;
  if (isError || !data) {
    return (
      <ErrorState
        title={`Ruleset unavailable for ${selectedSession}`}
        message={error instanceof Error ? error.message : 'Could not load ruleset from backend.'}
        onRetry={() => void refetch()}
      />
    );
  }

  return (
    <section aria-labelledby="rules-heading">
      <div className="page-header">
        <div>
          <h1 id="rules-heading" className="page-title">
            Rules and compiler
          </h1>
          <p className="page-subtitle">
            Active ruleset for session <span className="mono">{data.sessionId}</span> — rendered strictly from backend compiler output
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <StatusBadge tone="hold" label={`Version ${data.version}`} mono />
          <StatusBadge
            tone={data.compileStatus === 'compiled' ? 'healthy' : 'risk'}
            label={data.compileStatus === 'compiled' ? 'Compiled' : '422 Compilation failed'}
          />
        </div>
      </div>

      {/* Ruleset metadata + Facts used panel */}
      <div className="ops-section split-grid">
        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Ruleset summary</h2>
            <span className="section-meta mono">AST hash: {data.astHash ?? 'Unavailable'}</span>
          </div>
          <div style={{ display: 'flex', gap: 20, fontSize: 'var(--text-sm)' }}>
            <div>
              <span className="section-meta">Default: </span>
              <span className="mono">{data.defaultDecision} / {data.defaultReason}</span>
            </div>
            <div>
              <span className="section-meta">Rules: </span>
              <span className="mono">{data.rules.length}</span>
            </div>
          </div>
        </div>

        <div className="split-cell">
          <div className="section-bar">
            <h2 className="section-title">Facts used by enabled rules</h2>
            <span className="section-meta mono">{data.factsReadByEnabled.length} facts</span>
          </div>
          {data.factsReadByEnabled.length === 0 ? (
            <span className="section-meta">No non-event facts read by enabled rules.</span>
          ) : (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {data.factsReadByEnabled.map((f) => (
                <StatusBadge key={f} tone="neutral" label={f} mono />
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Split view per rule: Left = English text, Right = Compiled AST */}
      {data.rules.length === 0 ? (
        <EmptyState
          title="No rules in active ruleset"
          description="Every money-out event reaching step 4 will receive the ruleset default."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
          {data.rules.map((rule) => (
            <div key={rule.id} className="split-grid">
              <div className="split-cell">
                <div className="section-bar">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <strong className="mono">{rule.id}</strong>
                    <span className="section-meta mono">priority {rule.priority}</span>
                    <StatusBadge
                      tone={rule.enabled ? 'healthy' : 'neutral'}
                      label={rule.enabled ? 'Enabled' : 'Disabled'}
                    />
                  </div>
                  <StatusBadge
                    tone={rule.compileStatus === 'compiled' ? 'hold' : rule.compileStatus === 'failed' ? 'risk' : 'neutral'}
                    label={rule.compileStatus}
                  />
                </div>
                <p style={{ margin: '8px 0 10px', color: 'var(--text-primary)', fontSize: 'var(--text-sm)' }}>
                  {rule.originalText}
                </p>
                {rule.factsUsed.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                    {rule.factsUsed.map((f) => (
                      <span key={f} className="mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
                        [{f}]
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="split-cell" style={{ background: 'var(--bg-subtle)' }}>
                <div className="section-bar">
                  <span className="section-meta">Canonical compiled AST</span>
                </div>
                <RuleTree
                  ast={rule.ast}
                  decision={rule.decision}
                  reason={rule.reason}
                  freeze={rule.freeze}
                  stop={rule.stop}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

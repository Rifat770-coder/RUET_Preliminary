import { memo } from 'react';
import type { ConditionNode } from '../api/types';

const OP_SYMBOL: Record<string, string> = {
  eq: '==',
  neq: '!=',
  gt: '>',
  gte: '>=',
  lt: '<',
  lte: '<=',
  in: 'in',
  not_in: 'not in',
  contains_any: 'contains_any',
  is_missing: 'is_missing',
};

function renderNode(node: ConditionNode, depth = 0): JSX.Element {
  const indent = depth * 16;

  if ('fact' in node) {
    const sym = OP_SYMBOL[node.op] ?? node.op;
    const valStr = node.op === 'is_missing' ? '' : ` ${JSON.stringify(node.value)}`;
    return (
      <div style={{ paddingLeft: indent, paddingTop: 2, paddingBottom: 2 }} className="mono">
        <span style={{ color: 'var(--status-healthy)' }}>{node.fact}</span>{' '}
        <span style={{ color: 'var(--accent-signal)' }}>{sym}</span>
        <span style={{ color: 'var(--text-primary)' }}>{valStr}</span>
      </div>
    );
  }

  if ('not' in node) {
    return (
      <div style={{ paddingLeft: indent }}>
        <div className="mono" style={{ color: 'var(--status-risk)', fontWeight: 600 }}>NOT</div>
        {renderNode(node.not, depth + 1)}
      </div>
    );
  }

  const isAll = 'all' in node;
  const children = isAll ? node.all : node.any;
  const label = isAll ? 'ALL (AND)' : 'ANY (OR)';

  if (children.length === 0) {
    return (
      <div style={{ paddingLeft: indent }} className="mono">
        {label} [] ({isAll ? 'always true' : 'always false'})
      </div>
    );
  }

  return (
    <div style={{ paddingLeft: indent, borderLeft: depth > 0 ? '1px solid var(--border-hairline)' : undefined }}>
      <div className="mono" style={{ color: 'var(--status-hold)', fontSize: 'var(--text-xs)', fontWeight: 600 }}>
        {label}
      </div>
      {children.map((ch, idx) => (
        <div key={idx}>{renderNode(ch, depth + 1)}</div>
      ))}
    </div>
  );
}

export const RuleTree = memo(function RuleTree({
  ast,
  decision,
  reason,
  freeze,
  stop,
}: {
  ast: ConditionNode | null;
  decision: string | null;
  reason: string | null;
  freeze: boolean;
  stop: boolean | null;
}) {
  if (!ast) {
    return (
      <div className="state-desc" style={{ padding: '8px 0' }}>
        Compiler trace unavailable
      </div>
    );
  }

  return (
    <div style={{ fontSize: 'var(--text-xs)', lineHeight: 1.6 }}>
      {renderNode(ast, 0)}
      <div
        className="mono"
        style={{
          marginTop: 8,
          paddingTop: 6,
          borderTop: '1px solid var(--border-hairline)',
          color: 'var(--text-secondary)',
        }}
      >
        <div>
          → <strong>{decision ?? '—'}</strong> / {reason ?? '—'}
          {freeze ? ' + FREEZE account' : ''}
        </div>
        <div>→ {stop ? "stop (don't check further rules)" : 'continue checking the rest'}</div>
      </div>
    </div>
  );
});

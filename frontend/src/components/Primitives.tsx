import type { ReactNode } from 'react';
import { AlertTriangle, Inbox, RefreshCw } from 'lucide-react';

export type BadgeTone = 'healthy' | 'signal' | 'risk' | 'hold' | 'neutral';

export function StatusBadge({
  tone,
  label,
  icon,
  mono = false,
}: {
  tone: BadgeTone;
  label: string;
  icon?: ReactNode;
  mono?: boolean;
}) {
  return (
    <span className={`badge badge-${tone}${mono ? ' mono' : ''}`}>
      {icon}
      <span>{label}</span>
    </span>
  );
}

export function LoadingState({
  rows = 5,
  label = 'Loading operational data',
}: {
  rows?: number;
  label?: string;
}) {
  return (
    <div className="skeleton-stack" role="status" aria-live="polite" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton-row" />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
}: {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="state-panel" role="status">
      <Inbox size={18} color="var(--text-muted)" aria-hidden="true" />
      <h2 className="state-title">{title}</h2>
      <p className="state-desc">{description}</p>
      {actionLabel && onAction && (
        <button type="button" className="btn" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

export function ErrorState({
  title,
  message,
  onRetry,
}: {
  title: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="state-panel error" role="alert">
      <AlertTriangle size={18} color="var(--status-risk)" aria-hidden="true" />
      <h2 className="state-title">{title}</h2>
      <p className="state-desc">{message}</p>
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          <RefreshCw size={14} aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}

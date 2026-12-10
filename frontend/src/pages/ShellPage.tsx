import { EmptyState } from '../components/Primitives';

export function ShellPage({
  title,
  subtitle,
  sessionId,
  phaseNote,
}: {
  title: string;
  subtitle: string;
  sessionId: string;
  phaseNote: string;
}) {
  return (
    <section aria-labelledby="page-heading">
      <div className="page-header">
        <div>
          <h1 id="page-heading" className="page-title">
            {title}
          </h1>
          <p className="page-subtitle">{subtitle}</p>
        </div>
        <span className="mono" style={{ fontSize: 'var(--text-xs)', color: 'var(--text-muted)' }}>
          Session {sessionId}
        </span>
      </div>
      <EmptyState
        title={`${title} view ready`}
        description={phaseNote}
      />
    </section>
  );
}

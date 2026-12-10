import { Link } from 'react-router-dom';
import { Menu, Stethoscope } from 'lucide-react';
import { StatusBadge } from './Primitives';

export interface TopBarProps {
  environment: string;
  connected: boolean;
  isDemo: boolean;
  onToggleMode?: () => void;
  lastRefreshed: string;
  sessions: string[];
  selectedSession: string;
  onSelectSession: (sid: string) => void;
  onOpenMobileMenu: () => void;
}

export function TopBar({
  environment,
  connected,
  isDemo,
  onToggleMode,
  lastRefreshed,
  sessions,
  selectedSession,
  onSelectSession,
  onOpenMobileMenu,
}: TopBarProps) {
  return (
    <header className="top-bar">
      <div className="top-bar-left">
        <button
          type="button"
          className="mobile-menu-btn"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
        >
          <Menu size={16} aria-hidden="true" />
        </button>
        <span className="top-bar-meta top-bar-hide-sm">Env: {environment}</span>
        <StatusBadge
          tone={connected ? 'healthy' : 'risk'}
          label={connected ? 'Connected' : 'Disconnected'}
        />
        {isDemo && <StatusBadge tone="signal" label="Demo data" />}
        {onToggleMode && (
          <button
            type="button"
            className="btn"
            style={{ padding: '2px 8px', fontSize: 'var(--text-xs)' }}
            onClick={onToggleMode}
          >
            {isDemo ? 'Switch to Live API' : 'Switch to Demo'}
          </button>
        )}
      </div>

      <div className="top-bar-right">
        <label htmlFor="session-select" className="sr-only">
          Selected session
        </label>
        <select
          id="session-select"
          className="top-bar-select mono"
          value={selectedSession}
          onChange={(e) => onSelectSession(e.target.value)}
          aria-label="Selected session"
          disabled={sessions.length === 0}
        >
          {sessions.length === 0 ? (
            <option value="">No sessions yet</option>
          ) : (
            sessions.map((sid) => (
              <option key={sid} value={sid}>
                {sid}
              </option>
            ))
          )}
        </select>

        <Link to="/diagnostics" className="top-bar-meta" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <Stethoscope size={13} aria-hidden="true" />
          <span className="top-bar-hide-sm">Diagnostics</span>
        </Link>

        <span className="top-bar-meta mono top-bar-hide-sm">
          Refreshed {lastRefreshed}
        </span>
      </div>
    </header>
  );
}

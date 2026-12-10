import { NavLink } from 'react-router-dom';
import {
  Activity,
  BookOpenCheck,
  FlaskConical,
  Layers,
  ListTree,
  Scale,
  X,
} from 'lucide-react';

export const NAV_ITEMS = [
  { to: '/', label: 'Command center', icon: Activity, end: true },
  { to: '/sessions', label: 'Sessions', icon: Layers, end: false },
  { to: '/events', label: 'Event stream', icon: ListTree, end: false },
  { to: '/rules', label: 'Rules and compiler', icon: BookOpenCheck, end: false },
  { to: '/ledger', label: 'Ledger and holds', icon: Scale, end: false },
  { to: '/replay', label: 'Replay lab', icon: FlaskConical, end: false },
] as const;

export function NavigationRail({
  mobileOpen,
  onClose,
}: {
  mobileOpen: boolean;
  onClose: () => void;
}) {
  return (
    <>
      <div
        className={`mobile-backdrop${mobileOpen ? ' open' : ''}`}
        onClick={onClose}
        aria-hidden="true"
      />
      <nav
        className={`nav-rail${mobileOpen ? ' open' : ''}`}
        aria-label="Primary navigation"
      >
        <div className="nav-brand">
          <span className="nav-brand-mark" aria-hidden="true" />
          <span>Night Watch</span>
          {mobileOpen && (
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={onClose}
              aria-label="Close navigation menu"
              style={{ marginLeft: 'auto' }}
            >
              <X size={16} aria-hidden="true" />
            </button>
          )}
        </div>

        <ul className="nav-list">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={end}
                className="nav-link"
                onClick={onClose}
              >
                <Icon size={15} aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            </li>
          ))}
        </ul>

        <div className="nav-footer">
          <div>Byte City Bank · Ops</div>
          <div className="mono">Mission 01</div>
        </div>
      </nav>
    </>
  );
}

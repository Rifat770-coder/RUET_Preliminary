import { useState, type ReactNode } from 'react';
import { NavigationRail } from './NavigationRail';
import { TopBar } from './TopBar';
import { NightSignalRail, type NightSignalProps } from './NightSignalRail';

export interface AppShellProps {
  children: ReactNode;
  environment: string;
  connected: boolean;
  isDemo: boolean;
  onToggleMode?: () => void;
  lastRefreshed: string;
  sessions: string[];
  selectedSession: string;
  onSelectSession: (sid: string) => void;
  signal: NightSignalProps;
}

export function AppShell({
  children,
  environment,
  connected,
  isDemo,
  onToggleMode,
  lastRefreshed,
  sessions,
  selectedSession,
  onSelectSession,
  signal,
}: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="app-shell">
      <NavigationRail mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="shell-main">
        <TopBar
          environment={environment}
          connected={connected}
          isDemo={isDemo}
          onToggleMode={onToggleMode}
          lastRefreshed={lastRefreshed}
          sessions={sessions}
          selectedSession={selectedSession}
          onSelectSession={onSelectSession}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />
        <NightSignalRail {...signal} />
        <main className="page-container" id="main-content">
          {children}
        </main>
      </div>
    </div>
  );
}

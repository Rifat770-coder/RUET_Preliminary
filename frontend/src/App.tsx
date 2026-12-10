import { useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { ApiProvider, useApi, useHealth, useOverview, useSessions } from './api/context';
import { AppShell } from './components/AppShell';
import { CommandCenterPage } from './pages/CommandCenterPage';
import { DiagnosticsPage } from './pages/DiagnosticsPage';
import { EventStreamPage } from './pages/EventStreamPage';
import { LedgerHoldsPage } from './pages/LedgerHoldsPage';
import { ReplayLabPage } from './pages/ReplayLabPage';
import { RulesCompilerPage } from './pages/RulesCompilerPage';
import { SessionsPage } from './pages/SessionsPage';
import { SessionWorkspacePage } from './pages/SessionWorkspacePage';

function ShellRouter() {
  const { mode, setMode } = useApi();
  const healthQ = useHealth();
  const overviewQ = useOverview();
  const sessionsQ = useSessions();

  const sessionIds = sessionsQ.data?.map((s) => s.sessionId) ?? (mode === 'demo' ? ['S-014'] : []);
  const [selectedSession, setSelectedSession] = useState('S-014');
  const activeSession = sessionIds.includes(selectedSession) ? selectedSession : (sessionIds[0] ?? '');

  const connected = healthQ.isSuccess && healthQ.data.status === 'ok';
  const overview = overviewQ.data;

  return (
    <AppShell
      environment={mode === 'demo' ? 'Demo' : 'Local Live'}
      connected={connected}
      isDemo={mode === 'demo'}
      onToggleMode={() => setMode(mode === 'demo' ? 'live' : 'demo')}
      lastRefreshed={overview?.updatedAt ?? '—'}
      sessions={sessionIds}
      selectedSession={activeSession}
      onSelectSession={setSelectedSession}
      signal={{
        health: connected ? (overview?.health ?? 'healthy') : 'offline',
        activeSessions: overview?.activeSessions ?? 0,
        openHolds: overview?.openHolds ?? 0,
        frozenAccounts: overview?.frozenAccounts ?? 0,
        p50Ms: overview?.latencyMs.p50 ?? 0,
        p95Ms: overview?.latencyMs.p95 ?? 0,
        p99Ms: overview?.latencyMs.p99 ?? 0,
      }}
    >
      <Routes>
        <Route path="/" element={<CommandCenterPage onSelectSession={setSelectedSession} />} />
        <Route path="/sessions" element={<SessionsPage onSelectSession={setSelectedSession} />} />
        <Route path="/sessions/:sessionId" element={<SessionWorkspacePage />} />
        <Route path="/events" element={<EventStreamPage selectedSession={activeSession} />} />
        <Route path="/rules" element={<RulesCompilerPage selectedSession={activeSession} />} />
        <Route path="/ledger" element={<LedgerHoldsPage selectedSession={activeSession} />} />
        <Route path="/replay" element={<ReplayLabPage />} />
        <Route path="/diagnostics" element={<DiagnosticsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export function App() {
  return (
    <ApiProvider initialMode="demo">
      <ShellRouter />
    </ApiProvider>
  );
}

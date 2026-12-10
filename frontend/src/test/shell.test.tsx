import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { EmptyState, ErrorState, LoadingState, StatusBadge } from '../components/Primitives';

function renderApp(initialPath = '/') {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <App />
    </MemoryRouter>
  );
}

describe('Night Watch Application Shell', () => {
  it('renders Command center by default with NavigationRail, TopBar, and NightSignalRail', async () => {
    renderApp('/');
    expect(await screen.findByRole('heading', { name: 'Command center' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Primary navigation' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Night signal telemetry' })).toBeInTheDocument();
    expect(screen.getByText('Demo data')).toBeInTheDocument();
    expect(await screen.findByText('Service healthy')).toBeInTheDocument();
  });

  it('navigates across all six primary destinations and diagnostics', async () => {
    const user = userEvent.setup();
    renderApp('/');

    const links = [
      ['Sessions', 'Sessions'],
      ['Event stream', 'Event stream'],
      ['Rules and compiler', 'Rules and compiler'],
      ['Ledger and holds', 'Ledger and holds'],
      ['Replay lab', 'Replay lab'],
      ['Command center', 'Command center'],
    ] as const;

    for (const [linkName, heading] of links) {
      await user.click(screen.getByRole('link', { name: linkName }));
      expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument();
    }

    await user.click(screen.getByRole('link', { name: /Diagnostics/i }));
    expect(await screen.findByRole('heading', { name: 'Diagnostics' })).toBeInTheDocument();
  });

  it('keeps accessible session selector and mobile menu toggle', async () => {
    const user = userEvent.setup();
    renderApp('/');
    const select = screen.getByLabelText('Selected session');
    expect(select).toHaveValue('S-014');

    const menuBtn = screen.getByRole('button', { name: 'Open navigation menu' });
    await user.click(menuBtn);
    expect(screen.getByRole('button', { name: 'Close navigation menu' })).toBeInTheDocument();
  });

  it('renders Loading, Empty, Error, and StatusBadge primitives with accessible roles', async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(
      <div>
        <StatusBadge tone="hold" label="HOLD" mono />
        <LoadingState rows={3} label="Loading events" />
        <EmptyState title="No events" description="Nothing matched." />
        <ErrorState title="API unavailable" message="503 Service Unavailable" onRetry={onRetry} />
      </div>
    );

    expect(screen.getByText('HOLD')).toBeInTheDocument();
    expect(screen.getByRole('status', { name: 'Loading events' })).toBeInTheDocument();
    expect(screen.getByText('No events')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('503 Service Unavailable');
    await user.click(screen.getByRole('button', { name: /Retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

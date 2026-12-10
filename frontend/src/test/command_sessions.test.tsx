import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { App } from '../App';

function renderAt(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>
  );
}

describe('Phase 4 — Command Center & Sessions', () => {
  it('renders Command center metrics, latency chart, attention list, and recent activity', async () => {
    renderAt('/');
    expect(await screen.findByText('What needs attention')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: /API latency time series/i })).toBeInTheDocument();
    expect(screen.getByText(/1 ruleset compilation failure/i)).toBeInTheDocument();
    expect(screen.getByText('Recent activity')).toBeInTheDocument();
    expect(screen.getAllByText('S-014').length).toBeGreaterThan(0);
  });

  it('filters Sessions table by status and risk state and opens SessionWorkspace', async () => {
    const user = userEvent.setup();
    renderAt('/sessions');
    expect(await screen.findByText('P-03 (Night 0 practice)')).toBeInTheDocument();

    // Filter to error sessions only -> only S-022 remains
    await user.selectOptions(screen.getByLabelText('Status filter'), 'error');
    expect(screen.getByText('Sim-Gap-07')).toBeInTheDocument();
    expect(screen.queryByText('P-03 (Night 0 practice)')).not.toBeInTheDocument();

    // Reset filter and click S-014 row to open workspace
    await user.selectOptions(screen.getByLabelText('Status filter'), 'ALL');
    await user.click(screen.getByText('P-03 (Night 0 practice)'));
    expect(await screen.findByRole('heading', { name: /Session S-014/i })).toBeInTheDocument();
    expect(screen.getByText('Account balances')).toBeInTheDocument();
    expect(screen.getByText('65,000')).toBeInTheDocument();
  });
});

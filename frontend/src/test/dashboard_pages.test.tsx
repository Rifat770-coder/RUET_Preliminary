import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>
  );
}

describe('Phases 5–9 — Event Stream, Rules, Ledger, Replay Lab & Diagnostics', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('opens EventDetailDrawer on row click, switches tabs, and closes on Escape', async () => {
    const user = userEvent.setup();
    renderAt('/events');
    expect(await screen.findByRole('heading', { name: 'Event stream' })).toBeInTheDocument();

    await user.click(screen.getByText('R-ATO-03'));
    expect(await screen.findByRole('dialog', { name: /Event detail for S-014 seq 6/i })).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Facts read' }));
    expect(await screen.findByText('f.failed_logins_45m')).toBeInTheDocument();
    expect(screen.getByText('15')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Rule trace' }));
    expect(screen.getByText('R-ATO-02')).toBeInTheDocument();

    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('renders Rules and compiler AST tree and facts used for S-014', async () => {
    renderAt('/rules');
    expect(await screen.findByRole('heading', { name: 'Rules and compiler' })).toBeInTheDocument();
    expect(screen.getByText('Version R-2')).toBeInTheDocument();
    expect(screen.getByText('R-ATO-02')).toBeInTheDocument();
    expect(screen.getByText('R-ATO-03')).toBeInTheDocument();
    expect(screen.getAllByText('f.failed_logins_45m').length).toBeGreaterThan(0);
  });

  it('renders Ledger balance conservation equation and holds', async () => {
    renderAt('/ledger');
    expect(await screen.findByRole('heading', { name: 'Ledger and holds' })).toBeInTheDocument();
    expect(screen.getAllByText('A-113').length).toBeGreaterThan(0);
    expect(screen.getByText('Balanced')).toBeInTheDocument();
    expect(screen.getAllByText('65,000').length).toBeGreaterThan(0);
    expect(screen.getByText('OPEN')).toBeInTheDocument();
  });

  it('runs a Night 0 Replay Lab step against mocked live /decide and enforces adversarial lock', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({ decision: 'ACK', reason_codes: ['NONE'], matched_rules: [], actions: [] }),
        { status: 200 }
      )
    );

    renderAt('/replay');
    expect(await screen.findByText(/Practice night — not the hidden test set/i)).toBeInTheDocument();

    // Adversarial buttons disabled until local/test confirmation checked
    const dupBtn = screen.getByRole('button', { name: 'Duplicate delivery' });
    expect(dupBtn).toBeDisabled();
    await user.click(screen.getByRole('checkbox'));
    expect(dupBtn).toBeEnabled();

    // Step 1 (SESSION_START)
    await user.click(screen.getByRole('button', { name: /Step \(0\/7\)/i }));
    expect(await screen.findByText('All graded fields matched exactly')).toBeInTheDocument();
  });

  it('renders Diagnostics histogram, error codes, and filters logs', async () => {
    const user = userEvent.setup();
    renderAt('/diagnostics');
    expect(await screen.findByRole('heading', { name: 'Diagnostics' })).toBeInTheDocument();
    expect(screen.getByText('Request latency histogram')).toBeInTheDocument();
    expect(screen.getByText('STALE_SEQ: 1')).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText('Log level filter'), 'WARN');
    expect(screen.getAllByText('WARN').length).toBeGreaterThan(0);
  });
});

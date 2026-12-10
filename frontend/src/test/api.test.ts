import { afterEach, describe, expect, it, vi } from 'vitest';
import { createHttpClient } from '../api/httpClient';
import { createMockClient } from '../api/mockClient';
import { ApiRequestError } from '../api/types';

describe('Mock API Adapter (Demo Mode)', () => {
  const mock = createMockClient();

  it('marks itself as demo and returns Night 0 shaped data', async () => {
    expect(mock.isDemo).toBe(true);
    expect(await mock.getHealth()).toEqual({ status: 'ok' });

    const sessions = await mock.getSessions();
    expect(sessions.some((s) => s.sessionId === 'S-014')).toBe(true);

    const detail = await mock.getEventDetail('S-014', 6);
    expect(detail.record.decision).toBe('HOLD');
    expect(detail.record.balanceAfter).toBe(65000);
    expect(detail.factsRead).toEqual({
      'f.mins_since_sim_swap': 15,
      'counterparty.is_new': true,
      'f.out_count_10m': 0,
      'f.failed_logins_45m': 2,
    });
  });

  it('filters events accurately by session, state, and search', async () => {
    const ooo = await mock.getEvents({ sessionId: 'S-014', state: 'OUT_OF_ORDER' });
    expect(ooo.items.map((e) => e.seq)).toEqual([3, 4]);

    const stale = await mock.getEvents({ state: 'STALE_SEQ' });
    expect(stale.items).toHaveLength(1);
    expect(stale.items[0].httpStatus).toBe(409);
  });

  it('refuses to execute fraud decisions in demo mode', async () => {
    await expect(mock.sendDecideEvent({ type: 'TRANSFER' })).rejects.toThrow(ApiRequestError);
  });
});

describe('Live HTTP Adapter', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('calls GET /health and POST /decide accurately', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify({ status: 'ok' }), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ decision: 'ACK', reason_codes: ['NONE'], matched_rules: [], actions: [] }), {
          status: 200,
        })
      );

    const client = createHttpClient('http://127.0.0.1:8000');
    expect(client.isDemo).toBe(false);
    expect(await client.getHealth()).toEqual({ status: 'ok' });

    const reply = await client.sendDecideEvent({ session_id: 'S-1', seq: 1, type: 'SESSION_END' });
    expect(reply.status).toBe(200);
    expect(reply.body.decision).toBe('ACK');
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('never silently substitutes mock data when an admin endpoint returns 404 or network fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ error: 'HTTP_ERROR' }), { status: 404 })
    );
    const client = createHttpClient('http://127.0.0.1:8000');

    await expect(client.getOverview()).rejects.toMatchObject({
      name: 'ApiRequestError',
      status: 404,
      endpoint: '/api/admin/overview',
    });

    vi.spyOn(globalThis, 'fetch').mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(client.getHealth()).rejects.toMatchObject({
      name: 'ApiRequestError',
      status: 0,
      code: 'NETWORK_ERROR',
    });
  });
});

import { afterEach, describe, expect, it, vi } from 'vitest';
import { getHealth } from './healthService';

const json = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));

afterEach(() => vi.unstubAllGlobals());

describe('getHealth', () => {
  it('200 retorna ok com checks', async () => {
    const checks = { database: 'ok', redis: 'ok' };
    vi.stubGlobal('fetch', json(200, { status: 'ok', checks }));
    expect(await getHealth()).toEqual({ state: 'ok', checks });
  });

  it('503 com corpo válido retorna degraded, não erro', async () => {
    const checks = { database: 'ok', redis: 'down' };
    vi.stubGlobal('fetch', json(503, { status: 'degraded', checks }));
    expect(await getHealth()).toEqual({ state: 'degraded', checks });
  });

  it('falha de rede retorna unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    expect(await getHealth()).toEqual({ state: 'unreachable' });
  });

  it('503 sem corpo JSON retorna unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('bad gateway', { status: 503 })));
    expect(await getHealth()).toEqual({ state: 'unreachable' });
  });
});

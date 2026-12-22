import { afterEach, describe, expect, it, vi } from 'vitest';
import { deleteConversation, getConversation, listConversations } from './conversationService';

const stub = (response: Response) => {
  const fetch = vi.fn().mockResolvedValue(response);
  vi.stubGlobal('fetch', fetch);
  return fetch;
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

afterEach(() => vi.unstubAllGlobals());

describe('conversationService', () => {
  it('lista as conversas', async () => {
    const conversations = [{ id: 'a', title: 'T', updated_at: '2026-12-21T23:18:27Z' }];
    const fetch = stub(json({ conversations }));
    await expect(listConversations()).resolves.toEqual(conversations);
    expect(fetch.mock.calls[0][0]).toMatch(/\/conversations$/);
  });

  it('busca uma conversa, escapando o id', async () => {
    const fetch = stub(json({ id: 'a', turns: [] }));
    await expect(getConversation('a/b')).resolves.toMatchObject({ id: 'a' });
    expect(fetch.mock.calls[0][0]).toMatch(/\/conversations\/a%2Fb$/);
  });

  it('apaga com DELETE e aceita 204 sem corpo', async () => {
    const fetch = stub(new Response(null, { status: 204 }));
    await expect(deleteConversation('a')).resolves.toBeUndefined();
    expect(fetch.mock.calls[0][1].method).toBe('DELETE');
  });

  it('desiste do DELETE sem resposta depois de 15 s', async () => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', (_url: string, init: RequestInit) =>
      new Promise((_, reject) => init.signal!.addEventListener('abort', () => reject(init.signal!.reason))),
    );
    const failed = expect(deleteConversation('a')).rejects.toMatchObject({ name: 'AbortError' });
    await vi.advanceTimersByTimeAsync(15_000);
    await failed;
    vi.useRealTimers();
  });

  it.each([
    [404, 'NOT_FOUND'],
    [422, 'VALIDATION_ERROR'],
  ])('%i vira ApiError %s', async (status, code) => {
    stub(json({ error: { code, message: 'm' } }, status));
    await expect(getConversation('a')).rejects.toMatchObject({ status, code });
  });
});

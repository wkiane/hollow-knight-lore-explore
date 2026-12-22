import { afterEach, describe, expect, it, vi } from 'vitest';
import { sse, sseResponse } from '../test/sseResponse';
import type { ChatEvent, ChatRequest } from '../types/chat';
import { streamChat } from './chatService';

const body: ChatRequest = { conversation_id: 'c1', turn_id: 't1', question: 'Oi?' };

const stub = (response: Response) => {
  const fetch = vi.fn().mockResolvedValue(response);
  vi.stubGlobal('fetch', fetch);
  return fetch;
};

function run(signal = new AbortController().signal) {
  const events: ChatEvent[] = [];
  return { events, promise: streamChat(body, signal, (e) => events.push(e)) };
}

afterEach(() => vi.unstubAllGlobals());

describe('streamChat', () => {
  it('faz POST /chat e entrega os eventos até o done', async () => {
    const fetch = stub(sseResponse(sse('searching', { query: 'x' }), sse('delta', { text: 'a' }), sse('done', {})));
    const { events, promise } = run();
    await promise;
    expect(events.map((e) => e.event)).toEqual(['searching', 'delta']);
    const [url, init] = fetch.mock.calls[0];
    expect(url).toMatch(/\/chat$/);
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body)).toEqual(body);
  });

  it.each([
    ['com usage', { usage: { input_tokens: 4210, output_tokens: 312 } }, { input_tokens: 4210, output_tokens: 312 }],
    ['com usage null', { usage: null }, null],
    ['vazio, da API antiga', {}, null],
  ])('resolve o done %s', async (_, data, expected) => {
    stub(sseResponse(sse('done', data)));
    await expect(run().promise).resolves.toEqual(expected);
  });

  it.each([
    [409, 'CONFLICT'],
    [422, 'VALIDATION_ERROR'],
    [503, 'SERVICE_UNAVAILABLE'],
  ])('%i vira ApiError %s', async (status, code) => {
    stub(new Response(JSON.stringify({ error: { code, message: 'm' } }), { status }));
    await expect(run().promise).rejects.toMatchObject({ status, code });
  });

  it('falha de rede vira NETWORK', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    await expect(run().promise).rejects.toMatchObject({ code: 'NETWORK' });
  });

  it.each(['LLM_LIMIT', 'LLM_ERROR'])('evento error %s', async (code) => {
    stub(sseResponse(sse('error', { error: { code, message: 'm' } })));
    await expect(run().promise).rejects.toMatchObject({ code });
  });

  it('stream sem done nem error vira INCOMPLETE', async () => {
    stub(sseResponse(sse('delta', { text: 'a' })));
    await expect(run().promise).rejects.toMatchObject({ code: 'INCOMPLETE' });
  });

  it('conexão que cai no meio vira INCOMPLETE', async () => {
    stub(new Response(new ReadableStream({ pull: (c) => c.error(new TypeError('network')) })));
    await expect(run().promise).rejects.toMatchObject({ code: 'INCOMPLETE' });
  });

  it('cancelamento propaga como AbortError', async () => {
    const controller = new AbortController();
    controller.abort();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new DOMException('abortado', 'AbortError')));
    await expect(run(controller.signal).promise).rejects.toMatchObject({ name: 'AbortError' });
  });
});

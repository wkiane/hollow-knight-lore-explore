import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { sse, sseResponse } from '../test/sseResponse';
import type { ChatRequest } from '../types/chat';
import ChatPage from './ChatPage';

const failure = (status: number, code: string, headers?: Record<string, string>) =>
  new Response(JSON.stringify({ error: { code, message: 'x' } }), { status, headers });
const limited = (retryAfter?: string) => failure(429, 'RATE_LIMITED', retryAfter === undefined ? {} : { 'Retry-After': retryAfter });

const stubChat = (...responses: Response[]) => {
  const fetch = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
  for (const response of responses) fetch.mockResolvedValueOnce(response);
  vi.stubGlobal('fetch', (url: string, init: RequestInit) =>
    url.endsWith('/conversations') ? Promise.resolve(new Response('{"conversations":[]}')) : fetch(url, init),
  );
  return fetch;
};

const wait = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
const field = () => screen.getByRole('textbox', { name: 'Sua pergunta sobre a lore' });
const button = (name: string) => screen.getByRole('button', { name });
const visible = (text: string) => screen.queryByText(text, { selector: 'p:not([role])' });
const chatStatus = () => screen.getAllByRole('status')[0];

async function ask(text: string) {
  fireEvent.change(field(), { target: { value: text } });
  fireEvent.keyDown(field(), { key: 'Enter' });
  await wait();
}

beforeEach(() => vi.useFakeTimers());

afterEach(() => {
  vi.useRealTimers();
  window.history.replaceState(null, '', '/');
  vi.unstubAllGlobals();
});

describe('ChatPage: limite de perguntas', () => {
  it('conta regressiva, bloqueia em todas as conversas, libera sozinho e reenvia com o mesmo turn_id', async () => {
    const fetch = stubChat(limited('42'), sseResponse(sse('delta', { text: 'Foi.' }), sse('done', {})));
    render(<ChatPage />);
    await ask('um');

    expect(visible('Limite de perguntas atingido. Tente de novo em 42 s.')).toBeInTheDocument();
    expect(button('Tentar de novo')).toBeDisabled();
    await wait(2000);
    expect(visible('Limite de perguntas atingido. Tente de novo em 40 s.')).toBeInTheDocument();
    // o leitor de tela não ouve a contagem
    expect(chatStatus()).toHaveTextContent('A resposta falhou. Limite de perguntas atingido. Tente de novo em 42 s.');

    await ask('dois');
    expect(field()).toHaveValue('dois');
    expect(button('Perguntar')).toBeDisabled();
    expect(fetch).toHaveBeenCalledTimes(1);

    await wait(40_000);
    expect(visible('Limite de perguntas atingido. Já pode tentar de novo.')).toBeInTheDocument();
    expect(chatStatus()).toHaveTextContent('Já pode tentar de novo.');
    expect(button('Perguntar')).toBeEnabled();
    expect(field()).toHaveValue('dois');
    expect(fetch).toHaveBeenCalledTimes(1);

    fireEvent.click(button('Tentar de novo'));
    await wait();
    expect(screen.getByText('Foi.')).toBeInTheDocument();
    const [first, second] = fetch.mock.calls.map((call) => JSON.parse(call[1].body as string) as ChatRequest);
    expect(second).toEqual(first);
  });

  it('numa conversa nova continua bloqueado, com o tempo à vista, e libera pelo relógio', async () => {
    const fetch = stubChat(limited('11520'));
    render(<ChatPage />);
    await ask('um');
    expect(visible('Limite de perguntas atingido. Tente de novo em 3 h 12 min.')).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: 'Nova conversa' })[0]);
    expect(visible('Limite de perguntas atingido. Tente de novo em 3 h 12 min.')).toBeInTheDocument();
    expect(button('O que é a Infecção?')).toBeDisabled();
    await ask('dois');
    expect(button('Perguntar')).toBeDisabled();
    expect(fetch).toHaveBeenCalledTimes(1);

    // aba em segundo plano: o relógio anda sem os intervalos dispararem
    vi.setSystemTime(Date.now() + 11520_000);
    await wait(250);
    expect(button('O que é a Infecção?')).toBeEnabled();
    expect(button('Perguntar')).toBeEnabled();
    expect(screen.queryByText(/Limite de perguntas/)).not.toBeInTheDocument();
  });

  it.each([undefined, '', '0', '-5', '1.5', 'Wed, 21 Oct 2026 07:28:00 GMT', '86401', '9'.repeat(400)])('Retry-After %j: sem contagem e sem bloqueio', async (header) => {
    stubChat(limited(header));
    render(<ChatPage />);
    await ask('um');

    expect(visible('Limite de perguntas atingido. Tente de novo mais tarde.')).toBeInTheDocument();
    expect(button('Tentar de novo')).toBeEnabled();
    fireEvent.change(field(), { target: { value: 'dois' } });
    expect(button('Perguntar')).toBeEnabled();
  });

  it('Retry-After de um dia inteiro ainda vale', async () => {
    stubChat(limited('86400'));
    render(<ChatPage />);
    await ask('um');
    expect(visible('Limite de perguntas atingido. Tente de novo em 24 h.')).toBeInTheDocument();
  });

  it('relógio do sistema voltando não estica a espera, e o intervalo para ao liberar', async () => {
    const fetch = stubChat(limited('42'), sseResponse(sse('delta', { text: 'Foi.' }), sse('done', {})));
    render(<ChatPage />);
    await ask('um');

    vi.setSystemTime(Date.now() - 3_600_000);
    await wait(250);
    expect(visible('Limite de perguntas atingido. Tente de novo em 42 s.')).toBeInTheDocument();
    await wait(42_000);
    expect(visible('Limite de perguntas atingido. Já pode tentar de novo.')).toBeInTheDocument();
    expect(vi.getTimerCount()).toBe(0);
    await ask('dois');
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('numa conversa nova o leitor de tela ouve o bloqueio e a liberação, sem contagem', async () => {
    stubChat(limited('42'));
    render(<ChatPage />);
    const heard = () => screen.getAllByRole('status').map((s) => s.textContent).filter(Boolean);
    await ask('um');
    expect(heard()).toEqual(['A resposta falhou. Limite de perguntas atingido. Tente de novo em 42 s.']);

    fireEvent.click(screen.getAllByRole('button', { name: 'Nova conversa' })[0]);
    expect(heard()).toEqual(['Limite de perguntas atingido. Espere para perguntar de novo.']);
    await wait(10_000);
    expect(heard()).toEqual(['Limite de perguntas atingido. Espere para perguntar de novo.']);
    await wait(33_000);
    expect(heard()).toEqual(['Já dá para perguntar de novo.']);
  });

  it('repete o aviso acima do campo só quando o turno limitado sai da área visível', async () => {
    let scroll: (visible: boolean) => void = () => {};
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(callback: (entries: { isIntersecting: boolean }[]) => void) {
          scroll = (isIntersecting) => act(() => callback([{ isIntersecting }]));
        }
        observe() {}
        disconnect() {}
      },
    );
    stubChat(limited('42'));
    render(<ChatPage />);
    await ask('um');
    const notices = () => screen.queryAllByText('Limite de perguntas atingido. Tente de novo em 42 s.', { selector: 'p:not([role])' });

    expect(notices()).toHaveLength(1);
    scroll(false);
    expect(notices()).toHaveLength(2);
    scroll(true);
    expect(notices()).toHaveLength(1);
  });

  it('RATE_LIMIT_UNAVAILABLE: indisponível por um momento, sem bloqueio', async () => {
    stubChat(failure(503, 'RATE_LIMIT_UNAVAILABLE'));
    render(<ChatPage />);
    await ask('um');

    expect(visible('O chat está temporariamente indisponível. Tente de novo daqui a pouco.')).toBeInTheDocument();
    expect(screen.queryByText(/não está configurada/)).not.toBeInTheDocument();
    expect(button('Tentar de novo')).toBeEnabled();
  });
});

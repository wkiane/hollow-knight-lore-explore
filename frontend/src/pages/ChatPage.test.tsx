import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { sse, sseResponse } from '../test/sseResponse';
import type { ChatRequest } from '../types/chat';
import ChatPage from './ChatPage';

const answer = (text: string) =>
  sseResponse(
    sse('delta', { text }),
    sse('sources', {
      license: { name: 'CC BY-SA 3.0', url: 'https://creativecommons.org/licenses/by-sa/3.0/' },
      sources: [
        {
          number: 1,
          id: 7,
          page: 'The Pale King',
          section: 'Background',
          text: 'The Pale King is a pale higher being.',
          url: 'https://hollowknight.wiki/w/The_Pale_King',
          revision_id: 1,
        },
      ],
    }),
    sse('done', {}),
  );

/** Só o chat usa o mock do teste; a lista de conversas vem sempre vazia. */
const stubChat = (chat: (url: string, init: RequestInit) => unknown) =>
  vi.stubGlobal('fetch', (url: string, init: RequestInit) =>
    url.endsWith('/conversations') ? Promise.resolve(new Response('{"conversations":[]}')) : chat(url, init),
  );

/** Resposta que só termina quando o teste manda. */
function pendingAnswer() {
  let finish = () => {};
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      finish = () => {
        c.enqueue(new TextEncoder().encode(sse('delta', { text: 'Fim.' }) + sse('done', {})));
        c.close();
      };
    },
  });
  stubChat(vi.fn().mockResolvedValue(new Response(body)));
  return () => finish();
}

const sent = (fetch: ReturnType<typeof vi.fn>, call: number) => JSON.parse(fetch.mock.calls[call][1].body) as ChatRequest;
const chatStatus = () => screen.getAllByRole('status')[0];
const field = () => screen.getByRole('textbox', { name: 'Sua pergunta sobre a lore' });

afterEach(() => {
  window.history.replaceState(null, '', '/');
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('ChatPage', () => {
  it('envia com Enter (Shift+Enter quebra linha) e cita a fonte', async () => {
    const fetch = vi.fn().mockResolvedValue(answer('O rei [1]. Sem fonte [9].'));
    stubChat(fetch);
    render(<ChatPage />);

    await userEvent.type(field(), 'Quem{Shift>}{Enter}{/Shift}é?{Enter}');

    const cite = await screen.findByRole('button', { name: 'Ver fonte 1' });
    expect(sent(fetch, 0)).toMatchObject({ question: 'Quem\né?' });
    expect(Object.keys(sent(fetch, 0)).sort()).toEqual(['conversation_id', 'question', 'turn_id']);
    expect(field()).toHaveValue('');
    expect(screen.queryByText(/\[9\]/)).not.toBeInTheDocument();

    await userEvent.click(cite);
    expect(screen.getByText('The Pale King is a pale higher being.').closest('details')).toHaveAttribute('open');
    const wiki = screen.getByRole('link', { name: /na wiki/ });
    expect(wiki).toHaveAttribute('rel', 'noreferrer');
    expect(wiki).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('link', { name: 'CC BY-SA 3.0' })).toBeInTheDocument();
  });

  it('tenta de novo sem duplicar a pergunta', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(sseResponse(sse('error', { error: { code: 'LLM_LIMIT', message: 'x' } })))
      .mockResolvedValueOnce(answer('Agora foi.'));
    stubChat(fetch);
    render(<ChatPage />);

    await userEvent.click(screen.getByRole('button', { name: 'O que é a Infecção?' }));
    expect(await screen.findByText(/limite de uso da IA/, { selector: 'p:not([role])' })).toBeInTheDocument();
    // o leitor de tela ouve o motivo, uma vez só
    expect(chatStatus()).toHaveTextContent(/^A resposta falhou\. O limite de uso da IA/);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }));

    expect(await screen.findByText('Agora foi.')).toBeInTheDocument();
    expect(within(screen.getByRole('list', { name: 'Conversa' })).getAllByRole('heading', { level: 2 })).toHaveLength(1);
    expect(sent(fetch, 1)).toEqual(sent(fetch, 0));
  });

  it('bloqueia novo envio, para a resposta e começa outra conversa', async () => {
    const fetch = vi.fn((_url: string, init: RequestInit) =>
      Promise.resolve(
        new Response(
          new ReadableStream({
            start(c) {
              init.signal!.addEventListener('abort', () => c.error(init.signal!.reason));
            },
          }),
        ),
      ),
    );
    stubChat(fetch);
    render(<ChatPage />);

    await userEvent.type(field(), 'um{Enter}');
    await userEvent.type(field(), 'dois{Enter}');
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(field()).toHaveValue('dois');

    await userEvent.click(screen.getByRole('button', { name: 'Parar' }));
    expect(screen.getByText(/Resposta interrompida\./, { selector: 'p:not([role])' })).toBeInTheDocument();
    expect(fetch.mock.calls[0][1].signal!.aborted).toBe(true);

    await userEvent.type(field(), '{Enter}');
    const [first, second] = [0, 1].map((i) => JSON.parse(fetch.mock.calls[i][1].body as string) as ChatRequest);
    expect(second.question).toBe('dois');
    expect(second.turn_id).not.toBe(first.turn_id);
    expect(second.conversation_id).toBe(first.conversation_id);

    await userEvent.click(screen.getAllByRole('button', { name: 'Nova conversa' })[0]);
    expect(fetch.mock.calls[1][1].signal!.aborted).toBe(true);
    await userEvent.type(field(), 'três{Enter}');
    expect(JSON.parse(fetch.mock.calls[2][1].body as string).conversation_id).not.toBe(first.conversation_id);
  });

  it('fica no topo sem conversa, na abertura e depois de "Nova conversa"', async () => {
    // jsdom não tem layout: simula uma tela baixa, com conteúdo maior que a área.
    vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockReturnValue(500);
    const scrollTop = vi.spyOn(Element.prototype, 'scrollTop', 'set');
    stubChat(vi.fn().mockResolvedValue(answer('Oi.')));
    render(<ChatPage />);
    expect(scrollTop).not.toHaveBeenCalledWith(500);

    await userEvent.type(field(), 'um{Enter}');
    await screen.findByText(/^Oi\./);
    expect(scrollTop).toHaveBeenLastCalledWith(500);

    await userEvent.click(screen.getAllByRole('button', { name: 'Nova conversa' })[0]);
    expect(scrollTop).toHaveBeenLastCalledWith(0);
  });

  it('o segundo clique de um duplo clique em "Perguntar" não interrompe', async () => {
    const finish = pendingAnswer();
    render(<ChatPage />);

    await userEvent.type(field(), 'um');
    await userEvent.click(screen.getByRole('button', { name: 'Perguntar' }));
    await userEvent.click(screen.getByRole('button', { name: 'Parar' }));
    finish();

    expect(await screen.findByText('Fim.')).toBeInTheDocument();
  });

  it('leva o foco para o campo quando a resposta termina com o foco em "Parar"', async () => {
    const finish = pendingAnswer();
    render(<ChatPage />);

    await userEvent.type(field(), 'um{Enter}');
    screen.getByRole('button', { name: 'Parar' }).focus();
    finish();

    await screen.findByText('Fim.');
    expect(field()).toHaveFocus();
  });

  it('não rouba o foco de outro elemento quando a resposta termina', async () => {
    const finish = pendingAnswer();
    render(<ChatPage />);

    await userEvent.type(field(), 'um{Enter}');
    const other = screen.getAllByRole('button', { name: 'Nova conversa' })[0];
    other.focus();
    finish();

    await screen.findByText('Fim.');
    expect(other).toHaveFocus();
  });
});

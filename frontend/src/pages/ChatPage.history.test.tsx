import { StrictMode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { sse, sseResponse } from '../test/sseResponse';
import type { ChatRequest } from '../types/chat';
import ChatPage from './ChatPage';

const A = '7b0c5a52-9d0e-4a53-8a3c-0f3f6f1f2a11';
const B = '1c1c5a52-9d0e-4a53-8a3c-0f3f6f1f2a22';
const license = { name: 'CC BY-SA 3.0', url: 'https://creativecommons.org/licenses/by-sa/3.0/' };
const source = {
  number: 1,
  id: 7,
  page: 'The Pale King',
  section: '',
  text: 'The Pale King is a pale higher being.',
  url: 'https://hollowknight.wiki/w/The_Pale_King',
  revision_id: 1,
};
const summary = (id: string, title: string) => ({ id, title, updated_at: '2026-12-21T23:18:27Z' });
const conversation = (id: string, title: string) => ({
  ...summary(id, title),
  license,
  turns: [{ id: `turno-${id}`, question: title, answer: `Resposta de ${title} [1].`, sources: [source] }],
});

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const notFound = () => json({ error: { code: 'NOT_FOUND', message: 'm' } }, 404);

type Handler = (init: RequestInit) => Response | Promise<Response>;

/** Servidor falso, por "MÉTODO /caminho". O que não for definido usa o padrão: duas conversas salvas. */
function server(routes: Record<string, Handler> = {}) {
  const saved = [summary(A, 'Alma'), summary(B, 'Besouros')];
  const all: Record<string, Handler> = {
    'GET /conversations': () => json({ conversations: saved }),
    [`GET /conversations/${A}`]: () => json(conversation(A, 'Alma')),
    [`GET /conversations/${B}`]: () => json(conversation(B, 'Besouros')),
    [`DELETE /conversations/${A}`]: () => new Response(null, { status: 204 }),
    'POST /chat': () => sseResponse(sse('delta', { text: 'Nova resposta.' }), sse('done', {})),
    ...routes,
  };
  const fetch = vi.fn(async (url: string, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${url.replace(/^.*\/api/, '')}`;
    return all[key]?.(init) ?? notFound();
  });
  vi.stubGlobal('fetch', fetch);
  const calls = (method: string) => fetch.mock.calls.filter(([, init]) => (init?.method ?? 'GET') === method);
  return { calls };
}

/** Resposta que o teste libera quando quiser. */
function deferred() {
  let resolve: (r: Response) => void = () => {};
  const promise = new Promise<Response>((r) => (resolve = r));
  return { handler: () => promise, resolve: (r: Response) => act(async () => resolve(r)) };
}

/** Stream que fica aberto depois do primeiro pedaço e registra o cancelamento. */
function openStream() {
  const state: { signal?: AbortSignal } = {};
  const handler: Handler = (init) => {
    state.signal = init.signal!;
    return new Response(
      new ReadableStream({
        start(c) {
          c.enqueue(new TextEncoder().encode(sse('delta', { text: 'Pedaço solto.' })));
          init.signal!.addEventListener('abort', () => c.error(init.signal!.reason));
        },
      }),
    );
  };
  return { handler, state };
}

const open = (path = '/') => {
  window.history.replaceState(null, '', path);
  render(
    <StrictMode>
      <ChatPage />
    </StrictMode>,
  );
};
const item = (title: string) => screen.findByRole('button', { name: new RegExp(`^${title}`) });
const chatStatus = () => screen.getAllByRole('status')[0];
const announced = () => screen.getAllByRole('status').map((r) => r.textContent).filter(Boolean);
const field = () => screen.getByRole('textbox', { name: 'Sua pergunta sobre a lore' });
const address = () => window.location.search;

afterEach(() => {
  window.history.replaceState(null, '', '/');
  vi.unstubAllGlobals();
});

describe('conversas salvas', () => {
  it.each([
    ['com usage', { input_tokens: 4210, output_tokens: 312 }, '4.522 tokens · 4.210 de entrada · 312 de saída'],
    ['com usage null', null, ''],
    ['sem usage', undefined, ''],
  ])('reabre turno %s', async (_, usage, line) => {
    const saved = conversation(A, 'Alma');
    server({ [`GET /conversations/${A}`]: () => json({ ...saved, turns: [{ ...saved.turns[0], usage }] }) });
    open(`/?c=${A}`);

    await screen.findByText(/Resposta de Alma/);
    const turn = screen.getByRole('list', { name: 'Conversa' });
    if (line) expect(turn).toHaveTextContent(line);
    else expect(turn).not.toHaveTextContent('tokens');
  });

  it('lista, reabre com citações e fontes, e continua de onde parou', async () => {
    const { calls } = server();
    open();

    await userEvent.click(await item('Alma'));
    expect(await screen.findByText(/Resposta de Alma/)).toBeInTheDocument();
    expect(address()).toBe(`?c=${A}`);
    expect(await item('Alma')).toHaveAttribute('aria-current', 'page');
    expect(chatStatus()).toHaveTextContent('Conversa aberta.');
    await userEvent.click(screen.getByRole('button', { name: 'Ver fonte 1' }));
    expect(screen.getByText(source.text).closest('details')).toHaveAttribute('open');
    expect(screen.getByRole('link', { name: license.name })).toBeInTheDocument();

    const listed = calls('GET').filter(([url]) => url.endsWith('/conversations')).length;
    await userEvent.type(field(), 'E depois?{Enter}');
    expect(await screen.findByText('Nova resposta.')).toBeInTheDocument();
    const body = JSON.parse(calls('POST')[0][1]!.body as string) as ChatRequest;
    expect(body).toMatchObject({ conversation_id: A, question: 'E depois?' });
    // depois do done, a lista é pedida de novo
    await waitFor(() =>
      expect(calls('GET').filter(([url]) => url.endsWith('/conversations')).length).toBeGreaterThan(listed),
    );
  });

  it('só dá endereço à conversa nova quando o primeiro turno termina bem', async () => {
    const chat = deferred();
    const { calls } = server({ 'POST /chat': chat.handler });
    open();

    await userEvent.type(field(), 'um{Enter}');
    expect(address()).toBe('');
    await chat.resolve(sseResponse(sse('delta', { text: 'Ok.' }), sse('done', {})));
    await screen.findByText('Ok.');
    const body = JSON.parse(calls('POST')[0][1]!.body as string) as ChatRequest;
    await waitFor(() => expect(address()).toBe(`?c=${body.conversation_id}`));
  });

  it('reabre pelo endereço e acompanha voltar do navegador', async () => {
    server();
    open(`/?c=${A}`);
    expect(await screen.findByText(/Resposta de Alma/)).toBeInTheDocument();

    await userEvent.click(await item('Besouros'));
    await screen.findByText(/Resposta de Besouros/);
    act(() => window.history.back());

    expect(await screen.findByText(/Resposta de Alma/)).toBeInTheDocument();
    expect(screen.queryByText(/Resposta de Besouros/)).not.toBeInTheDocument();
  });

  it.each(['nao-e-uuid', '..', '00000000-0000-4000-8000-000000000000'])('avisa quando c=%s não existe', async (c) => {
    server();
    open(`/?c=${c}`);

    expect(await screen.findByRole('heading', { name: 'Conversa não encontrada' })).toBeInTheDocument();
    await userEvent.type(field(), 'oi');
    expect(screen.getByRole('button', { name: 'Perguntar' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Começar conversa nova' }));
    expect(address()).toBe('');
    expect(screen.getByRole('button', { name: 'O que é a Infecção?' })).toBeInTheDocument();
  });

  it('tenta abrir de novo depois de uma falha', async () => {
    let failures = 2; // o StrictMode pede duas vezes na abertura
    server({
      [`GET /conversations/${A}`]: () => (failures-- > 0 ? json({}, 500) : json(conversation(A, 'Alma'))),
    });
    open(`/?c=${A}`);

    expect(await screen.findByRole('heading', { name: 'Não foi possível abrir a conversa' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }));
    expect(await screen.findByText(/Resposta de Alma/)).toBeInTheDocument();
  });

  it('com dois cliques rápidos vale o último, mesmo que o primeiro responda depois', async () => {
    const slow = deferred();
    server({ [`GET /conversations/${A}`]: slow.handler });
    open();

    await userEvent.click(await item('Alma'));
    await userEvent.click(await item('Besouros'));
    await screen.findByText(/Resposta de Besouros/);
    await slow.resolve(json(conversation(A, 'Alma')));

    expect(screen.queryByText(/Resposta de Alma/)).not.toBeInTheDocument();
    expect(address()).toBe(`?c=${B}`);
  });

  it('trocar de conversa durante a resposta interrompe o stream sem vazar texto', async () => {
    const stream = openStream();
    server({ 'POST /chat': stream.handler });
    open();

    await userEvent.type(field(), 'um{Enter}');
    await screen.findByText('Pedaço solto.');
    await userEvent.click(await item('Besouros'));
    await screen.findByText(/Resposta de Besouros/);

    expect(stream.state.signal!.aborted).toBe(true);
    expect(screen.queryByText('Pedaço solto.')).not.toBeInTheDocument();
    expect(address()).toBe(`?c=${B}`);
  });

  it('pede confirmação e apagar a conversa aberta leva para uma nova', async () => {
    const { calls } = server();
    open(`/?c=${A}`);
    await screen.findByText(/Resposta de Alma/);
    const trash = () => screen.getByRole('button', { name: 'Apagar a conversa "Alma"' });

    await userEvent.click(trash());
    const dialog = screen.getByRole('dialog', { name: 'Apagar conversa' });
    expect(dialog).toHaveTextContent('Não tem volta');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }));
    expect(calls('DELETE')).toHaveLength(0);

    await userEvent.click(trash());
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Apagar' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(calls('DELETE')).toHaveLength(1);
    expect(address()).toBe('');
    expect(screen.getByRole('button', { name: 'O que é a Infecção?' })).toBeInTheDocument();
  });

  it('apagar a conversa durante a resposta interrompe o stream antes do DELETE', async () => {
    const stream = openStream();
    let abortedAtDelete: boolean | undefined;
    server({
      'POST /chat': stream.handler,
      [`DELETE /conversations/${A}`]: () => {
        abortedAtDelete = stream.state.signal!.aborted;
        return new Response(null, { status: 204 });
      },
    });
    open(`/?c=${A}`);
    await screen.findByText(/Resposta de Alma/);
    await userEvent.type(field(), 'mais{Enter}');
    await screen.findByText('Pedaço solto.');

    await userEvent.click(screen.getByRole('button', { name: 'Apagar a conversa "Alma"' }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Apagar' }));

    await waitFor(() => expect(screen.queryByText('Pedaço solto.')).not.toBeInTheDocument());
    expect(abortedAtDelete).toBe(true);
  });

  it('mantém a conversa e avisa quando apagar falha', async () => {
    server({ [`DELETE /conversations/${A}`]: () => json({}, 500) });
    open();
    await item('Alma');

    await userEvent.click(screen.getByRole('button', { name: 'Apagar a conversa "Alma"' }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Apagar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Não deu para confirmar a exclusão');
    expect(within(screen.getByRole('dialog')).getByRole('button', { name: 'Tentar de novo' })).toBeInTheDocument();
    expect(await item('Alma')).toBeInTheDocument();
  });

  it('erro na lista não impede o chat, e dá para tentar de novo', async () => {
    let failing = true;
    server({
      'GET /conversations': () => (failing ? json({}, 500) : json({ conversations: [] })),
    });
    open();

    await waitFor(() => expect(announced()).toContain('Não deu para carregar as conversas.'));
    await userEvent.type(field(), 'um{Enter}');
    expect(await screen.findByText('Nova resposta.')).toBeInTheDocument();

    failing = false;
    await userEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }));
    expect(await screen.findByText(/Nenhuma conversa salva ainda/)).toBeInTheDocument();
  });

  it('no celular, o painel abre pelo botão e fecha ao escolher ou ao tocar fora', async () => {
    server();
    open();
    await item('Alma');
    const opener = () => screen.getByRole('button', { name: 'Conversas' });

    await userEvent.click(opener());
    await userEvent.click(screen.getByRole('dialog', { name: 'Conversas salvas' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await userEvent.click(opener());
    const drawer = screen.getByRole('dialog', { name: 'Conversas salvas' });
    await userEvent.click(within(drawer).getByRole('button', { name: /^Alma/ }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(await screen.findByText(/Resposta de Alma/)).toBeInTheDocument();
  });

  const askDelete = () => userEvent.click(screen.getByRole('button', { name: 'Apagar a conversa "Alma"' }));
  const inDialog = (name: string) => within(screen.getByRole('dialog', { name: 'Apagar conversa' })).getByRole('button', { name });

  it('não deixa dispensar o diálogo enquanto o DELETE está pendente', async () => {
    const pending = deferred();
    const { calls } = server({ [`DELETE /conversations/${A}`]: pending.handler });
    open();
    await item('Alma');
    await askDelete();
    await userEvent.click(inDialog('Apagar'));
    const dialog = screen.getByRole<HTMLDialogElement>('dialog', { name: 'Apagar conversa' });

    await userEvent.click(inDialog('Cancelar'));
    await userEvent.click(dialog);
    expect(fireEvent(dialog, new Event('cancel', { cancelable: true }))).toBe(false);
    expect(fireEvent.keyDown(dialog, { key: 'Escape' })).toBe(false);
    act(() => dialog.close()); // o que o Chrome faz no segundo Esc
    await userEvent.click(inDialog('Apagando…'));
    expect(dialog.open).toBe(true);
    expect(calls('DELETE')).toHaveLength(1);

    await pending.resolve(new Response(null, { status: 204 }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('o fim do DELETE não limpa a tela se outra conversa foi aberta', async () => {
    const pending = deferred();
    server({ [`DELETE /conversations/${A}`]: pending.handler });
    open(`/?c=${B}`);
    await screen.findByText(/Resposta de Besouros/);
    await userEvent.click(await item('Alma'));
    await screen.findByText(/Resposta de Alma/);
    await askDelete();
    await userEvent.click(inDialog('Apagar'));
    act(() => window.history.back());
    await screen.findByText(/Resposta de Besouros/);

    await pending.resolve(new Response(null, { status: 204 }));
    expect(screen.getByText(/Resposta de Besouros/)).toBeInTheDocument();
    expect(address()).toBe(`?c=${B}`);
  });

  it('em tela estreita, apagar pela gaveta leva o foco a um controle visível e anuncia', async () => {
    server();
    open(`/?c=${A}`);
    await screen.findByText(/Resposta de Alma/);
    await userEvent.click(screen.getByRole('button', { name: 'Conversas' }));
    const drawer = screen.getByRole('dialog', { name: 'Conversas salvas' });
    await userEvent.click(within(drawer).getByRole('button', { name: 'Apagar a conversa "Alma"' }));
    await userEvent.click(inDialog('Apagar'));

    await waitFor(() => expect(screen.getByRole('button', { name: 'Conversas' })).toHaveFocus());
    await waitFor(() => expect(announced()).toContain('Conversa apagada.'));
  });

  it('aceita o id em maiúsculas no endereço', async () => {
    server();
    open(`/?c=${A.toUpperCase()}`);
    expect(await screen.findByText(/Resposta de Alma/)).toBeInTheDocument();
    expect(await item('Alma')).toHaveAttribute('aria-current', 'page');
  });

  it('atualiza a lista quando a conversa aberta já não existe', async () => {
    let gone = false;
    server({
      'GET /conversations': () => json({ conversations: gone ? [] : [summary(A, 'Alma')] }),
      [`GET /conversations/${A}`]: () => {
        gone = true; // apagada em outra aba
        return notFound();
      },
    });
    open();
    await userEvent.click(await item('Alma'));
    expect(await screen.findByText(/Nenhuma conversa salva ainda/)).toBeInTheDocument();
  });

  it.each([
    ['o stream cai', () => sseResponse(sse('delta', { text: 'Meio.' }))],
    ['a rede falha', () => Promise.reject(new TypeError('rede'))],
  ])('quando %s depois de salvar, grava o endereço e repete o turn_id', async (_, fail) => {
    let id = '';
    const { calls } = server({
      'GET /conversations': () => json({ conversations: id ? [summary(id, 'um')] : [] }),
      'POST /chat': (init) => {
        id = (JSON.parse(init.body as string) as ChatRequest).conversation_id;
        return fail();
      },
    });
    open();
    await userEvent.type(field(), 'um{Enter}');

    await waitFor(() => expect(address()).toBe(`?c=${id}`));
    expect(await item('um')).toHaveAttribute('aria-current', 'page');
    await userEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }));
    const [first, second] = calls('POST').map(([, init]) => (JSON.parse(init!.body as string) as ChatRequest).turn_id);
    expect(second).toBe(first);
  });

  it('apagar outra durante a resposta anuncia a exclusão sem calar o chat, duas vezes seguidas', async () => {
    const chat = deferred();
    server({
      'POST /chat': chat.handler,
      [`DELETE /conversations/${B}`]: () => new Response(null, { status: 204 }),
    });
    open();
    await item('Alma');
    await userEvent.type(field(), 'um{Enter}');

    await askDelete();
    await userEvent.click(inDialog('Apagar'));
    await waitFor(() => expect(announced()).toEqual(['Respondendo.', 'Conversa apagada.']));

    // a segunda esvazia a região antes, senão o texto igual não seria lido
    await userEvent.click(screen.getByRole('button', { name: 'Apagar a conversa "Besouros"' }));
    expect(announced()).toEqual(['Respondendo.']);
    await userEvent.click(inDialog('Apagar'));
    await waitFor(() => expect(announced()).toEqual(['Respondendo.', 'Conversa apagada.']));

    await chat.resolve(sseResponse(sse('error', { error: { code: 'LLM_ERROR', message: 'x' } })));
    await waitFor(() => expect(chatStatus()).toHaveTextContent('A resposta falhou.'));
  });

  it('não repete a falha da lista quando a gaveta é reaberta', async () => {
    server({ 'GET /conversations': () => json({}, 500) });
    open();
    await waitFor(() => expect(announced()).toEqual(['Não deu para carregar as conversas.']));

    await userEvent.click(screen.getByRole('button', { name: 'Conversas' }));
    expect(announced()).toEqual(['Não deu para carregar as conversas.']); // só a da página, já lida
    const drawer = screen.getByRole('dialog', { name: 'Conversas salvas' });
    // tentar de novo dentro da gaveta e falhar volta a anunciar ali
    await userEvent.click(within(drawer).getByRole('button', { name: 'Tentar de novo' }));
    await waitFor(() => expect(within(drawer).getAllByRole('status')[1]).toHaveTextContent('Não deu para carregar'));
  });

  it('atualiza a lista quando apagar falha, porque o servidor pode ter apagado', async () => {
    let gone = false;
    server({
      'GET /conversations': () => json({ conversations: gone ? [] : [summary(A, 'Alma')] }),
      [`DELETE /conversations/${A}`]: () => {
        gone = true;
        return json({}, 500);
      },
    });
    open();
    await item('Alma');
    await askDelete();
    await userEvent.click(inDialog('Apagar'));
    expect(await screen.findByText(/Nenhuma conversa salva ainda/)).toBeInTheDocument();
  });

  it('guarda o anúncio do chat até a gaveta fechar', async () => {
    const chat = deferred();
    server({ 'POST /chat': chat.handler });
    open();
    await userEvent.type(field(), 'um{Enter}');
    await userEvent.click(screen.getByRole('button', { name: 'Conversas' }));
    const page = screen.getAllByRole('status').find((r) => !r.closest('dialog'))!;

    await chat.resolve(sseResponse(sse('error', { error: { code: 'LLM_ERROR', message: 'x' } })));
    expect(page).toHaveTextContent('Respondendo.');
    await userEvent.click(screen.getByRole('button', { name: 'Fechar' }));
    expect(page).toHaveTextContent('A resposta falhou.');
  });
});

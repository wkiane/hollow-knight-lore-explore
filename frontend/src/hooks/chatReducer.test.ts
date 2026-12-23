import { describe, expect, it } from 'vitest';
import { chatReducer, type ChatAction, type ChatState } from './chatReducer';

const empty: ChatState = { conversationId: 'c1', turns: [], view: 'ready', live: false, limit: null };
const run = (...actions: ChatAction[]) => actions.reduce(chatReducer, empty);
const ask: ChatAction = { type: 'ASK', id: '1', question: 'Q1' };
const delta = (text: string, id = '1'): ChatAction => ({ type: 'EVENT', id, event: { event: 'delta', data: { text } } });
const usage = { input_tokens: 4210, output_tokens: 312 };
const done: ChatAction = { type: 'DONE', id: '1', usage };
const searching: ChatAction = { type: 'EVENT', id: '1', event: { event: 'searching', data: { query: 'Pale King' } } };

describe('chatReducer', () => {
  it('ASK cria um turno respondendo', () => {
    expect(run(ask).turns).toMatchObject([{ id: '1', question: 'Q1', answer: '', status: 'streaming' }]);
  });

  it('delta acumula e searching depois dele descarta o rascunho', () => {
    expect(run(ask, delta('ras'), delta('cunho')).turns[0].answer).toBe('rascunho');
    expect(run(ask, delta('rascunho'), searching).turns[0]).toMatchObject({ answer: '', searching: 'Pale King' });
    expect(run(ask, searching, delta('final')).turns[0]).toMatchObject({ answer: 'final', searching: null });
  });

  it('sources guarda fontes e licença', () => {
    const license = { name: 'CC', url: 'u' };
    const state = run(ask, { type: 'EVENT', id: '1', event: { event: 'sources', data: { license, sources: [] } } });
    expect(state.turns[0].license).toEqual(license);
  });

  it('DONE conclui; resposta vazia vira erro', () => {
    expect(run(ask, delta('ok'), done).turns[0].status).toBe('done');
    expect(run(ask, done).turns[0]).toMatchObject({ status: 'error', errorCode: 'LLM_ERROR' });
  });

  it('DONE guarda o usage (ou null); erro não guarda e RETRY o descarta', () => {
    expect(run(ask, delta('ok'), done).turns[0].usage).toEqual(usage);
    expect(run(ask, delta('ok'), { type: 'DONE', id: '1', usage: null }).turns[0].usage).toBeNull();
    expect(run(ask, done).turns[0].usage).toBeNull();
    expect(run(ask, delta('ok'), done, { type: 'RETRY', id: '1' }).turns[0].usage).toBeNull();
  });

  it('FAIL marca o erro e RETRY recomeça o mesmo turno', () => {
    const failed: ChatAction[] = [ask, delta('meio'), { type: 'FAIL', id: '1', code: 'LLM_LIMIT' }];
    expect(run(...failed).turns[0]).toMatchObject({ status: 'error', errorCode: 'LLM_LIMIT' });
    const retried = run(...failed, { type: 'RETRY', id: '1' });
    expect(retried.turns).toHaveLength(1);
    expect(retried.turns[0]).toMatchObject({ question: 'Q1', answer: '', status: 'streaming', errorCode: null });
  });

  it('STOP interrompe e eventos atrasados são ignorados', () => {
    const state = run(ask, delta('a'), { type: 'STOP' }, delta('b'), done);
    expect(state.turns[0]).toMatchObject({ status: 'stopped', answer: 'a' });
  });

  it('RESET limpa e troca o conversation_id', () => {
    expect(run(ask, { type: 'RESET', conversationId: 'c2' })).toEqual({ ...empty, conversationId: 'c2' });
  });

  const license = { name: 'CC', url: 'u' };
  const loaded = (conversationId: string): ChatAction => ({
    type: 'LOADED',
    conversationId,
    license,
    turns: [{ id: 't', question: 'Q', answer: 'R [1]', sources: [], usage }],
  });

  it('OPEN e LOADED restauram os turnos como respostas prontas', () => {
    expect(run(ask, { type: 'OPEN', conversationId: 'c2' })).toMatchObject({ turns: [], view: 'loading', live: false });
    const state = run({ type: 'OPEN', conversationId: 'c2' }, loaded('c2'));
    expect(state).toMatchObject({ view: 'ready', live: false });
    expect(state.turns[0]).toMatchObject({ id: 't', answer: 'R [1]', license, status: 'done', usage });
  });

  it('LOADED e LOAD_FAILED de outra conversa são ignorados', () => {
    const state = run({ type: 'OPEN', conversationId: 'c3' }, loaded('c2'), {
      type: 'LOAD_FAILED',
      conversationId: 'c2',
      notFound: true,
    });
    expect(state).toMatchObject({ conversationId: 'c3', view: 'loading', turns: [] });
  });

  it('LOAD_FAILED distingue conversa inexistente de falha', () => {
    const open: ChatAction = { type: 'OPEN', conversationId: 'c2' };
    expect(run(open, { type: 'LOAD_FAILED', conversationId: 'c2', notFound: true }).view).toBe('notFound');
    expect(run(open, { type: 'LOAD_FAILED', conversationId: 'c2', notFound: false }).view).toBe('error');
  });
});

describe('limite de perguntas', () => {
  const limit = { until: 1000, deadline: 1000, seconds: 42 };

  it('vale para todas as conversas: sobrevive a RESET e OPEN', () => {
    const limited: ChatAction = { type: 'LIMITED', limit };
    expect(run(limited).limit).toEqual(limit);
    expect(run(limited, { type: 'RESET', conversationId: 'c2' }).limit).toEqual(limit);
    expect(run(limited, { type: 'OPEN', conversationId: 'c2' }).limit).toEqual(limit);
    expect(run(limited, { type: 'LIMITED', limit: null }).limit).toBeNull();
  });
});

import { describe, expect, it } from 'vitest';
import { buildMessages, chatReducer, type ChatAction, type ChatState } from './chatReducer';

const empty: ChatState = { conversationId: 'c1', turns: [] };
const run = (...actions: ChatAction[]) => actions.reduce(chatReducer, empty);
const ask: ChatAction = { type: 'ASK', id: '1', question: 'Q1' };
const delta = (text: string, id = '1'): ChatAction => ({ type: 'EVENT', id, event: { event: 'delta', data: { text } } });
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
    expect(run(ask, delta('ok'), { type: 'DONE', id: '1' }).turns[0].status).toBe('done');
    expect(run(ask, { type: 'DONE', id: '1' }).turns[0]).toMatchObject({ status: 'error', errorCode: 'LLM_ERROR' });
  });

  it('FAIL marca o erro e RETRY recomeça o mesmo turno', () => {
    const failed: ChatAction[] = [ask, delta('meio'), { type: 'FAIL', id: '1', code: 'LLM_LIMIT' }];
    expect(run(...failed).turns[0]).toMatchObject({ status: 'error', errorCode: 'LLM_LIMIT' });
    const retried = run(...failed, { type: 'RETRY', id: '1' });
    expect(retried.turns).toHaveLength(1);
    expect(retried.turns[0]).toMatchObject({ question: 'Q1', answer: '', status: 'streaming', errorCode: null });
  });

  it('STOP interrompe e eventos atrasados são ignorados', () => {
    const state = run(ask, delta('a'), { type: 'STOP' }, delta('b'), { type: 'DONE', id: '1' });
    expect(state.turns[0]).toMatchObject({ status: 'stopped', answer: 'a' });
  });

  it('RESET limpa e troca o conversation_id', () => {
    expect(run(ask, { type: 'RESET', conversationId: 'c2' })).toEqual({ conversationId: 'c2', turns: [] });
  });
});

describe('buildMessages', () => {
  const done = (n: number, answer = `R${n}`): ChatAction[] => [
    { type: 'ASK', id: `${n}`, question: `Q${n}` },
    delta(answer, `${n}`),
    { type: 'DONE', id: `${n}` },
  ];

  it('deixa de fora turnos com erro ou interrompidos, com suas perguntas', () => {
    const state = run(
      ...done(1),
      { type: 'ASK', id: '2', question: 'Q2' },
      { type: 'FAIL', id: '2', code: 'NETWORK' },
      { type: 'ASK', id: '3', question: 'Q3' },
      delta('parcial', '3'),
      { type: 'STOP' },
    );
    expect(buildMessages(state.turns, 'Q4').map((m) => m.content)).toEqual(['Q1', 'R1', 'Q4']);
  });

  it('manda no máximo 20 mensagens, começando por user', () => {
    const state = run(...Array.from({ length: 15 }, (_, i) => done(i)).flat());
    const messages = buildMessages(state.turns, 'nova');
    expect(messages).toHaveLength(19);
    expect(messages[0]).toEqual({ role: 'user', content: 'Q6' });
    expect(messages.map((m) => m.role)).toEqual(messages.map((_, i) => (i % 2 ? 'assistant' : 'user')));
  });

  it('corta a resposta em 8000 caracteres', () => {
    const state = run(...done(1, 'a'.repeat(9000)));
    expect(buildMessages(state.turns, 'q')[1].content).toHaveLength(8000);
  });
});

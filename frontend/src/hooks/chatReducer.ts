import type { ChatEvent, ChatMessage, Turn } from '../types/chat';

export type ChatState = { conversationId: string; turns: Turn[] };

export type ChatAction =
  | { type: 'ASK'; id: string; question: string }
  | { type: 'RETRY'; id: string }
  | { type: 'EVENT'; id: string; event: ChatEvent }
  | { type: 'DONE'; id: string }
  | { type: 'FAIL'; id: string; code: string }
  | { type: 'STOP' }
  | { type: 'RESET'; conversationId: string };

const MAX_PAST_TURNS = 9; // 9 pares + a pergunta atual = 19 mensagens (o contrato aceita 20)
const MAX_ANSWER = 8000;

const newTurn = (id: string, question: string): Turn => ({
  id,
  question,
  answer: '',
  searching: null,
  license: null,
  sources: [],
  status: 'streaming',
  errorCode: null,
});

function applyEvent(turn: Turn, { event, data }: ChatEvent): Turn {
  switch (event) {
    case 'searching':
      // Texto anterior a uma busca era rascunho.
      return { ...turn, searching: data.query, answer: '' };
    case 'delta':
      return { ...turn, searching: null, answer: turn.answer + data.text };
    case 'sources':
      return { ...turn, license: data.license, sources: data.sources };
  }
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  // Só o turno que ainda está respondendo muda: evento atrasado de um stream cancelado é ignorado.
  const update = (id: string, change: (turn: Turn) => Turn): ChatState => ({
    ...state,
    turns: state.turns.map((t) => (t.id === id && t.status === 'streaming' ? change(t) : t)),
  });

  switch (action.type) {
    case 'ASK':
      return { ...state, turns: [...state.turns, newTurn(action.id, action.question)] };
    case 'RETRY':
      return { ...state, turns: state.turns.map((t) => (t.id === action.id ? newTurn(t.id, t.question) : t)) };
    case 'EVENT':
      return update(action.id, (t) => applyEvent(t, action.event));
    case 'DONE':
      // Resposta vazia não pode ir para o histórico: vira erro.
      return update(action.id, (t) =>
        t.answer.trim()
          ? { ...t, status: 'done', searching: null }
          : { ...t, status: 'error', searching: null, errorCode: 'LLM_ERROR' },
      );
    case 'FAIL':
      return update(action.id, (t) => ({ ...t, status: 'error', searching: null, errorCode: action.code }));
    case 'STOP':
      return {
        ...state,
        turns: state.turns.map((t) => (t.status === 'streaming' ? { ...t, status: 'stopped', searching: null } : t)),
      };
    case 'RESET':
      return { conversationId: action.conversationId, turns: [] };
  }
}

/** Só pares completos entram no histórico, o que mantém a alternância user/assistant. */
export function buildMessages(turns: Turn[], question: string): ChatMessage[] {
  const past = turns.filter((t) => t.status === 'done').slice(-MAX_PAST_TURNS);
  return [
    ...past.flatMap((t): ChatMessage[] => [
      { role: 'user', content: t.question },
      // Array.from corta por code point, sem partir um par surrogate.
      { role: 'assistant', content: Array.from(t.answer.trim()).slice(0, MAX_ANSWER).join('') },
    ]),
    { role: 'user', content: question },
  ];
}

import type { ChatEvent, License, Turn, Usage } from '../types/chat';
import type { SavedTurn } from '../types/conversation';

/** Limite de perguntas em vigor: fim no relógio do sistema (ms), fim no de `performance.now()` e duração (s). */
export type Limit = { until: number; deadline: number; seconds: number };

export type ChatState = {
  conversationId: string;
  turns: Turn[];
  /** Situação da conversa salva que está sendo aberta. Conversa nova é 'ready'. */
  view: 'ready' | 'loading' | 'error' | 'notFound';
  /** Houve pergunta nesta visita: só então o status do último turno é anunciado. */
  live: boolean;
  /** Último limite de perguntas. Vale para todas as conversas. */
  limit: Limit | null;
};

export type ChatAction =
  | { type: 'ASK'; id: string; question: string }
  | { type: 'RETRY'; id: string }
  | { type: 'EVENT'; id: string; event: ChatEvent }
  | { type: 'DONE'; id: string; usage: Usage | null }
  | { type: 'FAIL'; id: string; code: string }
  | { type: 'STOP' }
  | { type: 'LIMITED'; limit: Limit | null }
  | { type: 'RESET'; conversationId: string }
  | { type: 'OPEN'; conversationId: string }
  | { type: 'LOADED'; conversationId: string; license: License; turns: SavedTurn[] }
  | { type: 'LOAD_FAILED'; conversationId: string; notFound: boolean };

const newTurn = (id: string, question: string): Turn => ({
  id,
  question,
  answer: '',
  searching: null,
  license: null,
  sources: [],
  status: 'streaming',
  errorCode: null,
  usage: null,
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
      return { ...state, live: true, turns: [...state.turns, newTurn(action.id, action.question)] };
    case 'RETRY':
      return { ...state, live: true, turns: state.turns.map((t) => (t.id === action.id ? newTurn(t.id, t.question) : t)) };
    case 'EVENT':
      return update(action.id, (t) => applyEvent(t, action.event));
    case 'DONE':
      // Resposta vazia não serve: vira erro, para poder tentar de novo.
      return update(action.id, (t) =>
        t.answer.trim()
          ? { ...t, status: 'done', searching: null, usage: action.usage }
          : { ...t, status: 'error', searching: null, errorCode: 'LLM_ERROR' },
      );
    case 'FAIL':
      return update(action.id, (t) => ({ ...t, status: 'error', searching: null, errorCode: action.code }));
    case 'STOP':
      return {
        ...state,
        turns: state.turns.map((t) => (t.status === 'streaming' ? { ...t, status: 'stopped', searching: null } : t)),
      };
    case 'LIMITED':
      return { ...state, limit: action.limit };
    case 'RESET':
      return { ...state, conversationId: action.conversationId, turns: [], view: 'ready', live: false };
    case 'OPEN':
      return { ...state, conversationId: action.conversationId, turns: [], view: 'loading', live: false };
    // Resposta atrasada de outra conversa é ignorada: vale a última escolhida.
    case 'LOADED':
      if (action.conversationId !== state.conversationId) return state;
      return {
        ...state,
        view: 'ready',
        turns: action.turns.map((t) => ({
          ...newTurn(t.id, t.question),
          answer: t.answer,
          sources: t.sources,
          license: action.license,
          status: 'done',
          usage: t.usage ?? null,
        })),
      };
    case 'LOAD_FAILED':
      if (action.conversationId !== state.conversationId) return state;
      return { ...state, view: action.notFound ? 'notFound' : 'error' };
  }
}

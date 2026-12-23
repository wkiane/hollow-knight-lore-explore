import { useCallback, useEffect, useReducer, useRef } from 'react';
import { ApiError } from '../services/api';
import { streamChat } from '../services/chatService';
import { getConversation } from '../services/conversationService';
import { chatReducer, type ChatState } from './chatReducer';
import { conversationInUrl, writeConversationUrl } from './conversationUrl';
import { newId } from './newId';
import { secondsLeft, useSecondsLeft } from './useSecondsLeft';
import type { ConversationSummary } from '../types/conversation';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function initialState(): ChatState {
  const id = conversationInUrl();
  return { conversationId: id ?? newId(), turns: [], view: id === null ? 'ready' : 'loading', live: false, limit: null };
}

/** `refreshList`: chamado quando a lista de conversas pode ter ficado desatualizada. */
export function useChat(refreshList: () => Promise<ConversationSummary[] | null>) {
  const [state, dispatch] = useReducer(chatReducer, undefined, initialState);
  const stream = useRef<AbortController | null>(null);
  const loading = useRef<AbortController | null>(null);
  // A conversa aberta agora, para quem responde depois de um await.
  const shown = useRef(state.conversationId);
  const waiting = useSecondsLeft(state.limit);

  const abortAll = useCallback(() => {
    stream.current?.abort();
    loading.current?.abort();
  }, []);

  const load = useCallback(
    async (id: string) => {
      abortAll();
      shown.current = id;
      const current = new AbortController();
      loading.current = current;
      dispatch({ type: 'OPEN', conversationId: id });
      // Nem pergunta à API: "..", por exemplo, mudaria o caminho da requisição.
      if (!UUID.test(id)) {
        dispatch({ type: 'LOAD_FAILED', conversationId: id, notFound: true });
        return;
      }
      try {
        const { license, turns } = await getConversation(id, current.signal);
        if (!current.signal.aborted) dispatch({ type: 'LOADED', conversationId: id, license, turns });
      } catch (error) {
        if (current.signal.aborted) return;
        // apagada em outra aba: a lista daqui ainda a mostra
        if (error instanceof ApiError && error.status === 404) void refreshList();
        const notFound = error instanceof ApiError && (error.status === 404 || error.status === 422);
        dispatch({ type: 'LOAD_FAILED', conversationId: id, notFound });
      }
    },
    [abortAll, refreshList],
  );

  const startNew = useCallback(() => {
    abortAll();
    shown.current = newId();
    dispatch({ type: 'RESET', conversationId: shown.current });
  }, [abortAll]);

  // Abertura da página e voltar/avançar do navegador.
  useEffect(() => {
    const sync = () => {
      const id = conversationInUrl();
      if (id === null) startNew();
      else void load(id);
    };
    if (conversationInUrl() !== null) sync();
    window.addEventListener('popstate', sync);
    return () => {
      window.removeEventListener('popstate', sync);
      abortAll();
    };
  }, [load, startNew, abortAll]);

  /** A conexão pode ter caído depois de o servidor salvar: se a conversa está na lista, ela existe. */
  async function recoverAddress(conversationId: string) {
    const items = await refreshList();
    if (shown.current === conversationId && items?.some((c) => c.id === conversationId)) {
      writeConversationUrl(conversationId, 'replace');
    }
  }

  async function run(id: string, question: string) {
    const current = new AbortController();
    stream.current = current;
    const conversationId = state.conversationId;
    try {
      const usage = await streamChat({ conversation_id: conversationId, turn_id: id, question }, current.signal, (event) =>
        dispatch({ type: 'EVENT', id, event }),
      );
      dispatch({ type: 'DONE', id, usage });
      writeConversationUrl(conversationId, 'replace');
      void refreshList();
    } catch (error) {
      // Trocar de conversa antes de o 429 chegar cancela o pedido e o limite não é registrado (a próxima
      // pergunta o recebe). Se a resposta já tinha sido lida, registra mesmo com o pedido abortado.
      if (error instanceof ApiError && error.code === 'RATE_LIMITED') {
        const seconds = error.retryAfter;
        const limit =
          seconds === null ? null : { until: Date.now() + seconds * 1000, deadline: performance.now() + seconds * 1000, seconds };
        dispatch({ type: 'LIMITED', limit });
      }
      if (!current.signal.aborted) {
        const code = error instanceof ApiError ? error.code : 'UNKNOWN';
        dispatch({ type: 'FAIL', id, code });
        if (code === 'INCOMPLETE' || code === 'NETWORK') void recoverAddress(conversationId);
      }
    } finally {
      if (stream.current === current) stream.current = null;
    }
  }

  const busy = () =>
    state.view !== 'ready' ||
    secondsLeft(state.limit) > 0 ||
    (stream.current !== null && !stream.current.signal.aborted);

  function stop() {
    stream.current?.abort();
    dispatch({ type: 'STOP' });
  }

  return {
    ...state,
    /** Segundos que faltam para o limite liberar; 0 quando dá para perguntar. */
    secondsLeft: waiting,
    responding: state.turns.some((t) => t.status === 'streaming'),
    /** false quando a pergunta não foi enviada (vazia, conversa não aberta, limite ou resposta em andamento). */
    ask(text: string): boolean {
      const question = text.trim();
      if (!question || busy()) return false;
      const id = newId();
      dispatch({ type: 'ASK', id, question });
      void run(id, question);
      return true;
    },
    retry(id: string) {
      const turn = state.turns.find((t) => t.id === id);
      if (!turn || busy()) return;
      dispatch({ type: 'RETRY', id });
      void run(id, turn.question);
    },
    stop,
    isOpen: (id: string) => shown.current === id,
    open(id: string) {
      // Escolher a que já está aberta não interrompe a resposta dela.
      if (id === state.conversationId && state.view !== 'error') return;
      writeConversationUrl(id, 'push');
      void load(id);
    },
    reset(mode: 'push' | 'replace' = 'push') {
      writeConversationUrl(null, mode);
      startNew();
    },
  };
}

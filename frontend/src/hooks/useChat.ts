import { useEffect, useReducer, useRef } from 'react';
import { ApiError } from '../services/api';
import { streamChat } from '../services/chatService';
import type { Turn } from '../types/chat';
import { buildMessages, chatReducer } from './chatReducer';
import { newId } from './newId';

export function useChat() {
  const [state, dispatch] = useReducer(chatReducer, undefined, () => ({ conversationId: newId(), turns: [] as Turn[] }));
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  async function run(id: string, question: string, previous: Turn[]) {
    const current = new AbortController();
    controller.current = current;
    try {
      await streamChat(
        { conversation_id: state.conversationId, messages: buildMessages(previous, question) },
        current.signal,
        (event) => dispatch({ type: 'EVENT', id, event }),
      );
      dispatch({ type: 'DONE', id });
    } catch (error) {
      if (!current.signal.aborted) {
        dispatch({ type: 'FAIL', id, code: error instanceof ApiError ? error.code : 'UNKNOWN' });
      }
    } finally {
      if (controller.current === current) controller.current = null;
    }
  }

  const busy = () => controller.current !== null && !controller.current.signal.aborted;

  return {
    turns: state.turns,
    responding: state.turns.some((t) => t.status === 'streaming'),
    /** false quando a pergunta não foi enviada (vazia ou já há resposta em andamento). */
    ask(text: string): boolean {
      const question = text.trim();
      if (!question || busy()) return false;
      const id = newId();
      dispatch({ type: 'ASK', id, question });
      void run(id, question, state.turns);
      return true;
    },
    retry(id: string) {
      const index = state.turns.findIndex((t) => t.id === id);
      if (index < 0 || busy()) return;
      dispatch({ type: 'RETRY', id });
      void run(id, state.turns[index].question, state.turns.slice(0, index));
    },
    stop() {
      controller.current?.abort();
      dispatch({ type: 'STOP' });
    },
    reset() {
      controller.current?.abort();
      dispatch({ type: 'RESET', conversationId: newId() });
    },
  };
}

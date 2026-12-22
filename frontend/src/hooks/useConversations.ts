import { useCallback, useEffect, useReducer, useRef } from 'react';
import { ApiError } from '../services/api';
import { deleteConversation, listConversations } from '../services/conversationService';
import { conversationsReducer, initialConversations } from './conversationsReducer';

export function useConversations() {
  const [state, dispatch] = useReducer(conversationsReducer, initialConversations);
  const controller = useRef<AbortController | null>(null);

  /** Devolve a lista nova, ou null se falhou ou foi substituída por outro pedido. */
  const refresh = useCallback(async () => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    dispatch({ type: 'FETCH' });
    try {
      const items = await listConversations(current.signal);
      if (current.signal.aborted) return null;
      dispatch({ type: 'LOADED', items });
      return items;
    } catch {
      if (!current.signal.aborted) dispatch({ type: 'FAILED' });
      return null;
    }
  }, []);

  useEffect(() => {
    void refresh();
    return () => controller.current?.abort();
  }, [refresh]);

  /** Rejeita se não apagou. Um 404 quer dizer que já não existe: conta como apagada. */
  async function remove(id: string) {
    try {
      await deleteConversation(id);
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) throw error;
    }
    dispatch({ type: 'REMOVE', id });
    void refresh(); // descarta também uma listagem pedida antes de apagar
  }

  return { ...state, refresh, remove };
}

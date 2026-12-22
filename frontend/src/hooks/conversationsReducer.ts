import type { ConversationSummary } from '../types/conversation';

export type ConversationsState = {
  /** null: nunca carregou. */
  items: ConversationSummary[] | null;
  loading: boolean;
  failed: boolean;
};

export type ConversationsAction =
  | { type: 'FETCH' }
  | { type: 'LOADED'; items: ConversationSummary[] }
  | { type: 'FAILED' }
  | { type: 'REMOVE'; id: string };

export const initialConversations: ConversationsState = { items: null, loading: true, failed: false };

export function conversationsReducer(state: ConversationsState, action: ConversationsAction): ConversationsState {
  switch (action.type) {
    case 'FETCH':
      return { ...state, loading: true, failed: false };
    case 'LOADED':
      return { items: action.items, loading: false, failed: false };
    case 'FAILED':
      // A lista que já estava na tela continua.
      return { ...state, loading: false, failed: true };
    case 'REMOVE':
      return { ...state, items: state.items?.filter((c) => c.id !== action.id) ?? null };
  }
}

import { describe, expect, it } from 'vitest';
import { conversationsReducer, initialConversations, type ConversationsAction } from './conversationsReducer';

const items = ['a', 'b'].map((id) => ({ id, title: id, updated_at: '2026-12-21T23:18:27Z' }));
const run = (...actions: ConversationsAction[]) => actions.reduce(conversationsReducer, initialConversations);

describe('conversationsReducer', () => {
  it('LOADED guarda a lista e FETCH a mantém enquanto atualiza', () => {
    expect(run({ type: 'LOADED', items }, { type: 'FETCH' })).toEqual({ items, loading: true, failed: false });
  });

  it('FAILED não apaga o que já estava carregado', () => {
    expect(run({ type: 'FAILED' })).toEqual({ items: null, loading: false, failed: true });
    expect(run({ type: 'LOADED', items }, { type: 'FAILED' })).toMatchObject({ items, failed: true });
  });

  it('REMOVE tira a conversa da lista', () => {
    expect(run({ type: 'LOADED', items }, { type: 'REMOVE', id: 'a' }).items).toEqual([items[1]]);
    expect(run({ type: 'REMOVE', id: 'a' }).items).toBeNull();
  });
});

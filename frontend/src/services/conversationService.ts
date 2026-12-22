import { send } from './api';
import type { Conversation, ConversationList, ConversationSummary } from '../types/conversation';

const path = (id: string) => `/conversations/${encodeURIComponent(id)}`;

/** GET /conversations */
export async function listConversations(signal?: AbortSignal): Promise<ConversationSummary[]> {
  const res = await send('/conversations', { signal });
  return ((await res.json()) as ConversationList).conversations;
}

/** GET /conversations/{id} */
export async function getConversation(id: string, signal?: AbortSignal): Promise<Conversation> {
  const res = await send(path(id), { signal });
  return (await res.json()) as Conversation;
}

const DELETE_TIMEOUT_MS = 15_000;

/** DELETE /conversations/{id}. O 204 não tem corpo. Sem resposta no prazo, rejeita com AbortError. */
export async function deleteConversation(id: string): Promise<void> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), DELETE_TIMEOUT_MS);
  try {
    await send(path(id), { method: 'DELETE', signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

import { ApiError, send } from './api';
import { readSse } from './sse';
import type { ChatEvent, ChatRequest } from '../types/chat';

type ErrorData = { error?: { code?: string; message?: string } };

/**
 * POST /chat. Resolve no `done`; rejeita com ApiError (códigos do contrato, mais
 * NETWORK e INCOMPLETE) ou com AbortError quando `signal` cancela.
 */
export async function streamChat(body: ChatRequest, signal: AbortSignal, onEvent: (event: ChatEvent) => void): Promise<void> {
  let res: Response;
  try {
    res = await send('/chat', { method: 'POST', body: JSON.stringify(body), signal });
  } catch (error) {
    if (error instanceof ApiError || signal.aborted) throw error;
    throw new ApiError(0, 'NETWORK', 'Não foi possível falar com a API');
  }

  try {
    for await (const { event, data } of readSse(res.body!)) {
      signal.throwIfAborted();
      if (event === 'done') return;
      if (event === 'error') {
        const { error } = JSON.parse(data) as ErrorData;
        throw new ApiError(res.status, error?.code ?? 'LLM_ERROR', error?.message ?? '');
      }
      if (event === 'searching' || event === 'delta' || event === 'sources') {
        onEvent({ event, data: JSON.parse(data) } as ChatEvent);
      }
    }
  } catch (error) {
    if (error instanceof ApiError || signal.aborted) throw error;
    throw new ApiError(res.status, 'INCOMPLETE', 'O stream foi interrompido');
  }
  signal.throwIfAborted();
  throw new ApiError(res.status, 'INCOMPLETE', 'O stream acabou sem done nem error');
}

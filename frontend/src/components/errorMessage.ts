const MESSAGES: Record<string, string> = {
  NETWORK: 'A API está fora do ar ou sem conexão. Confira se o servidor está rodando.',
  SERVICE_UNAVAILABLE: 'A IA não está configurada no servidor. Configure a chave e o modelo no backend.',
  LLM_LIMIT: 'O limite de uso da IA foi atingido. Espere um pouco antes de tentar de novo.',
  CONFLICT: 'Essa pergunta já pertence a outra conversa. Comece uma conversa nova.',
  LLM_ERROR: 'A IA não conseguiu responder.',
  INCOMPLETE: 'A conexão caiu antes de a resposta terminar.',
  RATE_LIMITED: 'Limite de perguntas atingido.',
  RATE_LIMIT_UNAVAILABLE: 'O chat está temporariamente indisponível. Tente de novo daqui a pouco.',
};

export const errorMessage = (code: string | null) => MESSAGES[code ?? ''] ?? 'Algo deu errado ao responder.';

/** "42 s", "12 min", "3 h 12 min". Acima de um minuto, arredonda para cima. */
export function formatWait(seconds: number): string {
  if (seconds <= 60) return `${seconds} s`;
  const total = Math.ceil(seconds / 60);
  const hours = Math.floor(total / 60);
  const minutes = total % 60;
  if (!hours) return `${minutes} min`;
  return minutes ? `${hours} h ${minutes} min` : `${hours} h`;
}

/** `seconds`: quanto falta; 0 se já liberou; null se o servidor não disse. */
export function limitMessage(seconds: number | null): string {
  const next = seconds === null ? 'Tente de novo mais tarde.' : seconds ? `Tente de novo em ${formatWait(seconds)}.` : 'Já pode tentar de novo.';
  return `${MESSAGES.RATE_LIMITED} ${next}`;
}

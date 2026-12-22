const MESSAGES: Record<string, string> = {
  NETWORK: 'A API está fora do ar ou sem conexão. Confira se o servidor está rodando.',
  SERVICE_UNAVAILABLE: 'A IA não está configurada no servidor. Configure a chave e o modelo no backend.',
  LLM_LIMIT: 'O limite de uso da IA foi atingido. Espere um pouco antes de tentar de novo.',
  CONFLICT: 'Essa pergunta já pertence a outra conversa. Comece uma conversa nova.',
  LLM_ERROR: 'A IA não conseguiu responder.',
  INCOMPLETE: 'A conexão caiu antes de a resposta terminar.',
};

export const errorMessage = (code: string | null) => MESSAGES[code ?? ''] ?? 'Algo deu errado ao responder.';

type TurnErrorProps = { code: string | null; onRetry?: () => void };

const MESSAGES: Record<string, string> = {
  NETWORK: 'A API está fora do ar ou sem conexão. Confira se o servidor está rodando.',
  SERVICE_UNAVAILABLE: 'A IA não está configurada no servidor. Configure a chave e o modelo no backend.',
  LLM_LIMIT: 'O limite de uso da IA foi atingido. Espere um pouco antes de tentar de novo.',
  LLM_ERROR: 'A IA não conseguiu responder.',
  INCOMPLETE: 'A conexão caiu antes de a resposta terminar.',
};

export default function TurnError({ code, onRetry }: TurnErrorProps) {
  return (
    // Laranja é só para falhas: a cor da Infecção.
    <div className="mt-3 border-l-2 border-infection pl-4">
      <p className="text-infection">{MESSAGES[code ?? ''] ?? 'Algo deu errado ao responder.'}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-full border border-infection px-4 py-1.5 text-sm hover:bg-infection hover:text-abyss"
        >
          Tentar de novo
        </button>
      )}
    </div>
  );
}

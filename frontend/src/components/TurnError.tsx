import type { Ref } from 'react';
import { errorMessage, limitMessage } from './errorMessage';
import RetryButton from './RetryButton';

type TurnErrorProps = {
  code: string | null;
  onRetry?: () => void;
  /** Quanto falta do limite de perguntas; null se o servidor não disse. */
  secondsLeft: number | null;
  messageRef?: Ref<HTMLParagraphElement>;
};

export default function TurnError({ code, onRetry, secondsLeft, messageRef }: TurnErrorProps) {
  // Falar em espera só faz sentido onde dá para tentar de novo: no último turno.
  const message = code === 'RATE_LIMITED' && onRetry ? limitMessage(secondsLeft) : errorMessage(code);
  return (
    // Laranja é só para falhas: a cor da Infecção.
    <div className="mt-3 border-l-2 border-infection pl-4">
      <p ref={messageRef} className="text-infection">
        {message}
      </p>
      {onRetry && (
        <RetryButton onClick={onRetry} disabled={Boolean(secondsLeft)} className="mt-3 text-sm" />
      )}
    </div>
  );
}

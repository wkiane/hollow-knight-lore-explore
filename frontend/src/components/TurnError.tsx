import { errorMessage } from './errorMessage';
import RetryButton from './RetryButton';

type TurnErrorProps = { code: string | null; onRetry?: () => void };

export default function TurnError({ code, onRetry }: TurnErrorProps) {
  return (
    // Laranja é só para falhas: a cor da Infecção.
    <div className="mt-3 border-l-2 border-infection pl-4">
      <p className="text-infection">{errorMessage(code)}</p>
      {onRetry && (
        <RetryButton onClick={onRetry} className="mt-3 text-sm" />
      )}
    </div>
  );
}

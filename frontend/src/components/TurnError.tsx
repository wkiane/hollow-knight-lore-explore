import { errorMessage } from './errorMessage';

type TurnErrorProps = { code: string | null; onRetry?: () => void };

export default function TurnError({ code, onRetry }: TurnErrorProps) {
  return (
    // Laranja é só para falhas: a cor da Infecção.
    <div className="mt-3 border-l-2 border-infection pl-4">
      <p className="text-infection">{errorMessage(code)}</p>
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

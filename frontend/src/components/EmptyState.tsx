import Lantern from './Lantern';

type EmptyStateProps = { onAsk: (question: string) => void; disabled: boolean };

const SUGGESTIONS = [
  'Quem é o Rei Pálido?',
  'O que é a Infecção?',
  'O que aconteceu com Hallownest?',
  'Para que serve a Alma?',
];

export default function EmptyState({ onAsk, disabled }: EmptyStateProps) {
  return (
    <div className="flex flex-1 flex-col items-center text-center">
      {/* a corrente desce do teto da caverna até a lanterna */}
      <span className="flex-1 border-l border-mist/60" aria-hidden="true" />
      <Lantern />
      <h1 className="mt-4 text-3xl leading-tight tracking-wide text-balance sm:text-5xl">Hollow Knight Lore Explore</h1>
      <p className="mt-3 max-w-md text-lg text-balance text-mist">
        Pergunte sobre a história de Hallownest. As respostas vêm da wiki, com as fontes para conferir.
      </p>
      <ul className="mt-8 grid w-full gap-x-8 sm:grid-cols-2" aria-label="Perguntas sugeridas">
        {SUGGESTIONS.map((question) => (
          <li key={question} className="border-t border-mist/25">
            <button
              type="button"
              onClick={() => onAsk(question)}
              disabled={disabled}
              className="h-full w-full py-3 text-left enabled:hover:text-lumen disabled:text-mist/60"
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
      <span className="min-h-6 flex-1" aria-hidden="true" />
    </div>
  );
}

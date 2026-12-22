import type { Source } from '../types/chat';

type AnswerTextProps = {
  text: string;
  sources: Source[];
  onCite: (number: number) => void;
};

export default function AnswerText({ text, sources, onCite }: AnswerTextProps) {
  const numbers = new Set(sources.map((s) => s.number));
  const paragraphs = text
    .replace(/ ?\[[\d,\s]*$/, '') // marcador ainda chegando
    // "[1, 2]" vira "[1][2]"; número sem fonte some.
    .replace(/( ?)\[(\d+(?:\s*,\s*\d+)*)\]/g, (_, space: string, list: string) => {
      const cited = list.split(',').map(Number).filter((n) => numbers.has(n));
      return cited.length ? space + cited.map((n) => `[${n}]`).join('') : '';
    })
    .split(/\n\s*\n/)
    .filter((p) => p.trim());

  return (
    <div className="space-y-4 text-lg leading-relaxed wrap-anywhere">
      {paragraphs.map((paragraph, i) => (
        <p key={i} className="whitespace-pre-line">
          {/* split com grupo de captura: índices ímpares são os números citados */}
          {paragraph.split(/\[(\d+)\]/).map((part, j) =>
            j % 2 && numbers.has(Number(part)) ? (
              <button
                key={j}
                type="button"
                onClick={() => onCite(Number(part))}
                aria-label={`Ver fonte ${part}`}
                className="relative -top-1.5 mx-0.5 inline-block min-w-6 rounded-full border border-lumen/60 px-1.5 text-xs leading-5 text-lumen tabular-nums hover:bg-lumen hover:text-abyss"
              >
                {part}
              </button>
            ) : (
              part
            ),
          )}
        </p>
      ))}
    </div>
  );
}

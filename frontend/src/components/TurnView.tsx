import type { Ref } from 'react';
import type { Turn } from '../types/chat';
import AnswerText from './AnswerText';
import SourceList from './SourceList';
import TokenUsage from './TokenUsage';
import TurnError from './TurnError';

type TurnViewProps = {
  turn: Turn;
  /** Só o último turno pode ser reenviado. */
  onRetry?: () => void;
  /** Quanto falta do limite de perguntas; null se o servidor não disse. */
  secondsLeft: number | null;
  errorRef?: Ref<HTMLParagraphElement>;
};

export default function TurnView({ turn, onRetry, secondsLeft, errorRef }: TurnViewProps) {
  const streaming = turn.status === 'streaming';

  function showSource(number: number) {
    const details = document.getElementById(`source-${turn.id}-${number}`) as HTMLDetailsElement;
    details.open = true;
    details.querySelector('summary')!.focus({ preventScroll: true });
    details.closest('li')!.scrollIntoView?.({ block: 'center' });
  }

  return (
    <li>
      <h2 className="border-l-2 border-lumen pl-4 text-xl leading-snug whitespace-pre-wrap text-lumen italic wrap-anywhere">
        <span className="sr-only">Você perguntou: </span>
        {turn.question}
      </h2>

      <div className="mt-5" aria-busy={streaming}>
        <AnswerText text={turn.answer} sources={turn.sources} onCite={showSource} />
        {turn.usage && <TokenUsage usage={turn.usage} />}

        {streaming && (
          <p className="mt-3 flex items-center gap-3 text-mist">
            <span className="lumafly" aria-hidden="true" />
            {turn.searching ? (
              <span>
                Buscando na wiki: <span lang="en">{turn.searching}</span>
              </span>
            ) : (
              !turn.answer && <span>Pensando…</span>
            )}
          </p>
        )}

        {turn.status === 'stopped' && (
          <p className="mt-3 text-mist">
            Resposta interrompida.{' '}
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                disabled={Boolean(secondsLeft)}
                className="text-lumen underline underline-offset-4 disabled:text-mist/60 disabled:no-underline"
              >
                Tentar de novo
              </button>
            )}
          </p>
        )}

        {turn.status === 'error' && <TurnError code={turn.errorCode} onRetry={onRetry} secondsLeft={secondsLeft} messageRef={errorRef} />}
      </div>

      {turn.license && turn.sources.length > 0 && (
        <SourceList turnId={turn.id} sources={turn.sources} license={turn.license} />
      )}
    </li>
  );
}

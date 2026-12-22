import { useCallback, useRef } from 'react';
import Composer from '../components/Composer';
import { errorMessage } from '../components/errorMessage';
import EmptyState from '../components/EmptyState';
import TurnView from '../components/TurnView';
import { useChat } from '../hooks/useChat';
import { useStickToBottom } from '../hooks/useStickToBottom';
import type { Turn } from '../types/chat';

function announcement(turn: Turn | undefined): string {
  if (!turn) return '';
  if (turn.status === 'done') return 'Resposta pronta.';
  if (turn.status === 'stopped') return 'Resposta interrompida.';
  if (turn.status === 'error') return `A resposta falhou. ${errorMessage(turn.errorCode)}`;
  return turn.searching ? `Buscando na wiki: ${turn.searching}` : 'Respondendo.';
}

export default function ChatPage() {
  const chat = useChat();
  const input = useRef<HTMLTextAreaElement>(null);
  const last = chat.turns.at(-1);
  // Fontes e `done` ficam de fora: a tela não pula para o fim da lista de fontes.
  const { ref: scroller, onScroll, follow } = useStickToBottom(
    last ? `${chat.turns.length}|${last.answer.length}|${last.searching}|${last.status === 'error'}` : null,
  );

  // Em toque, focar o campo abriria o teclado por cima da resposta.
  const focusInput = useCallback(() => {
    if (window.matchMedia?.('(pointer: coarse)').matches) return;
    input.current?.focus();
  }, []);

  const ask = (question: string) => {
    follow();
    const sent = chat.ask(question);
    if (sent) focusInput();
    return sent;
  };

  return (
    <div className="cavern flex h-dvh flex-col font-serif text-pale">
      {chat.turns.length > 0 && (
        <header className="border-b border-mist/20">
          <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-5 py-3">
            <h1 className="text-[0.95rem] leading-tight sm:text-lg sm:tracking-wide">Hollow Knight Lore Explore</h1>
            <button
              type="button"
              onClick={() => {
                chat.reset();
                follow();
                focusInput();
              }}
              className="shrink-0 rounded-full border border-mist/50 px-3 py-1.5 text-sm sm:px-4 hover:border-lumen hover:text-lumen"
            >
              Nova conversa
            </button>
          </div>
        </header>
      )}

      <main ref={scroller} onScroll={onScroll} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full max-w-2xl flex-col px-5">
          {chat.turns.length === 0 ? (
            <EmptyState onAsk={ask} />
          ) : (
            <ol className="space-y-12 py-8" aria-label="Conversa">
              {chat.turns.map((turn) => (
                <TurnView
                  key={turn.id}
                  turn={turn}
                  onRetry={
                    turn === last
                      ? () => {
                          follow();
                          chat.retry(turn.id);
                          focusInput();
                        }
                      : undefined
                  }
                />
              ))}
            </ol>
          )}
        </div>
      </main>

      <Composer
        inputRef={input}
        responding={chat.responding}
        onSend={ask}
        onStopFocusLost={focusInput}
        onStop={() => {
          chat.stop();
          focusInput();
        }}
      />

      <p role="status" className="sr-only">
        {announcement(last)}
      </p>
    </div>
  );
}

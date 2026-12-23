import { useCallback, useRef, useState, type KeyboardEvent, type RefObject } from 'react';

type ComposerProps = {
  inputRef: RefObject<HTMLTextAreaElement | null>;
  responding: boolean;
  /** A conversa ainda não está aberta: dá para escrever, não para enviar. */
  blocked: boolean;
  /** Limite de perguntas em vigor: não envia. */
  limited: boolean;
  /** Aviso do limite quando o turno que o mostraria não está visível. */
  notice: string | null;
  /** Devolve false se não enviou, para o texto continuar no campo. */
  onSend: (question: string) => boolean;
  onStop: () => void;
  /** "Parar" sumiu da tela enquanto tinha o foco. */
  onStopFocusLost: () => void;
};

const MAX = 1000;
const DOUBLE_CLICK_MS = 500;

export default function Composer({ inputRef, responding, blocked, limited, notice, onSend, onStop, onStopFocusLost }: ComposerProps) {
  const [text, setText] = useState('');
  const sentByButtonAt = useRef(-Infinity);

  // A limpeza do ref roda antes de o botão sair do DOM, com o foco ainda nele.
  const stopRef = useCallback(
    (button: HTMLButtonElement) => () => {
      if (document.activeElement === button) onStopFocusLost();
    },
    [onStopFocusLost],
  );

  const send = () => {
    if (onSend(text)) setText('');
  };

  function onKeyDown(event: KeyboardEvent) {
    // keyCode 229: Safari confirma a composição IME já com isComposing false.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    send();
  }

  return (
    <form
      className="mx-auto w-full max-w-2xl shrink-0 px-5 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
      onSubmit={(event) => {
        event.preventDefault();
        sentByButtonAt.current = event.timeStamp;
        send();
      }}
    >
      <label htmlFor="question" className="sr-only">
        Sua pergunta sobre a lore
      </label>
      {notice && (
        <p id="limit-notice" className="mb-2 px-3 text-sm text-balance text-infection">
          {notice}
        </p>
      )}
      <div className="flex items-end gap-2 rounded-3xl border border-mist/50 bg-abyss p-2 focus-within:border-lumen">
        <textarea
          id="question"
          ref={inputRef}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          maxLength={MAX}
          aria-describedby={notice ? 'limit-notice' : undefined}
          rows={1}
          placeholder="Sua pergunta"
          className="field-sizing-content max-h-40 min-w-0 flex-1 resize-none bg-transparent px-3 py-2 text-lg leading-snug outline-none placeholder:text-mist"
        />
        {responding ? (
          <button
            key="stop"
            ref={stopRef}
            type="button"
            onClick={(event) => {
              // "Parar" aparece no lugar de "Perguntar": o segundo clique de um duplo clique não interrompe.
              // detail é 0 quando vem do teclado.
              if (event.detail > 0 && event.timeStamp - sentByButtonAt.current < DOUBLE_CLICK_MS) return;
              onStop();
            }}
            className="shrink-0 rounded-full border border-lumen px-4 py-2 text-lumen"
          >
            Parar
          </button>
        ) : (
          <button
            key="send"
            type="submit"
            disabled={blocked || limited || !text.trim()}
            className="shrink-0 rounded-full bg-pale px-4 py-2 text-abyss hover:bg-lumen disabled:bg-stone disabled:text-mist"
          >
            Perguntar
          </button>
        )}
      </div>
      <p className="mt-2 flex justify-between gap-3 text-xs text-mist">
        <span>Projeto de fã, sem vínculo com a Team Cherry.</span>
        {text.length > MAX * 0.8 && (
          <span className="shrink-0 tabular-nums">
            {text.length}/{MAX}
          </span>
        )}
      </p>
    </form>
  );
}

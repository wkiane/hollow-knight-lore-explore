import { useState, type KeyboardEvent, type RefObject } from 'react';

type ComposerProps = {
  inputRef: RefObject<HTMLTextAreaElement | null>;
  responding: boolean;
  /** Devolve false se não enviou, para o texto continuar no campo. */
  onSend: (question: string) => boolean;
  onStop: () => void;
};

const MAX = 1000;

export default function Composer({ inputRef, responding, onSend, onStop }: ComposerProps) {
  const [text, setText] = useState('');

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
      className="mx-auto w-full max-w-2xl px-5 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <label htmlFor="question" className="sr-only">
        Sua pergunta sobre a lore
      </label>
      <div className="flex items-end gap-2 rounded-3xl border border-mist/50 bg-abyss p-2 focus-within:border-lumen">
        <textarea
          id="question"
          ref={inputRef}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          maxLength={MAX}
          rows={1}
          placeholder="Sua pergunta"
          className="field-sizing-content max-h-40 min-w-0 flex-1 resize-none bg-transparent px-3 py-2 text-lg leading-snug outline-none placeholder:text-mist"
        />
        {responding ? (
          <button key="stop" type="button" onClick={onStop} className="shrink-0 rounded-full border border-lumen px-4 py-2 text-lumen">
            Parar
          </button>
        ) : (
          <button
            key="send"
            type="submit"
            disabled={!text.trim()}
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

import { useId, type ReactNode } from 'react';

type ConversationPanelProps = {
  onNew: () => void;
  /** Só na versão de celular, que abre por cima do chat. */
  onClose?: () => void;
  children: ReactNode;
};

export default function ConversationPanel({ onNew, onClose, children }: ConversationPanelProps) {
  const titleId = useId(); // o painel existe duas vezes: lateral e celular
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-2 px-4 py-3">
        <button
          type="button"
          onClick={onNew}
          data-new-conversation
          className="flex-1 rounded-full border border-mist/50 px-4 py-1.5 hover:border-lumen hover:text-lumen"
        >
          Nova conversa
        </button>
        {onClose && (
          <button type="button" onClick={onClose} className="rounded-full px-3 py-1.5 text-mist hover:text-pale">
            Fechar
          </button>
        )}
      </div>
      <nav aria-labelledby={titleId} className="min-h-0 flex-1 overflow-y-auto pb-4">
        <h2 id={titleId} className="px-4 pt-1 pb-2 text-sm text-mist">
          Conversas
        </h2>
        {children}
      </nav>
    </div>
  );
}

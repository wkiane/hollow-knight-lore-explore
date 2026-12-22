import { useState } from 'react';

type DeleteConfirmProps = {
  title: string;
  onCancel: () => void;
  /** Rejeita se não apagou. */
  onConfirm: () => Promise<void>;
};

export default function DeleteConfirm({ title, onCancel, onConfirm }: DeleteConfirmProps) {
  const [status, setStatus] = useState<'idle' | 'deleting' | 'failed'>('idle');

  async function confirm() {
    if (status === 'deleting') return;
    setStatus('deleting');
    try {
      await onConfirm();
    } catch {
      setStatus('failed');
    }
  }

  return (
    <div className="p-6">
      <h2 className="text-xl">Apagar esta conversa?</h2>
      <p className="mt-3 line-clamp-3 border-l-2 border-lumen pl-3 text-lumen italic wrap-anywhere">{title}</p>
      <p className="mt-3 text-mist">As perguntas e respostas serão apagadas. Não tem volta.</p>
      {status === 'failed' && (
        <p role="alert" className="mt-3 text-infection">
          Não deu para apagar. Tente de novo.
        </p>
      )}
      {/* "Cancelar" vem primeiro: é quem recebe o foco quando o diálogo abre */}
      <div className="mt-5 flex justify-end gap-3">
        <button type="button" onClick={onCancel} className="rounded-full border border-mist/50 px-4 py-2 hover:border-lumen">
          Cancelar
        </button>
        <button
          type="button"
          onClick={() => void confirm()}
          aria-disabled={status === 'deleting'}
          className="rounded-full bg-pale px-4 py-2 text-abyss hover:bg-lumen aria-disabled:bg-stone aria-disabled:text-mist"
        >
          {status === 'deleting' ? 'Apagando…' : 'Apagar'}
        </button>
      </div>
    </div>
  );
}

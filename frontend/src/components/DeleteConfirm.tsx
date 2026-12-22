type DeleteConfirmProps = {
  title: string;
  status: 'idle' | 'pending' | 'failed';
  onCancel: () => void;
  onConfirm: () => void;
};

export default function DeleteConfirm({ title, status, onCancel, onConfirm }: DeleteConfirmProps) {
  const pending = status === 'pending';
  return (
    <div className="p-6">
      <h2 className="text-xl">Apagar esta conversa?</h2>
      <p className="mt-3 line-clamp-3 border-l-2 border-lumen pl-3 text-lumen italic wrap-anywhere">{title}</p>
      <p className="mt-3 text-mist">As perguntas e respostas serão apagadas. Não tem volta.</p>
      {status === 'failed' && (
        <p role="alert" className="mt-3 text-infection">
          Não deu para confirmar a exclusão. Tente de novo.
        </p>
      )}
      {/* "Cancelar" vem primeiro: é quem recebe o foco quando o diálogo abre */}
      <div className="mt-5 flex justify-end gap-3">
        <button
          type="button"
          onClick={() => !pending && onCancel()}
          aria-disabled={pending}
          className="rounded-full border border-mist/50 px-4 py-2 hover:border-lumen aria-disabled:border-mist/20 aria-disabled:text-mist"
        >
          Cancelar
        </button>
        <button
          type="button"
          onClick={onConfirm}
          aria-disabled={pending}
          className="rounded-full bg-pale px-4 py-2 text-abyss hover:bg-lumen aria-disabled:bg-stone aria-disabled:text-mist"
        >
          {pending ? 'Apagando…' : status === 'failed' ? 'Tentar de novo' : 'Apagar'}
        </button>
      </div>
    </div>
  );
}

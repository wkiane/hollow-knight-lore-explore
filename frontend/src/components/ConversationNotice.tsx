import RetryButton from './RetryButton';

type ConversationNoticeProps = {
  view: 'loading' | 'error' | 'notFound';
  onRetry: () => void;
  onNew: () => void;
};

export default function ConversationNotice({ view, onRetry, onNew }: ConversationNoticeProps) {
  if (view === 'loading') {
    return (
      <p className="m-auto flex items-center gap-3 py-8 text-mist">
        <span className="lumafly" aria-hidden="true" />
        Abrindo a conversa…
      </p>
    );
  }
  const failed = view === 'error';
  return (
    <div className="m-auto max-w-md py-8 text-center">
      <h2 className={`text-2xl text-balance ${failed ? 'text-infection' : ''}`}>
        {failed ? 'Não foi possível abrir a conversa' : 'Conversa não encontrada'}
      </h2>
      <p className="mt-3 text-balance text-mist">
        {failed ? 'Confira sua conexão e o servidor.' : 'Ela pode ter sido apagada, ou o endereço está errado.'}
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        {failed && <RetryButton onClick={onRetry} />}
        <button type="button" onClick={onNew} className="rounded-full border border-mist/50 px-4 py-2 hover:border-lumen hover:text-lumen">
          Começar conversa nova
        </button>
      </div>
    </div>
  );
}

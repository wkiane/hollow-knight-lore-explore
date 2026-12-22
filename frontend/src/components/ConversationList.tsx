import type { ConversationSummary } from '../types/conversation';
import ConversationItem from './ConversationItem';
import RetryButton from './RetryButton';

type ConversationListProps = {
  items: ConversationSummary[] | null;
  loading: boolean;
  failed: boolean;
  currentId: string;
  onSelect: (id: string) => void;
  onDelete: (conversation: ConversationSummary) => void;
  onRetry: () => void;
};

export default function ConversationList(props: ConversationListProps) {
  const { items, loading, failed, currentId, onSelect, onDelete, onRetry } = props;
  return (
    <>
      {failed && (
        <div className="mx-4 mb-3 border-l-2 border-infection pl-3">
          <p role="alert" className="text-infection">
            Não deu para carregar as conversas.
          </p>
          <RetryButton onClick={onRetry} className="mt-2 text-sm" />
        </div>
      )}
      {!items && loading && (
        <p className="flex items-center gap-3 px-4 text-mist">
          <span className="lumafly" aria-hidden="true" />
          Carregando conversas…
        </p>
      )}
      {items?.length === 0 && (
        <p className="px-4 text-mist">Nenhuma conversa salva ainda. Ela aparece aqui depois da primeira resposta.</p>
      )}
      {items && items.length > 0 && (
        <ul aria-label="Conversas salvas">
          {items.map((conversation) => (
            <ConversationItem
              key={conversation.id}
              conversation={conversation}
              current={conversation.id === currentId}
              onSelect={() => onSelect(conversation.id)}
              onDelete={() => onDelete(conversation)}
            />
          ))}
        </ul>
      )}
    </>
  );
}

import type { ConversationSummary } from '../types/conversation';
import { friendlyDate } from './friendlyDate';

type ConversationItemProps = {
  conversation: ConversationSummary;
  current: boolean;
  onSelect: () => void;
  onDelete: () => void;
};

export default function ConversationItem({ conversation, current, onSelect, onDelete }: ConversationItemProps) {
  return (
    <li className={`flex items-start border-l-2 ${current ? 'border-lumen bg-stone' : 'border-transparent hover:bg-stone/50'}`}>
      <button
        type="button"
        onClick={onSelect}
        aria-current={current ? 'page' : undefined}
        className="min-w-0 flex-1 py-2.5 pr-1 pl-3 text-left -outline-offset-2"
      >
        <span className={`line-clamp-2 leading-snug wrap-anywhere ${current ? 'text-lumen' : ''}`}>{conversation.title}</span>
        <span className="mt-0.5 block text-sm text-mist">{friendlyDate(conversation.updated_at)}</span>
      </button>
      <button
        type="button"
        onClick={onDelete}
        aria-label={`Apagar a conversa "${conversation.title}"`}
        title="Apagar"
        className="m-1 grid size-10 shrink-0 place-items-center rounded-full text-mist -outline-offset-2 hover:bg-abyss hover:text-pale"
      >
        <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.3" aria-hidden="true">
          <path d="M2.5 4h11M6 4V2.5h4V4M4 4l.7 9.5h6.6L12 4M6.5 6.5v4.5M9.5 6.5v4.5" />
        </svg>
      </button>
    </li>
  );
}

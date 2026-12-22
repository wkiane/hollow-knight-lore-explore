import type { License, Source, Usage } from './chat';

export type ConversationSummary = { id: string; title: string; updated_at: string };

export type ConversationList = { conversations: ConversationSummary[] };

export type SavedTurn = { id: string; question: string; answer: string; sources: Source[]; usage: Usage | null };

export type Conversation = ConversationSummary & { license: License; turns: SavedTurn[] };

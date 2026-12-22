export type License = { name: string; url: string };

export type Source = {
  number: number;
  id: number;
  page: string;
  section: string;
  text: string;
  url: string;
  revision_id: number;
};

export type ChatMessage = { role: 'user' | 'assistant'; content: string };

export type ChatRequest = { conversation_id: string; messages: ChatMessage[] };

/** Eventos de conteúdo. `done` e `error` viram resolve/reject do service. */
export type ChatEvent =
  | { event: 'searching'; data: { query: string } }
  | { event: 'delta'; data: { text: string } }
  | { event: 'sources'; data: { license: License; sources: Source[] } };

export type Turn = {
  id: string;
  question: string;
  answer: string;
  searching: string | null;
  license: License | null;
  sources: Source[];
  status: 'streaming' | 'done' | 'stopped' | 'error';
  errorCode: string | null;
};

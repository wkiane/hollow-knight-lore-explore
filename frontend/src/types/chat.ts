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

/** Tokens gastos numa resposta. O total é a soma, feita aqui no cliente. */
export type Usage = { input_tokens: number; output_tokens: number };

export type ChatRequest = { conversation_id: string; turn_id: string; question: string };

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
  /** Só respostas prontas têm; null quando o consumo não é conhecido. */
  usage: Usage | null;
};

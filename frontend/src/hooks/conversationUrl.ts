/** Conversa aberta no endereço: `/?c=<uuid>`. */
export const conversationInUrl = () => new URLSearchParams(window.location.search).get('c')?.toLowerCase() ?? null;

export function writeConversationUrl(id: string | null, mode: 'push' | 'replace') {
  if (conversationInUrl() === id) return;
  const url = id === null ? window.location.pathname : `${window.location.pathname}?c=${encodeURIComponent(id)}`;
  window.history[mode === 'push' ? 'pushState' : 'replaceState'](null, '', url);
}

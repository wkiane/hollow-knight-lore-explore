const time = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' });
const day = new Intl.DateTimeFormat('pt-BR', { day: 'numeric', month: 'long' });
const full = new Intl.DateTimeFormat('pt-BR', { day: 'numeric', month: 'long', year: 'numeric' });

/** "Hoje, 14:32", "Ontem, 09:10", "3 de dezembro" ou com o ano, no fuso de quem vê. */
export function friendlyDate(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  if (date.toDateString() === now.toDateString()) return `Hoje, ${time.format(date)}`;
  if (date.toDateString() === yesterday.toDateString()) return `Ontem, ${time.format(date)}`;
  return (date.getFullYear() === now.getFullYear() ? day : full).format(date);
}

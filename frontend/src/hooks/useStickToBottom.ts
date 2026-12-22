import { useLayoutEffect, useRef } from 'react';

/**
 * Acompanha o fim quando `signal` muda, a não ser que a pessoa tenha rolado para cima.
 * `null` (sem conversa) volta ao topo; trocar de `conversation` volta a acompanhar o fim.
 */
export function useStickToBottom(conversation: string, signal: string | null) {
  const ref = useRef<HTMLElement>(null);
  const stick = useRef(true);
  const shown = useRef(conversation);

  useLayoutEffect(() => {
    const el = ref.current!;
    if (shown.current !== conversation) {
      shown.current = conversation;
      stick.current = true;
    }
    if (signal === null) {
      el.scrollTop = 0;
      stick.current = true;
    } else if (stick.current) el.scrollTop = el.scrollHeight;
  }, [conversation, signal]);

  return {
    ref,
    onScroll() {
      const el = ref.current!;
      stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 32;
    },
    follow() {
      stick.current = true;
    },
  };
}

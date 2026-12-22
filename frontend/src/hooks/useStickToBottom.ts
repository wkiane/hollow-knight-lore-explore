import { useLayoutEffect, useRef } from 'react';

/**
 * Acompanha o fim quando `signal` muda, a não ser que a pessoa tenha rolado para cima.
 * `null` (sem conversa) volta ao topo.
 */
export function useStickToBottom(signal: string | null) {
  const ref = useRef<HTMLElement>(null);
  const stick = useRef(true);

  useLayoutEffect(() => {
    const el = ref.current!;
    if (signal === null) {
      el.scrollTop = 0;
      stick.current = true;
    } else if (stick.current) el.scrollTop = el.scrollHeight;
  }, [signal]);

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

import { useLayoutEffect, useRef } from 'react';

/** Acompanha o fim quando `signal` muda, a não ser que a pessoa tenha rolado para cima. */
export function useStickToBottom(signal: string) {
  const ref = useRef<HTMLElement>(null);
  const stick = useRef(true);

  useLayoutEffect(() => {
    const el = ref.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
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

import { useCallback, useSyncExternalStore } from 'react';
import type { Limit } from './chatReducer';

/**
 * Segundos até liberar, 0 se já dá para perguntar. Vale o menor prazo: o relógio do sistema pode voltar,
 * e o monotônico pode parar com o aparelho suspenso.
 */
export function secondsLeft(limit: Limit | null) {
  if (!limit) return 0;
  return Math.max(0, Math.ceil(Math.min(limit.until - Date.now(), limit.deadline - performance.now()) / 1000));
}

export function useSecondsLeft(limit: Limit | null) {
  const subscribe = useCallback(
    (onChange: () => void) => {
      if (!secondsLeft(limit)) return () => {};
      const timer = setInterval(() => {
        onChange();
        if (!secondsLeft(limit)) clearInterval(timer);
      }, 250);
      return () => clearInterval(timer);
    },
    [limit],
  );
  return useSyncExternalStore(subscribe, () => secondsLeft(limit));
}

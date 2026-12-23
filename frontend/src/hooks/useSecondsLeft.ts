import { useSyncExternalStore } from 'react';

const subscribe = (onChange: () => void) => {
  const timer = setInterval(onChange, 250);
  return () => clearInterval(timer);
};

/** Segundos até `until` (ms), 0 se já passou. Calcula pelo horário: aba em segundo plano não atrasa. */
export function useSecondsLeft(until: number) {
  return useSyncExternalStore(subscribe, () => Math.max(0, Math.ceil((until - Date.now()) / 1000)));
}

import { useCallback, useState, type RefObject } from 'react';

/** `ref` vai no elemento a observar; `offScreen` diz se ele saiu da área visível de `root`. */
export function useOffScreen(root: RefObject<HTMLElement | null>) {
  const [offScreen, setOffScreen] = useState(false);
  const ref = useCallback(
    (element: HTMLElement | null) => {
      if (!element || typeof IntersectionObserver === 'undefined') return;
      const observer = new IntersectionObserver(([entry]) => setOffScreen(!entry.isIntersecting), { root: root.current });
      observer.observe(element);
      return () => {
        observer.disconnect();
        setOffScreen(false);
      };
    },
    [root],
  );
  return { ref, offScreen };
}

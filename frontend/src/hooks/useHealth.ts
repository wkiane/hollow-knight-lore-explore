import { useCallback, useEffect, useState } from 'react';
import { healthService } from '../services/healthService';
import type { HealthResult } from '../types/health';

export function useHealth() {
  const [result, setResult] = useState<HealthResult | null>(null);
  const [loading, setLoading] = useState(true);

  const check = useCallback(async () => {
    setLoading(true);
    setResult(await healthService.get());
    setLoading(false);
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void check();
  }, [check]);

  return { result, loading, check };
}

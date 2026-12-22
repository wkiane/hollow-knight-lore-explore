import { BASE_URL } from './api';
import type { HealthResponse, HealthResult } from '../types/health';

/**
 * GET /health. O 503 tem corpo válido (mesmo formato do 200), por isso
 * não passa pelo tratamento de erro padrão do request().
 */
export async function getHealth(): Promise<HealthResult> {
  let res: Response;
  try {
    res = await fetch(`${BASE_URL}/health`);
  } catch {
    return { state: 'unreachable' };
  }
  if (res.status === 200 || res.status === 503) {
    try {
      const body = (await res.json()) as HealthResponse;
      return { state: body.status, checks: body.checks };
    } catch {
      return { state: 'unreachable' };
    }
  }
  return { state: 'unreachable' };
}

export const healthService = { get: getHealth };

export type CheckStatus = 'ok' | 'down';

export type HealthChecks = {
  database: CheckStatus;
  redis: CheckStatus;
};

export type HealthResponse = {
  status: 'ok' | 'degraded';
  checks: HealthChecks;
};

/** Resultado para a UI: inclui "unreachable" quando a requisição falha por rede. */
export type HealthResult =
  | { state: 'ok' | 'degraded'; checks: HealthChecks }
  | { state: 'unreachable' };

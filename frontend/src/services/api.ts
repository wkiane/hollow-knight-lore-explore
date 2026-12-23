const BASE_URL: string = import.meta.env.VITE_API_URL ?? 'http://localhost:3100/api';

export class ApiError extends Error {
  status: number;
  code: string;
  /** Segundos do header Retry-After; null se ausente, inválido ou acima de 1 dia. */
  retryAfter: number | null;

  constructor(status: number, code: string, message: string, retryAfter: number | null = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

/** O contrato limita a espera a 1 dia; mais que isso não é confiável. */
const MAX_RETRY_AFTER = 86_400;

type ErrorBody = { error?: { code?: string; message?: string } };

/** Cliente base. Lança ApiError para respostas não-ok; erros de rede propagam como TypeError. */
export async function send(path: string, init?: RequestInit): Promise<Response> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ErrorBody | null;
    const wait = res.headers.get('Retry-After') ?? '';
    throw new ApiError(
      res.status,
      body?.error?.code ?? 'UNKNOWN',
      body?.error?.message ?? res.statusText,
      /^\d+$/.test(wait) && Number(wait) > 0 && Number(wait) <= MAX_RETRY_AFTER ? Number(wait) : null,
    );
  }
  return res;
}

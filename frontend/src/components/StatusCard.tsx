import type { HealthResult } from '../types/health';
import CheckRow from './CheckRow';

type StatusCardProps = {
  result: HealthResult | null;
  loading: boolean;
  onRetry: () => void;
};

const VIEW = {
  ok: { title: 'API no ar', hint: 'Banco de dados e Redis estão respondendo.', band: 'bg-ok' },
  degraded: { title: 'API degradada', hint: 'A API responde, mas uma dependência falhou.', band: 'bg-warn' },
  unreachable: {
    title: 'API fora do ar',
    hint: 'Não foi possível falar com a API. Confira se o servidor está rodando.',
    band: 'bg-down',
  },
} as const;

export default function StatusCard({ result, loading, onRetry }: StatusCardProps) {
  const view = result ? VIEW[result.state] : null;

  return (
    <section aria-labelledby="status-title" className="w-full max-w-md overflow-hidden bg-white shadow-sm ring-1 ring-ink/15">
      <div className={`h-3 transition-colors ${loading || !view ? 'bg-ink/20' : view.band}`} />
      <div className="p-6 sm:p-8">
        <h1 id="status-title" className="text-4xl font-bold tracking-tight">
          {loading || !view ? 'Verificando…' : view.title}
        </h1>
        <p role="status" aria-live="polite" className="mt-2 text-ink/70">
          {loading ? 'Consultando a API.' : view?.hint}
        </p>

        {!loading && result && result.state !== 'unreachable' && (
          <ul className="mt-6 divide-y divide-ink/10 border-y border-ink/10" aria-label="Dependências">
            <CheckRow label="Banco de dados" status={result.checks.database} />
            <CheckRow label="Redis" status={result.checks.redis} />
          </ul>
        )}

        <button
          type="button"
          onClick={onRetry}
          disabled={loading}
          className="mt-6 bg-ink px-4 py-2 font-medium text-white hover:bg-ink/85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-50"
        >
          Verificar de novo
        </button>
      </div>
    </section>
  );
}

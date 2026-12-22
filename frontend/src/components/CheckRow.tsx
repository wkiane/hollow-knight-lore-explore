import type { CheckStatus } from '../types/health';

type CheckRowProps = {
  label: string;
  status: CheckStatus;
};

export default function CheckRow({ label, status }: CheckRowProps) {
  const ok = status === 'ok';
  return (
    <li className="flex items-center justify-between py-3">
      <span className="font-medium">{label}</span>
      <span className={`flex items-center gap-2 text-sm font-semibold ${ok ? 'text-ok' : 'text-down'}`}>
        <span aria-hidden="true" className={`size-2.5 ${ok ? 'rounded-full bg-ok' : 'rotate-45 bg-down'}`} />
        {ok ? 'Funcionando' : 'Fora do ar'}
      </span>
    </li>
  );
}

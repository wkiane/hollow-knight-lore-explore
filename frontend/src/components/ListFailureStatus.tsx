import { useState } from 'react';

type ListFailureStatusProps = { failed: boolean };

/** Anuncia a falha da lista quando ela acontece. A que já existia ao montar (gaveta reaberta) fica calada. */
export default function ListFailureStatus({ failed }: ListFailureStatusProps) {
  const [old, setOld] = useState(failed);
  if (old && !failed) setOld(false);
  return (
    <p role="status" className="sr-only">
      {failed && !old ? 'Não deu para carregar as conversas.' : ''}
    </p>
  );
}

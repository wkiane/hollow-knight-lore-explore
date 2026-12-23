import { useState } from 'react';

type LimitStatusProps = {
  limited: boolean;
  /** O turno limitado está na tela: o status da conversa já anuncia a espera e a liberação. */
  announcedByTurn: boolean;
};

/** Anuncia o bloqueio e a liberação, uma vez cada e sem contagem, em outra conversa ou numa nova. */
export default function LimitStatus({ limited, announcedByTurn }: LimitStatusProps) {
  const [wasLimited, setWasLimited] = useState(false);
  if (limited && !wasLimited) setWasLimited(true);
  if (!limited && wasLimited && announcedByTurn) setWasLimited(false);

  let text = '';
  if (!announcedByTurn && limited) text = 'Limite de perguntas atingido. Espere para perguntar de novo.';
  else if (!announcedByTurn && wasLimited) text = 'Já dá para perguntar de novo.';
  return (
    <p role="status" className="sr-only">
      {text}
    </p>
  );
}

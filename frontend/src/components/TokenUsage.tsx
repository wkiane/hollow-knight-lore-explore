import type { Usage } from '../types/chat';

type TokenUsageProps = { usage: Usage };

const format = new Intl.NumberFormat('pt-BR');

export default function TokenUsage({ usage: { input_tokens, output_tokens } }: TokenUsageProps) {
  // Cada parte não quebra: a linha só quebra entre elas, sem separar número de rótulo.
  return (
    <p className="mt-3 text-sm text-mist tabular-nums">
      <span className="whitespace-nowrap">{format.format(input_tokens + output_tokens)} tokens ·</span>{' '}
      <span className="whitespace-nowrap">{format.format(input_tokens)} de entrada ·</span>{' '}
      <span className="whitespace-nowrap">{format.format(output_tokens)} de saída</span>
    </p>
  );
}

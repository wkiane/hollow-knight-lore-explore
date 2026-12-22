import { describe, expect, it } from 'vitest';
import { readSse, type SseMessage } from './sse';

const streamOf = (chunks: Uint8Array[]) =>
  new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach((c) => controller.enqueue(c));
      controller.close();
    },
  });

async function collect(chunks: Uint8Array[]) {
  const messages: SseMessage[] = [];
  for await (const message of readSse(streamOf(chunks))) messages.push(message);
  return messages;
}

const bytes = new TextEncoder().encode(
  'event: delta\ndata: {"text":"Pálido ✦ 🪲"}\n\n: ping\n\nevent: done\r\ndata: {}\r\n\r\n',
);
const expected = [
  { event: 'delta', data: '{"text":"Pálido ✦ 🪲"}' },
  { event: 'done', data: '{}' },
];

describe('readSse', () => {
  it('aceita o corte em qualquer byte, inclusive no meio de um caractere', async () => {
    for (let i = 0; i <= bytes.length; i++) {
      expect(await collect([bytes.slice(0, i), bytes.slice(i)])).toEqual(expected);
    }
  });

  it('aceita um byte por pedaço', async () => {
    expect(await collect([...bytes].map((b) => Uint8Array.of(b)))).toEqual(expected);
  });

  it('ignora o ": ping" do servidor, inclusive entre dois eventos', async () => {
    const text = ': ping\n\nevent: delta\ndata: a\n\n: ping\n\n: ping\n\nevent: done\ndata: {}\n\n: ping\n\n';
    expect(await collect([new TextEncoder().encode(text)])).toEqual([
      { event: 'delta', data: 'a' },
      { event: 'done', data: '{}' },
    ]);
  });

  it('descarta bloco incompleto no fim', async () => {
    expect(await collect([new TextEncoder().encode('event: done\ndata: {}\n')])).toEqual([]);
  });
});

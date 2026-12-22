export const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

export const sseResponse = (...events: string[]) =>
  new Response(events.join(''), { status: 200, headers: { 'Content-Type': 'text/event-stream' } });

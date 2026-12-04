export type Doc = { id: number; name: string; pages: number };
export type Conv = { id: number; title: string };
export type QuizData = { id: number; tema: string; preguntas: { pregunta: string; opciones: string[] }[] };
export type Tool = { id: string; name: string; arguments: string; result?: any };
export type Msg = { role: 'user' | 'assistant'; content: string; tools: Tool[]; error?: string };
export type Usage = { context: number; limit: number; generated: number; tps: number };
export type Options = { model: string; system: string; temperature: number; top_p: number; max_tokens: number };

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try { r = await fetch('/api' + path, init); }
  catch { throw new Error('El backend no responde. Inícialo con scripts/backend.sh'); }
  if (!r.ok) {
    const body = await r.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'El backend no responde o rechazó la petición. Revisa scripts/backend.sh');
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

export const post = <T,>(path: string, body: unknown = {}) =>
  api<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export async function streamChat(body: object, signal: AbortSignal, on: (event: string, data: any) => void) {
  const r = await fetch('/api/chat', { method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!r.ok || !r.body) throw new Error('No se pudo enviar el mensaje. Revisa que el backend esté encendido y los ajustes sean válidos.');
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += value;
    let i;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, i); buf = buf.slice(i + 2);
      const event = block.match(/^event: (.*)$/m)?.[1], data = block.match(/^data: (.*)$/m)?.[1];
      if (event && data) on(event, JSON.parse(data));
    }
  }
}

import { useEffect, useRef, useState } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import { api, post, streamChat, type Conv, type Msg, type Options, type Usage } from '../api';
import Documents from './Documents';
import Settings from './Settings';
import ToolCall from './ToolCall';

// Las citas [documento, p. N] pasan a `cita:` y se pintan con marcatextos.
const prepare = (s: string) => s
  .replace(/\[citaci[oó]n\]\s*/gi, '')
  .replace(/\\\[([\s\S]*?)\\\]/g, '$$$$$1$$$$').replace(/\\\(([\s\S]*?)\\\)/g, '$$$1$$')
  .replace(/\[([^\[\]\n]+,\s*p(?:á|a)?g?\.?\s*\d+[^\[\]\n]*)\](?!\()/gi, '`cita:$1`');

const Body = ({ text }: { text: string }) => (
  <div className="prose max-w-[68ch] text-ink">
    <Markdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]} components={{
      code: ({ children, className }) => {
        const t = String(children);
        return t.startsWith('cita:') ? <mark>{t.slice(5)}</mark> : <code className={className}>{children}</code>;
      },
    }}>{prepare(text)}</Markdown>
  </div>
);

export default function Chat() {
  const [convs, setConvs] = useState<Conv[]>([]);
  const [current, setCurrent] = useState<number | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [health, setHealth] = useState<{ vllm: boolean; models: string[]; prompt: string } | null>(null);
  const [error, setError] = useState('');
  const [options, setOptions] = useState<Options>({ model: '', system: '', temperature: 0.3, top_p: 0.9, max_tokens: 1000 });
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const loadConvs = () => api<Conv[]>('/conversations').then(setConvs).catch((e) => setError(e.message));
  const check = () => api<NonNullable<typeof health>>('/health').then((h) => {
    setHealth(h); setError('');
    setOptions((o) => ({ ...o, system: o.system || h.prompt, model: h.models.includes(o.model) ? o.model : h.models[0] ?? '' }));
  }).catch((e) => { setHealth(null); setError(e.message); });
  useEffect(() => { check(); loadConvs(); const t = setInterval(check, 15000); return () => clearInterval(t); }, []);
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }); }, [msgs]);

  async function open(id: number) {
    try { setMsgs(await api<Msg[]>(`/conversations/${id}`)); setCurrent(id); setUsage(null); } catch (e: any) { setError(e.message); }
  }
  const fresh = () => { setCurrent(null); setMsgs([]); setUsage(null); };
  async function remove(id: number) {
    await api(`/conversations/${id}`, { method: 'DELETE' }).catch((e) => setError(e.message));
    if (id === current) fresh();
    loadConvs();
  }

  async function send(text = draft) {
    text = text.trim();
    if (!text || busy) return;
    setBusy(true); setDraft(''); setError('');
    setMsgs((m) => [...m, { role: 'user', content: text, tools: [] }, { role: 'assistant', content: '', tools: [] }]);
    const edit = (f: (m: Msg) => Msg) => setMsgs((all) => [...all.slice(0, -1), f(all[all.length - 1])]);
    abort.current = new AbortController();
    try {
      let id = current;
      if (id === null) { id = (await post<Conv>('/conversations')).id; setCurrent(id); }
      await streamChat({ conversation_id: id, message: text, ...options, model: options.model || null, system: options.system || null }, abort.current.signal, (ev, d) => {
        if (ev === 'token') edit((m) => ({ ...m, content: m.content + d.text }));
        if (ev === 'tool_start') edit((m) => ({ ...m, content: '', tools: [...m.tools, d] }));
        if (ev === 'tool_result') edit((m) => ({ ...m, tools: m.tools.map((t) => (t.id === d.id ? d : t)) }));
        if (ev === 'usage') setUsage(d);
        if (ev === 'error') edit((m) => ({ ...m, error: d.message }));
      });
    } catch (e: any) {
      edit((m) => ({ ...m, error: e.name === 'AbortError' ? 'Detuviste la respuesta.' : e.message }));
    }
    setBusy(false);
    loadConvs();
  }

  return (
    <div className="grid min-h-screen lg:h-screen lg:grid-cols-[250px_1fr_290px]">
      <aside className="order-2 space-y-8 overflow-y-auto p-5 lg:order-none">
        <h1 className="font-display text-2xl font-extrabold">Tutor de estudio</h1>
        <Documents />
        <section>
          <h2 className="font-display text-lg font-bold">Conversaciones</h2>
          <button className="my-1 font-bold text-pen underline" disabled={busy} onClick={fresh}>Empezar otra</button>
          <ul>{convs.map((c) => (
            <li key={c.id} className="flex justify-between gap-2 py-1">
              <button disabled={busy} onClick={() => open(c.id)} className={`truncate text-left ${c.id === current ? 'font-bold' : ''}`}>{c.title}</button>
              <button disabled={busy} className="text-margin" aria-label={`Borrar ${c.title}`} onClick={() => remove(c.id)}>Borrar</button>
            </li>
          ))}</ul>
        </section>
      </aside>

      <main className="order-1 flex min-h-[80vh] min-w-0 flex-col border-x border-grid lg:order-none lg:min-h-0">
        {(error || health?.vllm === false) && <p role="alert" className="bg-margin px-5 py-2 text-white">{error || 'vLLM está apagado o cargando el modelo. Enciéndelo con: docker compose --profile main up -d'}</p>}
        <div className="sheet flex-1 overflow-y-auto px-5 py-8 sm:px-10" aria-live="polite" aria-busy={busy}>
          {!msgs.length && (
            <div className="entry max-w-xl py-3">
              <p className="font-display text-3xl font-bold">¿Qué vamos a estudiar?</p>
              <p className="mt-2">Pregunta sobre tus apuntes, pide un quiz o revisa en qué tema vas peor.</p>
              <div className="mt-4 flex flex-col items-start gap-2">
                {['¿Qué es backpropagation?', 'Hazme un quiz de 3 preguntas sobre backpropagation', '¿En qué tema voy peor?'].map((s) => (
                  <button key={s} className="text-left text-pen underline" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {msgs.map((m, i) => m.role === 'user'
            ? <p key={i} className="mb-3 mt-8 max-w-[60ch] whitespace-pre-wrap bg-white/90 font-display text-xl font-semibold text-pen">{m.content}</p>
            : <div key={i} className="entry py-2">
                {m.tools.map((t) => <ToolCall key={t.id} tool={t} />)}
                {m.content && <Body text={m.content} />}
                {busy && i === msgs.length - 1 && !m.content && !m.tools.length && <p className="text-soft">Pensando…</p>}
                {m.error && <p role="alert" className="text-margin">{m.error}</p>}
              </div>)}
          <div ref={end} />
        </div>
        <form className="flex items-end gap-3 border-t-2 border-ink bg-white p-4" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <label htmlFor="draft" className="sr-only">Mensaje</label>
          <textarea id="draft" rows={2} maxLength={6000} className="field resize-none" placeholder="Escribe tu pregunta" value={draft} onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }} />
          {busy
            ? <button type="button" className="rounded bg-margin px-4 py-2 font-bold text-white" onClick={() => abort.current?.abort()}>Detener</button>
            : <button className="rounded bg-pen px-4 py-2 font-bold text-white" disabled={!draft.trim()}>Preguntar</button>}
        </form>
      </main>

      <aside className="order-3 space-y-6 overflow-y-auto p-5 lg:order-none">
        <section>
          <h2 className="font-display text-lg font-bold">Contexto usado</h2>
          <progress className="w-full accent-pen" max={usage?.limit ?? 8192} value={usage?.context ?? 0} aria-label="Contexto usado" />
          <p className="text-soft">{usage ? `${usage.context} de ${usage.limit} tokens, ${usage.tps} tokens por segundo` : 'Se mide después de cada respuesta.'}</p>
        </section>
        <Settings options={options} models={health?.models ?? []} prompt={health?.prompt ?? ''} set={setOptions} />
      </aside>
    </div>
  );
}

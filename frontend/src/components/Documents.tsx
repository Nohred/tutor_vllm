import { useEffect, useRef, useState } from 'react';
import { api, type Doc } from '../api';

export default function Documents() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const input = useRef<HTMLInputElement>(null);
  const load = () => api<Doc[]>('/documents').then(setDocs).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);
  async function upload(file?: File) {
    if (!file) return;
    setBusy(true); setError('');
    const form = new FormData(); form.append('file', file);
    try { await api('/documents', { method: 'POST', body: form }); await load(); }
    catch (e: any) { setError(e.message); }
    setBusy(false);
    if (input.current) input.current.value = '';
  }
  return (
    <section>
      <h2 className="font-display text-lg font-bold">Apuntes</h2>
      <ul>
        {docs.map((d) => (
          <li key={d.id} className="flex justify-between gap-2 py-1">
            <span className="truncate" title={d.name}>{d.name} <span className="text-soft">({d.pages} pág.)</span></span>
            <button className="text-margin" aria-label={`Quitar ${d.name}`} onClick={() => api(`/documents/${d.id}`, { method: 'DELETE' }).then(load).catch((e) => setError(e.message))}>Quitar</button>
          </li>
        ))}
      </ul>
      {!docs.length && <p className="text-soft">Sube un PDF para que el tutor responda con citas.</p>}
      <input ref={input} type="file" accept="application/pdf" className="sr-only" id="pdf" disabled={busy} onChange={(e) => upload(e.target.files?.[0])} />
      <label htmlFor="pdf" className="mt-2 inline-block cursor-pointer rounded border-2 border-pen px-3 py-1 font-bold text-pen">{busy ? 'Leyendo PDF…' : 'Subir PDF'}</label>
      {error && <p role="alert" className="mt-2 text-margin">{error}</p>}
    </section>
  );
}

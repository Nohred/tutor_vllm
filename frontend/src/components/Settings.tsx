import type { Options } from '../api';

type Props = { options: Options; models: string[]; prompt: string; set: (o: Options) => void };
export default function Settings({ options: o, models, prompt, set }: Props) {
  const range = (key: 'temperature' | 'top_p' | 'max_tokens', label: string, min: number, max: number, step: number) => (
    <label className="block">{label}: {o[key]}
      <input type="range" className="w-full accent-pen" min={min} max={max} step={step} value={o[key]} onChange={(e) => set({ ...o, [key]: +e.target.value })} />
    </label>
  );
  return (
    <section className="space-y-3">
      <h2 className="font-display text-lg font-bold">Ajustes del modelo</h2>
      <label className="block">Modelo
        <select className="field" value={o.model} onChange={(e) => set({ ...o, model: e.target.value })}>
          {models.map((m) => <option key={m}>{m}</option>)}
        </select>
      </label>
      {range('temperature', 'Temperatura', 0, 1.5, 0.1)}
      {range('top_p', 'Top p', 0.1, 1, 0.05)}
      {range('max_tokens', 'Máximo de tokens', 200, 2000, 100)}
      <label className="block">System prompt
        <textarea className="field h-56 text-sm" maxLength={6000} value={o.system} onChange={(e) => set({ ...o, system: e.target.value })} />
      </label>
      <button className="text-pen underline" onClick={() => set({ ...o, system: prompt })}>Restaurar prompt original</button>
    </section>
  );
}

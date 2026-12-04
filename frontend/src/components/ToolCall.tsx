import type { Tool } from '../api';
import Quiz from './Quiz';

const NAMES: Record<string, [string, string]> = {
  buscar_apuntes: ['Buscando en tus apuntes…', 'Buscó en tus apuntes'],
  crear_quiz: ['Preparando el quiz…', 'Creó un quiz'],
  ver_progreso: ['Revisando tu progreso…', 'Revisó tu progreso'],
  calcular: ['Calculando…', 'Calculó'],
};

export default function ToolCall({ tool }: { tool: Tool }) {
  const [busy, done] = NAMES[tool.name] ?? [tool.name, tool.name];
  if (tool.result?.quiz) return <Quiz quiz={tool.result.quiz} />;
  return (
    <details className="my-2 border border-[#a9b9d3] bg-paper px-3 py-1 text-sm">
      <summary className="cursor-pointer text-soft">{!tool.result ? busy : tool.result.error ? `${done} (con error)` : done}</summary>
      <p className="mt-2 break-all">Argumentos: <code>{tool.arguments}</code></p>
      {tool.result && <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap">{JSON.stringify(tool.result, null, 2)}</pre>}
    </details>
  );
}

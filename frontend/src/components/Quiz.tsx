import { useEffect, useState } from 'react';
import { api, post, type QuizData } from '../api';

type Result = { correct: number; total: number; answers: number[]; detail: { correcta: number; explicacion: string }[] };

export default function Quiz({ quiz }: { quiz: QuizData }) {
  const [picked, setPicked] = useState<number[]>(quiz.preguntas.map(() => -1));
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    api<Result | null>(`/quizzes/${quiz.id}/result`).then((r) => { if (r) { setResult(r); setPicked(r.answers); } }).catch(() => {});
  }, [quiz.id]);
  const send = () => post<Result>(`/quizzes/${quiz.id}/answers`, { answers: picked }).then(setResult).catch((e) => setError(e.message));
  return (
    <section className="my-3 border-2 border-ink bg-white p-5" aria-label={`Quiz de ${quiz.tema}`}>
      <h3 className="font-display text-xl font-bold">Quiz: {quiz.tema}</h3>
      {quiz.preguntas.map((q, i) => (
        <fieldset key={i} className="mt-4" disabled={!!result}>
          <legend className="font-bold">{i + 1}. {q.pregunta}</legend>
          {q.opciones.map((o, j) => {
            const right = result?.detail[i].correcta === j;
            const wrong = result && picked[i] === j && !right;
            return (
              <label key={j} className={`mt-1 flex gap-2 px-2 py-1 ${right ? 'bg-marker' : ''} ${wrong ? 'text-margin line-through' : ''}`}>
                <input type="radio" name={`q${quiz.id}-${i}`} checked={picked[i] === j} onChange={() => setPicked(picked.map((p, k) => (k === i ? j : p)))} />
                <span>{o}{right && ' (correcta)'}</span>
              </label>
            );
          })}
          {result && <p className="mt-1 text-soft">{result.detail[i].explicacion}</p>}
        </fieldset>
      ))}
      {error && <p role="alert" className="mt-3 text-margin">{error}</p>}
      {result
        ? <p className="mt-4 font-display text-lg font-bold">{result.correct} de {result.total} correctas</p>
        : <button onClick={send} disabled={picked.includes(-1)} className="mt-4 rounded bg-pen px-4 py-2 font-bold text-white">Calificar quiz</button>}
    </section>
  );
}

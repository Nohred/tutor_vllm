"""Combina finetune/ejemplos.txt (tema|D o U|pista|pregunta|siguiente paso) con varias formas de preguntar."""
import json, random, re
from pathlib import Path

OUT = Path.home() / "tutor-data" / "dataset"
FORMAT = re.compile(r"^Pista: .+\nPregunta: .+\?\nSiguiente paso: .+$")
ASK = {"D": ["¿Qué es {}?", "No entiendo {}, ¿me ayudas?", "Explícame {}", "¿Qué significa {}?"],
       "U": ["¿Para qué sirve {}?", "¿Cuándo importa {}?", "¿Por qué se usa {}?", "¿Dónde se aplica {}?"]}


def main():
    lines = [l.split("|") for l in (Path(__file__).parent / "ejemplos.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    random.seed(7)
    # Temas reservados completos: validación y entrenamiento no comparten temas.
    held = set(random.sample(sorted({l[0] for l in lines}), 4))
    rows = {"train": [], "valid": []}
    for topic, kind, hint, question, step in lines:
        answer = f"Pista: {hint}\nPregunta: {question}\nSiguiente paso: {step}"
        assert FORMAT.match(answer), answer
        for a in ASK[kind]:
            rows["valid" if topic in held else "train"].append({"messages": [
                {"role": "system", "content": "Eres un tutor."}, {"role": "user", "content": a.format(topic)}, {"role": "assistant", "content": answer}]})
    OUT.mkdir(parents=True, exist_ok=True)
    print("temas reservados:", sorted(held))
    for name, data in rows.items():
        random.shuffle(data)
        (OUT / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
        print(name, len(data), "respuestas únicas", len({r["messages"][2]["content"] for r in data}))


if __name__ == "__main__":
    main()

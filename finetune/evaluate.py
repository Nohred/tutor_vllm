"""Compara base, base con instrucciones y LoRA en temas reservados (perfil lora encendido)."""
import json
from openai import OpenAI
from build_dataset import FORMAT, OUT

RULES = "Eres un tutor. Responde solo con tres líneas: 'Pista: ...', 'Pregunta: ...?' y 'Siguiente paso: ...'. No des la respuesta."
client = OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="local")
rows = [json.loads(l) for l in (OUT / "valid.jsonl").read_text(encoding="utf-8").splitlines()][:30]
CASES = {"base": ("tutor-base", None), "base con instrucciones": ("tutor-base", RULES), "LoRA": ("tutor-lora", None)}
score = dict.fromkeys(CASES, 0)
table = ["| Pregunta | " + " | ".join(CASES) + " |", "|---|---|---|---|"]
for r in rows:
    cells = []
    for name, (model, rules) in CASES.items():
        msgs = [{"role": "system", "content": rules or r["messages"][0]["content"]}, r["messages"][1]]
        t = client.chat.completions.create(model=model, temperature=0, max_tokens=200, messages=msgs).choices[0].message.content.strip()
        score[name] += bool(FORMAT.match(t))
        cells.append(t.replace("\n", "<br>").replace("|", "/"))
    table.append(f"| {r['messages'][1]['content']} | " + " | ".join(cells) + " |")
report = "\n".join(f"- {m}: {n}/{len(rows)} cumplen el formato" for m, n in score.items()) + "\n\n" + "\n".join(table)
(OUT.parent / "evaluacion.md").write_text(report, encoding="utf-8")
print(report)

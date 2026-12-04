"""Bucle del agente: modelo -> herramientas -> modelo, máximo MAX_STEPS."""
import asyncio, json, re, time
from pathlib import Path

from . import context, db, rag, tools

MAX_STEPS = 5
PROMPT = (Path(__file__).parent.parent / "prompts" / "tutor.md").read_text(encoding="utf-8")

# El 3B suele anunciar una herramienta sin llamarla. Las intenciones claras fuerzan el primer paso.
PROGRESS = re.compile(r"\b(voy|vamos) (peor|mejor|mal|bien)\b|\bmi progreso\b|\bc[oó]mo voy\b|\ben qu[eé] (tema )?(fallo|estoy mal)\b", re.I)
QUIZ_READY = "Contesta el quiz y pulsa Calificar quiz."


def missing_sources(text: str, log: list[dict]) -> str:
    """Si el modelo usó los apuntes sin citar, agrega las fuentes consultadas."""
    cites = list(dict.fromkeys(f["cita"] for e in log for f in e["result"].get("fragmentos", [])))
    if not text or not cites or any(c in text for c in cites):
        return ""
    return "\n\nFuentes consultadas: " + " ".join(cites)


QUIZ = re.compile(r"\b(hazme|crea|créame|genera|quiero|dame|ponme|otro)\b.*\b(quiz|cuestionario)\b", re.I)
NOTES = re.compile(r"\bapuntes\b", re.I)


async def first_tool(message: str) -> str | None:
    if PROGRESS.search(message):
        return "ver_progreso"
    if QUIZ.search(message):
        return "crear_quiz"
    if NOTES.search(message) or await asyncio.to_thread(rag.search, message):
        return "buscar_apuntes"
    return None


async def load_history(conv: dict, client, model, allowed: int) -> list[dict]:
    msgs = db.rows("SELECT id,role,content FROM messages WHERE conversation_id=? AND id>? ORDER BY id", conv["id"], conv["summarized_to"])
    old = msgs[:-context.KEEP]
    if old and context.total(msgs) > allowed * 0.7:
        text = (conv["summary"] + "\n" + "\n".join(f"{m['role']}: {m['content']}" for m in old))[-12000:]
        r = await client.chat.completions.create(
            model=model, temperature=0, max_tokens=300,
            messages=[{"role": "user", "content": "Resume en español, en menos de 150 palabras, lo importante de esta conversación de estudio:\n" + text}])
        conv["summary"] = r.choices[0].message.content or ""
        db.run("UPDATE conversations SET summary=?, summarized_to=? WHERE id=?", conv["summary"], old[-1]["id"], conv["id"])
        msgs = msgs[-context.KEEP:]
    return [{"role": m["role"], "content": m["content"]} for m in msgs if m["content"]]


async def run(client, model: str, conv: dict, opts: dict):
    """Genera pares (evento, datos). El mensaje del usuario ya está guardado."""
    # El LoRA se entrenó sin herramientas: base y LoRA (perfil lora) se comparan solo en chat.
    use_tools = not model.startswith("tutor-")
    specs = tools.schemas() if use_tools else []
    allowed = context.budget(opts["max_tokens"], specs)
    history = await load_history(conv, client, model, allowed)
    system = opts.get("system") or PROMPT
    if conv["summary"]:
        system += "\n\nResumen de la conversación previa:\n" + conv["summary"]
    messages = [{"role": "system", "content": system}, *history]
    text, log, generated, started, prompt_tokens = "", [], 0, 0.0, 0
    saved = False

    def save():
        nonlocal saved
        if not saved and (text or log):
            saved = True
            db.run("INSERT INTO messages(conversation_id,role,content,tools) VALUES(?,?,?,?)",
                   conv["id"], "assistant", text, json.dumps(log, ensure_ascii=False))

    try:
        for step in range(MAX_STEPS):
            messages = context.fit(messages, allowed)
            choice = "none" if step == MAX_STEPS - 1 else "auto"
            forced = await first_tool(history[-1]["content"]) if use_tools and step == 0 else None
            if forced:
                choice = {"type": "function", "function": {"name": forced}}
            stream = await client.chat.completions.create(
                model=model, messages=messages, **({"tools": specs, "tool_choice": choice} if use_tools else {}), stream=True,
                stream_options={"include_usage": True}, temperature=opts["temperature"], top_p=opts["top_p"],
                max_tokens=opts["max_tokens"])
            part, calls, t0 = "", {}, 0.0
            async for ch in stream:
                if ch.usage:
                    prompt_tokens = ch.usage.prompt_tokens
                    generated += ch.usage.completion_tokens
                if not ch.choices:
                    continue
                d = ch.choices[0].delta
                if d.content or d.tool_calls:
                    t0 = t0 or time.time()
                if d.content:
                    part += d.content
                    text += d.content
                    yield "token", {"text": d.content}
                for c in d.tool_calls or []:
                    cur = calls.setdefault(c.index, {"id": "", "name": "", "arguments": ""})
                    cur["id"] = c.id or cur["id"]
                    if c.function:
                        cur["name"] = c.function.name or cur["name"]
                        cur["arguments"] += c.function.arguments or ""
            started += time.time() - t0 if t0 else 0
            if not calls:
                extra = missing_sources(text, log)
                if extra:
                    text += extra
                    yield "token", {"text": extra}
                break
            messages.append({"role": "assistant", "content": part or None, "tool_calls": [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}} for c in calls.values()]})
            text = ""  # lo dicho antes de usar una herramienta es relleno
            for c in calls.values():
                yield "tool_start", {"id": c["id"], "name": c["name"], "arguments": c["arguments"]}
                result = await tools.execute(c["name"], c["arguments"], client, model)
                entry = {**c, "result": result}
                log.append(entry)
                yield "tool_result", entry
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result, ensure_ascii=False)})
            if any("quiz" in e["result"] for e in log[-len(calls):]):
                # La interfaz ya muestra el quiz: otra vuelta haría que el modelo lo repita.
                text += QUIZ_READY
                yield "token", {"text": QUIZ_READY}
                break
        yield "usage", {"context": prompt_tokens, "limit": context.LIMIT, "generated": generated,
                        "tps": round(generated / started, 1) if started else 0}
        save()
        yield "done", {}
    finally:
        save()  # también cuando la persona detiene la generación

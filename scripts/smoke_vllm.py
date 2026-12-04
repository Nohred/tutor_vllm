"""Prueba de humo de vLLM: modelos, chat, streaming y tool call. Solo stdlib."""
import json, subprocess, time, urllib.request

BASE = "http://127.0.0.1:8000/v1"


def call(path, body=None):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=180)


model = json.load(call("/models"))["data"][0]["id"]
print("modelo:", model)
msgs = [{"role": "user", "content": "Explica qué es backpropagation en tres frases."}]
text = json.load(call("/chat/completions", {"model": model, "messages": msgs, "max_tokens": 150}))["choices"][0]["message"]["content"]
print("chat:", text)
assert len(set(text)) > 10, "salida degenerada (posible overflow de float16)"

t0, first, tokens = time.time(), None, 0
for line in call("/chat/completions", {"model": model, "messages": msgs, "max_tokens": 200, "stream": True,
                                       "stream_options": {"include_usage": True}}):
    line = line.decode().strip()
    if not line.startswith("data: ") or line.endswith("[DONE]"):
        continue
    d = json.loads(line[6:])
    if d["choices"] and d["choices"][0]["delta"].get("content"):
        first = first or time.time()
    if d.get("usage"):
        tokens = d["usage"]["completion_tokens"]
assert first and tokens, "sin streaming"
print(f"TTFT {first - t0:.2f}s, {tokens / (time.time() - first):.1f} tok/s")

tools = [{"type": "function", "function": {"name": "calcular", "description": "Evalúa una expresión aritmética",
          "parameters": {"type": "object", "properties": {"expresion": {"type": "string"}}, "required": ["expresion"]}}}]
m = json.load(call("/chat/completions", {"model": model, "tools": tools, "tool_choice": "auto", "temperature": 0,
      "messages": [{"role": "user", "content": "Usa la herramienta para calcular 1234*567"}]}))["choices"][0]["message"]
assert m.get("tool_calls"), f"sin tool call: {m}"
f = m["tool_calls"][0]["function"]
print("tool:", f["name"], json.loads(f["arguments"]))
print("VRAM:", subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader"], text=True).strip())
print("OK")

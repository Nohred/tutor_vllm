"""Presupuesto de contexto: estima tokens, resume turnos viejos y recorta como último recurso."""
import json

LIMIT, KEEP = 8192, 6
SAFETY = 300


def tokens(obj) -> int:
    # Estimación conservadora para español sin cargar un tokenizador.
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return len(text) // 3 + 4


def total(messages) -> int:
    return sum(tokens(m) for m in messages)


def budget(max_tokens: int, tools) -> int:
    return LIMIT - max_tokens - tokens(tools) - SAFETY


def fit(messages: list[dict], allowed: int) -> list[dict]:
    """Descarta lo más antiguo sin separar una tool call de su resultado.

    Conserva siempre el system y el último mensaje del usuario en adelante."""
    out = list(messages)
    while total(out) > allowed:
        last_user = max(i for i, m in enumerate(out) if m["role"] == "user")
        if last_user <= 1:
            break
        end = 2
        while end < last_user and out[end]["role"] == "tool":
            end += 1
        del out[1:end]
    for m in out[1:]:  # un solo turno enorme: acorta resultados de herramientas
        if total(out) <= allowed:
            break
        if m["role"] == "tool":
            m["content"] = m["content"][:1200]
    if total(out) > allowed:
        raise ValueError("El mensaje no cabe en el contexto. Acórtalo o reduce el máximo de tokens de respuesta.")
    return out

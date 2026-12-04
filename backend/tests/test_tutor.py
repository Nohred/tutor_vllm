import asyncio, json
from types import SimpleNamespace as N

import numpy as np
import pytest

from app import agent, context, db, rag, tools


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA", tmp_path)
    db.init()


def chunk(content=None, calls=None):
    return N(usage=None, choices=[N(delta=N(content=content, tool_calls=calls))])


class Fake:
    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []
        self.chat = N(completions=N(create=self.create))

    async def create(self, **kw):
        self.requests.append(kw)
        turn = self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]
        async def gen():
            for c in turn:
                yield c
        return gen()


def tool(name, args):
    return [chunk(calls=[N(index=0, id="c1", function=N(name=name, arguments=args[:3]))]),
            chunk(calls=[N(index=0, id=None, function=N(name=None, arguments=args[3:]))])]


def go(fake):
    cid = db.run("INSERT INTO conversations(title) VALUES('x')")
    db.run("INSERT INTO messages(conversation_id,role,content) VALUES(?,'user','hola')", cid)
    conv = db.rows("SELECT * FROM conversations")[0]
    async def collect():
        return [e async for e in agent.run(fake, "m", conv, {"max_tokens": 500, "temperature": 0, "top_p": 1})]
    return asyncio.run(collect())


def test_loop_runs_tool_and_saves():
    fake = Fake(tool("calcular", '{"expresion":"2*21"}'), [chunk("Son 42")])
    ev = go(fake)
    assert next(d for e, d in ev if e == "tool_result")["result"] == {"resultado": 42}
    assert fake.requests[1]["messages"][-1]["role"] == "tool"
    saved = db.rows("SELECT * FROM messages WHERE role='assistant'")
    assert len(saved) == 1 and saved[0]["content"] == "Son 42"


def test_step_limit():
    fake = Fake(tool("calcular", '{"expresion":"1+1"}'))
    go(fake)
    assert len(fake.requests) == agent.MAX_STEPS
    assert fake.requests[-1]["tool_choice"] == "none"


@pytest.mark.parametrize("name,raw", [("nada", "{}"), ("calcular", "{}"), ("calcular", "no json"), ("crear_quiz", '{"tema":"x","preguntas":99}')])
def test_bad_args_return_error(name, raw):
    assert "error" in asyncio.run(tools.execute(name, raw, None, "m"))


@pytest.mark.parametrize("e", ["__import__('os')", "open('x')", "9**9**9", "a+1", "True", "1 if 1 else 2"])
def test_calc_rejects(e):
    with pytest.raises((ValueError, SyntaxError)):
        tools.calc(e)


def test_calc():
    assert tools.calc("(3+4)*2^2") == 28


def test_fit_keeps_pairs():
    m = [{"role": "system", "content": "s"}]
    for i in range(8):
        m += [{"role": "user", "content": "x" * 900}, {"role": "assistant", "content": "y", "tool_calls": []}, {"role": "tool", "content": "z" * 300}]
    m.append({"role": "user", "content": "final"})
    out = context.fit(m, 1500)
    assert out[0]["role"] == "system" and out[-1]["content"] == "final" and context.total(out) <= 1500
    for a, b in zip(out, out[1:]):
        assert b["role"] != "tool" or a["role"] == "assistant"


def test_fit_rejects_oversized():
    with pytest.raises(ValueError):
        context.fit([{"role": "system", "content": "s"}, {"role": "user", "content": "x" * 9000}], 500)


def test_split_covers_everything():
    words = [str(i) for i in range(501)]
    assert {w for c in rag.split(" ".join(words)) for w in c.split()} == set(words)
    assert rag.split("") == []


def test_search_ranks(monkeypatch):
    monkeypatch.setattr(rag, "embed", lambda ts, p: np.array([[1, 0] if "red" in t else [0, 1] for t in ts], np.float32))
    d = db.run("INSERT INTO documents(name,pages) VALUES('a.pdf',2)")
    for p, t in [(1, "gato"), (2, "red neuronal")]:
        db.run("INSERT INTO chunks(document_id,page,text,vector) VALUES(?,?,?,?)", d, p, t, rag.embed([t], "")[0].tobytes())
    assert rag.search("red")[0]["pagina"] == 2


def test_grade_first_attempt_counts():
    q = db.run("INSERT INTO quizzes(topic,questions) VALUES('t',?)", json.dumps([{"pregunta": "p", "opciones": list("abcd"), "correcta": 2, "explicacion": "e"}]))
    assert tools.grade(q, [1])["correct"] == 0
    tools.grade(q, [2])
    assert tools.progress()[0]["aciertos"] == 0
    with pytest.raises(ValueError):
        tools.grade(q, [])


def test_search_filters_irrelevant(monkeypatch):
    monkeypatch.setattr(rag, "embed", lambda ts, p: np.array([[1, 0]] * len(ts), np.float32) * (0.8 if p == "query" else 1))
    d = db.run("INSERT INTO documents(name,pages) VALUES('a.pdf',1)")
    db.run("INSERT INTO chunks(document_id,page,text,vector) VALUES(?,1,'El optimizador Adam',?)", d, rag.embed(["x"], "passage")[0].tobytes())
    assert rag.search("fotosíntesis") == []
    assert len(rag.search("Adam")) == 1


def test_sources_added_only_when_missing():
    log = [{"result": {"fragmentos": [{"cita": "[a.pdf, p. 2]"}]}}]
    assert "[a.pdf, p. 2]" in agent.missing_sources("hola", log)
    assert agent.missing_sources("dato [a.pdf, p. 2]", log) == ""
    assert agent.missing_sources("hola", []) == ""


def test_quiz_ends_turn(monkeypatch):
    async def fake(*a):
        return {"quiz": {"id": 1}}
    monkeypatch.setattr(tools, "execute", fake)
    f = Fake(tool("crear_quiz", '{"tema":"red"}'))
    go(f)
    assert len(f.requests) == 1


@pytest.mark.parametrize("msg,hit,tool_name", [
    ("¿En qué tema voy peor?", [], "ver_progreso"), ("Hazme un quiz de redes", [], "crear_quiz"),
    ("¿Qué dicen mis apuntes de gatos?", [], "buscar_apuntes"), ("¿Qué es ReLU?", [1], "buscar_apuntes"), ("hola", [], None)])
def test_first_tool(monkeypatch, msg, hit, tool_name):
    monkeypatch.setattr(rag, "search", lambda q: hit)
    assert asyncio.run(agent.first_tool(msg)) == tool_name


def test_lora_profile_has_no_tools():
    f = Fake([chunk("hola")])
    cid = db.run("INSERT INTO conversations(title) VALUES('x')")
    db.run("INSERT INTO messages(conversation_id,role,content) VALUES(?,'user','¿En qué tema voy peor?')", cid)
    conv = db.rows("SELECT * FROM conversations")[0]
    async def collect():
        return [e async for e in agent.run(f, "tutor-lora", conv, {"max_tokens": 500, "temperature": 0, "top_p": 1})]
    asyncio.run(collect())
    assert "tools" not in f.requests[0]

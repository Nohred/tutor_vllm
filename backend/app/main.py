import json, os
from contextlib import asynccontextmanager

import openai
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from . import agent, db, rag, tools

client = AsyncOpenAI(base_url=os.getenv("VLLM_URL", "http://127.0.0.1:8000/v1"), api_key="local", timeout=180, max_retries=0)
MAX_PDF = 20 * 1024 * 1024


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="Tutor", lifespan=lifespan)


class ChatIn(BaseModel):
    conversation_id: int
    message: str = Field(min_length=1, max_length=6000)
    model: str | None = None
    system: str | None = Field(default=None, max_length=6000)
    temperature: float = Field(default=0.3, ge=0, le=1.5)
    top_p: float = Field(default=0.9, gt=0, le=1)
    max_tokens: int = Field(default=1000, ge=64, le=2000)


class Answers(BaseModel):
    answers: list[int]


@app.get("/health")
async def health():
    try:
        models = [m.id for m in (await client.with_options(timeout=3).models.list()).data]
        return {"vllm": True, "models": models, "prompt": agent.PROMPT}
    except openai.OpenAIError:
        return {"vllm": False, "models": [], "prompt": agent.PROMPT}


@app.get("/conversations")
def conversations():
    return db.rows("SELECT id,title FROM conversations ORDER BY id DESC")


@app.post("/conversations")
def new_conversation():
    return {"id": db.run("INSERT INTO conversations(title) VALUES('Nueva conversación')"), "title": "Nueva conversación"}


@app.get("/conversations/{cid}")
def conversation(cid: int):
    msgs = db.rows("SELECT id,role,content,tools FROM messages WHERE conversation_id=? ORDER BY id", cid)
    for m in msgs:
        m["tools"] = json.loads(m["tools"])
    return msgs


@app.delete("/conversations/{cid}", status_code=204)
def delete_conversation(cid: int):
    db.run("DELETE FROM conversations WHERE id=?", cid)


@app.get("/documents")
def documents():
    return db.rows("SELECT id,name,pages FROM documents ORDER BY id DESC")


@app.post("/documents")
async def upload(file: UploadFile):
    data = await file.read(MAX_PDF + 1)
    if len(data) > MAX_PDF:
        raise HTTPException(413, "El PDF supera 20 MB.")
    name = os.path.basename(file.filename or "apuntes.pdf")[:120]
    try:
        return await run_in_threadpool(rag.ingest, name, data)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.delete("/documents/{did}", status_code=204)
def delete_document(did: int):
    db.run("DELETE FROM documents WHERE id=?", did)


@app.post("/quizzes/{qid}/answers")
def answer(qid: int, body: Answers):
    try:
        return tools.grade(qid, body.answers)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/quizzes/{qid}/result")
def quiz_result(qid: int):
    r = db.rows("SELECT answers FROM results WHERE quiz_id=?", qid)
    return tools.grade(qid, json.loads(r[0]["answers"])) if r else None


@app.post("/chat")
async def chat(body: ChatIn):
    found = db.rows("SELECT * FROM conversations WHERE id=?", body.conversation_id)
    if not found:
        raise HTTPException(404, "La conversación no existe.")
    conv = found[0]
    if conv["title"] == "Nueva conversación":
        db.run("UPDATE conversations SET title=? WHERE id=?", body.message[:48], conv["id"])
    db.run("INSERT INTO messages(conversation_id,role,content) VALUES(?,'user',?)", conv["id"], body.message)

    def sse(event, data):
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def events():
        try:
            model = body.model or (await client.models.list()).data[0].id
            async for event, data in agent.run(client, model, conv, body.model_dump()):
                yield sse(event, data)
        except openai.APIConnectionError:
            yield sse("error", {"message": "vLLM no responde. Enciéndelo con: docker compose --profile main up -d"})
        except openai.APIStatusError as e:
            yield sse("error", {"message": f"vLLM rechazó la petición: {e.message[:300]}"})
        except ValueError as e:
            yield sse("error", {"message": str(e)})

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

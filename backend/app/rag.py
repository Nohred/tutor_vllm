"""PDF -> trozos -> embeddings en CPU -> similitud coseno."""
import io, re
from functools import lru_cache

import numpy as np
from pypdf import PdfReader

from . import db

# Calibrado con consultas dentro y fuera de demo/apuntes.pdf: e5 da 0.77-0.81 incluso a temas ajenos.
MIN_SCORE = 0.82
WORDS, OVERLAP = 200, 40  # 200 palabras en español son unos 300 tokens

STOP = set("para como cómo cuál cual cuáles esta este esto sobre dice dicen apuntes tema qué cada entre desde hacia solo tiene puede según explica explícame".split())


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer("intfloat/multilingual-e5-small", device="cpu")


def embed(texts: list[str], prefix: str) -> np.ndarray:
    v = _model().encode([f"{prefix}: {t}" for t in texts], normalize_embeddings=True, batch_size=16)
    return np.asarray(v, dtype=np.float32)


def split(text: str) -> list[str]:
    words, step = text.split(), WORDS - OVERLAP
    return [" ".join(words[i:i + WORDS]) for i in range(0, max(1, len(words) - OVERLAP), step) if words]


def ingest(name: str, data: bytes) -> dict:
    try:
        pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages]
    except Exception as e:
        raise ValueError("No se pudo leer el PDF. Revisa que no esté dañado ni protegido.") from e
    chunks = [(i, c) for i, t in enumerate(pages, 1) for c in split(t)]
    if not chunks:
        raise ValueError("El PDF no tiene texto seleccionable. Parece escaneado: pásalo por un OCR antes.")
    vectors = embed([c for _, c in chunks], "passage")
    with db.connect() as con:
        doc = con.execute("INSERT INTO documents(name,pages) VALUES(?,?)", (name, len(pages))).lastrowid
        con.executemany("INSERT INTO chunks(document_id,page,text,vector) VALUES(?,?,?,?)",
                        [(doc, p, c, v.tobytes()) for (p, c), v in zip(chunks, vectors)])
    return {"id": doc, "name": name, "pages": len(pages)}


def search(query: str, k: int = 4) -> list[dict]:
    found = db.rows("SELECT d.name AS documento, c.page AS pagina, c.text AS texto, c.vector FROM chunks c JOIN documents d ON d.id=c.document_id")
    if not found:
        return []
    scores = np.stack([np.frombuffer(r.pop("vector"), np.float32) for r in found]) @ embed([query], "query")[0]
    # Coincidencia literal de una palabra rescata nombres propios con similitud baja ("Adam").
    words = {w for w in re.findall(r"\w{4,}", query.lower())} - STOP
    def relevant(i):
        return scores[i] >= MIN_SCORE or words & set(re.findall(r"\w{4,}", found[i]["texto"].lower()))
    return [found[i] for i in np.argsort(-scores) if relevant(i)][:k]

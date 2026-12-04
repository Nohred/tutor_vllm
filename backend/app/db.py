"""SQLite. Una conexión por operación: simple y segura entre hilos."""
import os, sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA = Path(os.getenv("TUTOR_DATA", Path.home() / "tutor-data"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, title TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '', summarized_to INTEGER NOT NULL DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,
  conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL, tools TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, name TEXT NOT NULL, pages INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY,
  document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page INTEGER NOT NULL, text TEXT NOT NULL, vector BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS quizzes(id INTEGER PRIMARY KEY, topic TEXT NOT NULL, questions TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS results(id INTEGER PRIMARY KEY,
  quiz_id INTEGER NOT NULL UNIQUE REFERENCES quizzes(id) ON DELETE CASCADE,
  correct INTEGER NOT NULL, total INTEGER NOT NULL, answers TEXT NOT NULL);
"""


@contextmanager
def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DATA / "tutor.db", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    with connect() as con:
        con.executescript(SCHEMA)


def rows(sql, *args):
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def run(sql, *args):
    with connect() as con:
        return con.execute(sql, args).lastrowid

#!/usr/bin/env bash
cd "$(dirname "$0")/../backend" && exec "$HOME/.venvs/tutor/bin/python" -m uvicorn app.main:app --host 127.0.0.1 --port 8080

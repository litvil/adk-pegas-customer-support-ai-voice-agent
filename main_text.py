"""Secondary text/debug entrypoint: ADK REST API + Dev Web UI."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app

ROOT_DIR = Path(__file__).resolve().parent
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))

app: FastAPI = get_fast_api_app(
    agents_dir=str(ROOT_DIR),
    web=True,
    allow_origins=["*"],
    host=HOST,
    port=PORT,
)


if __name__ == "__main__":
    # reload=False keeps PyCharm Debug attached to this process.
    uvicorn.run("main_text:app", host=HOST, port=PORT, reload=False)

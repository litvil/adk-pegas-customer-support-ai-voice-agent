"""Entrypoint: Pegas Bank Gemini Live voice & text WebSocket server."""

from __future__ import annotations

import os

import uvicorn

from pegas_agent.voice.server import create_app

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8001"))

app = create_app()


if __name__ == "__main__":
    uvicorn.run("main_pegas:app", host=HOST, port=PORT, reload=False)

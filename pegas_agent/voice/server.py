"""FastAPI WebSocket bridge for Pegas Bank Live Voice & Text support."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import InMemoryRunner
from google.genai import types

from pegas_agent.agents import build_pegas_agent
from pegas_agent.config import (
    INPUT_SAMPLE_RATE,
    get_live_model,
    get_live_voice,
)
from pegas_agent.gates import AGENT_ORCHESTRATOR, build_initial_state

logger = logging.getLogger("pegas-voice")

APP_NAME = "pegas-voice"
_LOG_FORMAT = "%(levelname)s:     %(name)s - %(message)s"
ROOT_DIR = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT_DIR / "static_pegas"


def build_speech_config(voice_name: str) -> types.SpeechConfig:
    """Build Live speech_config for a prebuilt voice name."""
    return types.SpeechConfig(
        voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                voice_name=voice_name
            )
        )
    )


class _StderrHandler(logging.StreamHandler):
    """StreamHandler that resolves sys.stderr at emit time."""

    def __init__(self) -> None:
        super().__init__()

    @property
    def stream(self):  # type: ignore[override]
        return sys.stderr

    @stream.setter
    def stream(self, value) -> None:
        pass


def configure_voice_logging() -> None:
    """Ensure INFO records on ``pegas-voice`` reach stderr."""
    voice_logger = logging.getLogger(APP_NAME)
    if not any(isinstance(h, _StderrHandler) for h in voice_logger.handlers):
        handler = _StderrHandler()
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        voice_logger.addHandler(handler)
    voice_logger.setLevel(logging.INFO)
    voice_logger.propagate = False


class NoCacheStaticFiles(StaticFiles):
    """StaticFiles wrapper setting Cache-Control: no-store."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-store"
        return response


def event_to_client_messages(event: Any) -> list[dict[str, Any]]:
    """Map one ADK live event to the JSON messages sent to the browser."""
    if getattr(event, "interrupted", False):
        return [{"type": "interrupted"}]
    if getattr(event, "turn_complete", False):
        return []

    messages: list[dict[str, Any]] = []
    author = getattr(event, "author", None)

    if not getattr(event, "partial", False):
        input_tx = getattr(event, "input_transcription", None)
        if input_tx and input_tx.text:
            messages.append(
                {
                    "type": "input_transcript",
                    "text": input_tx.text,
                }
            )
        output_tx = getattr(event, "output_transcription", None)
        if output_tx and output_tx.text:
            messages.append(
                {
                    "type": "output_transcript",
                    "text": output_tx.text,
                    "author": author,
                }
            )

    actions = getattr(event, "actions", None)
    transfer_target = getattr(actions, "transfer_to_agent", None)
    if transfer_target:
        messages.append(
            {
                "type": "agent_transfer",
                "from_agent": author,
                "to_agent": transfer_target,
            }
        )

    content = getattr(event, "content", None)
    if not content or not content.parts:
        return messages
    for part in content.parts:
        inline = getattr(part, "inline_data", None)
        if (
            inline
            and inline.data
            and inline.mime_type
            and inline.mime_type.startswith("audio/")
        ):
            if author == AGENT_ORCHESTRATOR:
                continue
            messages.append(
                {
                    "type": "audio",
                    "data": base64.b64encode(inline.data).decode(),
                }
            )
    return messages


def log_live_event(user_id: str, event: Any) -> None:
    """Log transcripts, tool calls, transfers, and control flags."""
    author = getattr(event, "author", None) or "unknown"
    prefix = f"user={user_id} agent={author}"
    if getattr(event, "interrupted", False):
        logger.info("%s interrupted", prefix)
    if getattr(event, "turn_complete", False):
        logger.info("%s turn_complete", prefix)
    if not getattr(event, "partial", False):
        input_tx = getattr(event, "input_transcription", None)
        if input_tx and getattr(input_tx, "text", None):
            logger.info('%s input="%s"', prefix, input_tx.text)
        output_tx = getattr(event, "output_transcription", None)
        if output_tx and getattr(output_tx, "text", None):
            logger.info('%s output="%s"', prefix, output_tx.text)
    get_calls = getattr(event, "get_function_calls", None)
    if callable(get_calls):
        for call in get_calls() or []:
            logger.info(
                "%s tool=%s args=%s",
                prefix,
                call.name,
                call.args,
            )
    get_responses = getattr(event, "get_function_responses", None)
    if callable(get_responses):
        for response in get_responses() or []:
            logger.info(
                "%s tool_result=%s %s",
                prefix,
                response.name,
                response.response,
            )


async def run_bridge(*coros) -> None:
    """Run coroutines concurrently; cancel remaining when one finishes."""
    tasks = [asyncio.ensure_future(c) for c in coros]
    try:
        done, _pending = await asyncio.wait(
            tasks, return_when=asyncio.FIRST_COMPLETED
        )
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.wait(tasks)
    first_error = None
    for task in tasks:
        if task.cancelled():
            continue
        exc = task.exception()
        if exc is not None and task in done and first_error is None:
            first_error = exc
    if first_error is not None:
        raise first_error


async def _send_error(websocket: WebSocket) -> None:
    """Best-effort brief error notice; ignore failures on a dead socket."""
    try:
        await websocket.send_text(
            json.dumps({"type": "error", "message": "Live session failed."})
        )
        await websocket.close(code=1011)
    except Exception:
        logger.debug("Could not notify client of error", exc_info=True)


def create_app() -> FastAPI:
    """Create the FastAPI application for Pegas Bank Live Voice support."""
    configure_voice_logging()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_voice_logging()
        yield

    app = FastAPI(title=APP_NAME, lifespan=lifespan)
    live_root_agent = build_pegas_agent(model=get_live_model())
    runner = InMemoryRunner(app_name=APP_NAME, agent=live_root_agent)

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok", "app": APP_NAME})

    async def start_agent_session(user_id: str):
        session = await runner.session_service.create_session(
            app_name=APP_NAME,
            user_id=user_id,
            state=build_initial_state(),
        )
        run_config = RunConfig(
            streaming_mode=StreamingMode.BIDI,
            response_modalities=["AUDIO"],
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            speech_config=build_speech_config(get_live_voice()),
        )
        live_request_queue = LiveRequestQueue()
        live_events = runner.run_live(
            user_id=user_id,
            session_id=session.id,
            live_request_queue=live_request_queue,
            run_config=run_config,
        )
        return live_events, live_request_queue

    async def agent_to_client(
        websocket: WebSocket,
        live_events,
        user_id: str,
    ) -> None:
        async for event in live_events:
            log_live_event(user_id, event)
            for message in event_to_client_messages(event):
                await websocket.send_text(json.dumps(message))

    async def client_to_agent(
        websocket: WebSocket,
        live_request_queue: LiveRequestQueue,
    ) -> None:
        while True:
            message = json.loads(await websocket.receive_text())
            msg_type = message.get("type")
            if msg_type == "audio":
                audio_bytes = base64.b64decode(message["data"])
                live_request_queue.send_realtime(
                    types.Blob(
                        mime_type=f"audio/pcm;rate={INPUT_SAMPLE_RATE}",
                        data=audio_bytes,
                    )
                )
            elif msg_type == "text":
                text_val = message.get("data") or message.get("text") or ""
                if text_val.strip():
                    live_request_queue.send_content(
                        types.Content(
                            role="user",
                            parts=[types.Part(text=text_val.strip())],
                        )
                    )

    @app.websocket("/ws/{user_id}")
    async def websocket_endpoint(
        websocket: WebSocket,
        user_id: str,
    ) -> None:
        await websocket.accept()
        logger.info(
            "Client %s connected (live_model=%s, live_voice=%s)",
            user_id,
            get_live_model(),
            get_live_voice(),
        )
        live_request_queue = None
        try:
            live_events, live_request_queue = await start_agent_session(user_id)
            await run_bridge(
                agent_to_client(websocket, live_events, user_id),
                client_to_agent(websocket, live_request_queue),
            )
        except WebSocketDisconnect:
            logger.info("Client %s disconnected", user_id)
        except Exception:
            logger.exception("Live session failed for client %s", user_id)
            await _send_error(websocket)
        finally:
            if live_request_queue is not None:
                live_request_queue.close()

    if STATIC_DIR.is_dir():
        app.mount(
            "/",
            NoCacheStaticFiles(directory=STATIC_DIR, html=True),
            name="static",
        )
    return app

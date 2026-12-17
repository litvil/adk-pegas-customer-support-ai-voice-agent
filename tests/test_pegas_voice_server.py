import base64
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from pegas_agent.gates import INITIAL_SESSION_STATE
from pegas_agent.voice import server
from pegas_agent.voice.server import (
    build_speech_config,
    create_app,
    event_to_client_messages,
)


def _event(**kwargs):
    defaults = {
        "interrupted": False,
        "turn_complete": False,
        "partial": False,
        "input_transcription": None,
        "output_transcription": None,
        "content": None,
        "actions": None,
        "author": "pegas_orchestrator",
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def _audio_part(data=b"\x01\x02", mime="audio/pcm;rate=24000"):
    return SimpleNamespace(
        inline_data=SimpleNamespace(data=data, mime_type=mime)
    )


def test_pegas_create_app_routes_and_health():
    app = create_app()
    paths = {route.path for route in app.routes}
    assert "/health" in paths
    assert "/ws/{user_id}" in paths

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["app"] == "pegas-voice"


def test_pegas_static_ui_served():
    assert server.STATIC_DIR.is_dir()
    client = TestClient(create_app())
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Pegas Bank" in resp.text
    assert client.get("/app.js").status_code == 200


def test_initial_session_state_is_seeded_for_mandatory_language():
    assert INITIAL_SESSION_STATE["language"] is None
    assert INITIAL_SESSION_STATE["auth_status"] == "UNVERIFIED"
    assert INITIAL_SESSION_STATE["active_workflow"] == "language_agent"


def test_event_to_client_messages_drops_orchestrator_audio():
    event = _event(
        author="pegas_orchestrator",
        content=SimpleNamespace(parts=[_audio_part(b"spoken-twice")]),
    )
    assert event_to_client_messages(event) == []

    specialist = _event(
        author="knowledge_agent",
        content=SimpleNamespace(parts=[_audio_part(b"spoken-once")]),
    )
    assert event_to_client_messages(specialist) == [
        {
            "type": "audio",
            "data": base64.b64encode(b"spoken-once").decode(),
        }
    ]


def test_event_to_client_messages_handles_barge_in_transcripts_and_transfers():
    assert event_to_client_messages(_event(interrupted=True)) == [
        {"type": "interrupted"}
    ]

    transfer_ev = _event(
        author="pegas_orchestrator",
        input_transcription=SimpleNamespace(text="English"),
        output_transcription=SimpleNamespace(text="How can I help you today?"),
        actions=SimpleNamespace(transfer_to_agent="intent_analyzer_agent"),
    )
    assert event_to_client_messages(transfer_ev) == [
        {"type": "input_transcript", "text": "English"},
        {
            "type": "output_transcript",
            "text": "How can I help you today?",
            "author": "pegas_orchestrator",
        },
        {
            "type": "agent_transfer",
            "from_agent": "pegas_orchestrator",
            "to_agent": "intent_analyzer_agent",
        },
    ]


class _FakeSession:
    id = "pegas_s1"


class _FakeSessionService:
    def __init__(self):
        self.created_kwargs = None

    async def create_session(self, **kwargs):
        self.created_kwargs = kwargs
        return _FakeSession()


class _FakeRunner:
    def __init__(self, events=None, wait_for_requests=0):
        self.events = events or []
        self.wait_for_requests = wait_for_requests
        self.session_service = _FakeSessionService()
        self.queue = None

    def run_live(self, *, live_request_queue, **kwargs):
        self.queue = live_request_queue
        return self._gen()

    async def _gen(self):
        for event in self.events:
            yield event
        import asyncio

        for _ in range(500):
            if self.queue._queue.qsize() >= self.wait_for_requests:
                return
            await asyncio.sleep(0.01)


def test_pegas_ws_seeds_initial_state_and_bridges_text_and_audio(monkeypatch):
    runner = _FakeRunner(
        events=[
            _event(
                output_transcription=SimpleNamespace(
                    text="Welcome to Pegas Bank!"
                )
            ),
            _event(
                author="knowledge_agent",
                content=SimpleNamespace(parts=[_audio_part(b"pcm_out")]),
            ),
        ],
        wait_for_requests=2,
    )
    monkeypatch.setattr(server, "InMemoryRunner", lambda **kw: runner)
    client = TestClient(create_app())

    with client.websocket_connect("/ws/caller1") as ws:
        assert ws.receive_json() == {
            "type": "output_transcript",
            "text": "Welcome to Pegas Bank!",
            "author": "pegas_orchestrator",
        }
        assert ws.receive_json() == {
            "type": "audio",
            "data": base64.b64encode(b"pcm_out").decode(),
        }
        ws.send_text(json.dumps({"type": "text", "data": "English"}))
        ws.send_text(
            json.dumps(
                {"type": "audio", "data": base64.b64encode(b"pcm_in").decode()}
            )
        )

    assert runner.session_service.created_kwargs is not None
    seeded = runner.session_service.created_kwargs["state"]
    assert seeded["language"] is None
    assert seeded["auth_status"] == "UNVERIFIED"
    assert build_speech_config("Aoede") is not None

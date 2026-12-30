# Pegas Bank Support Agent

Multi-agent [Google ADK](https://google.github.io/adk-docs/) customer-support assistant for **Pegas Bank**. The primary experience is a **browser voice & text assistant** on Gemini Live with mandatory language selection (`en`, `fr-CA`, `ru`), multi-intent task planning, Qdrant-backed RAG for public bank knowledge, 2-step MFA (PII + OTP), personal profile lookups, and branch appointment booking.

A secondary ADK REST API + Dev Web UI (`main_text.py`) is also included for text debugging. Mock customers, branches, and a fixed OTP replace real banking and SMS backends.

Live demo: [https://pegas-ai-cs.litv.ca/](https://pegas-ai-cs.litv.ca/)

![Pegas Bank customer support voice and text console](docs/pegas-adk-voice-agent.png)

## Quickstart (Docker Compose)

Docker Compose runs Qdrant, automatically syncs the Markdown knowledge base (`pegas_ingest`), and starts `pegas_agent`. All environment variables are declared directly in `docker-compose.yml` — no `.env` file is used.

```bash
export GOOGLE_API_KEY="your_api_key_here"
docker compose up --build
```

1. Open http://localhost:8001 and click **Start call** (allow the microphone) or type a message.
2. Health check: `GET http://localhost:8001/health`
3. Remote hosts require **HTTPS** for microphone access; `localhost` works over HTTP.

## Environment Variables

Neither `main_pegas.py` nor `main_text.py` loads `.env` files. Pass configuration via environment variables (or override defaults from your shell when running `docker compose up`):

| Variable | Default (`docker-compose.yml`) | Description |
|----------|--------------------------------|-------------|
| `GOOGLE_API_KEY` | *(required)* | Gemini API key (must be set in the host shell) |
| `GOOGLE_GENAI_USE_ENTERPRISE` | `0` | Set `1` to route via Vertex AI / Enterprise |
| `ADK_MODEL` | `gemini-3.8-flash` | Unary/text ADK model (code fallback: `gemini-3.5-flash-lite`) |
| `ADK_THINKING_LEVEL` | `LOW` | Text-model thinking level (`MINIMAL`, `LOW`, `MEDIUM`, `HIGH`, `NONE`) |
| `LIVE_MODEL` | `gemini-3.8-live` | Gemini Live streaming model |
| `LIVE_THINKING_LEVEL` | `NONE` | Thinking level for Live sessions |
| `LIVE_VOICE` | `Puck` | Prebuilt Gemini Live voice (`Puck`, `Charon`, `Kore`, `Fenrir`, `Aoede`, `Leda`, `Orus`, `Zephyr`) |
| `QDRANT_URL` | `http://qdrant:6333` | Qdrant REST URL (code fallback: `http://localhost:6333`) |
| `QDRANT_COLLECTION` | `pegas_bank_knowledge` | Qdrant collection name for bank docs |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | Gemini embedding model (768 dimensions) |
| `HOST` | `0.0.0.0` | Bind host (code fallback: `127.0.0.1`) |
| `PORT` | `8001` | Server port (`8000` for `main_text.py`) |

## Local Development (Without Docker for the App)

From the repository root:

```bash
uv sync --group dev
docker compose up -d qdrant
export GOOGLE_API_KEY="your_api_key_here"
```

Ingest the Markdown knowledge corpus into Qdrant (idempotent — inserts new docs, updates changed ones, skips unchanged ones, and removes deleted files):

```bash
uv run python -m pegas_agent.knowledge.ingest
```

Start the Gemini Live voice & text server:

```bash
uv run python main_pegas.py
```

Open http://127.0.0.1:8001.

### Secondary: ADK Text / Debug Server

```bash
uv run python main_text.py
```

- Web UI: http://127.0.0.1:8000
- OpenAPI / Swagger: http://127.0.0.1:8000/docs

### PyCharm Debug

1. Interpreter: project `.venv` (created by `uv sync --group dev`).
2. Run/Debug configuration: **Script path** = `main_pegas.py` (or `main_text.py`), **Working directory** = repository root, and add `GOOGLE_API_KEY` (plus any overrides) under **Environment variables**.
3. Both entrypoints run uvicorn with `reload=False` so the debugger stays attached.

### Postman / REST API (`main_text.py`)

1. `GET http://127.0.0.1:8000/list-apps` — expect `["pegas_agent"]`.
2. Create a session:

```http
POST http://127.0.0.1:8000/apps/pegas_agent/users/u_1/sessions/s_1
Content-Type: application/json

{}
```

3. Send a turn (reuse the same `userId` / `sessionId`):

```http
POST http://127.0.0.1:8000/run
Content-Type: application/json

{
  "appName": "pegas_agent",
  "userId": "u_1",
  "sessionId": "s_1",
  "newMessage": {
    "role": "user",
    "parts": [{ "text": "English" }]
  }
}
```

Use `/run_sse` for streaming, and inspect session state with `GET /apps/pegas_agent/users/u_1/sessions/s_1`.

### Alternate ADK CLI

```bash
adk web pegas_agent
adk run pegas_agent
adk api_server pegas_agent
```

## Mock Data

All customer lookups, OTP verification, and branch bookings use in-memory data in `pegas_agent/mocks/store.py`.

### Customers

| Customer ID | Name | Tier | DOB | Phone | Postal | Home Branch | Accounts (CAD) |
|-------------|------|------|-----|-------|--------|-------------|----------------|
| `pegas_cust_001` | Alex Rivard | Pegas Premier Gold | `1988-05-12` | `+1 416-555-0100` | `M5V 2T6` | `#101` | Everyday Chequing `$4,820.50`, HISA `$25,400.00`, Cashback Visa `-$340.25` (`$15,000` limit) |
| `pegas_cust_002` | Sam Nguyen | Pegas Classic Silver | `1992-11-23` | `+1 514-555-0199` | `H2X 1Y4` | `#202` | Everyday Chequing `$1,250.75`, HISA `$8,900.00` |

- **Mock OTP:** `123456` (via `sms` or `email`; any other code fails verification).

### Branches

| Code | Branch | Address | Hours |
|------|--------|---------|-------|
| `#101` | Pegas Bank Downtown Toronto | 100 King St W, Toronto, ON M5X 1A9 | Mon–Fri 9:00 AM–5:00 PM, Sat 10:00 AM–3:00 PM |
| `#202` | Pegas Bank Montreal Peel | 1250 Rene-Levesque Blvd W, Montreal, QC H3B 4W8 | Mon–Fri 9:00 AM–5:00 PM, Sat 10:00 AM–2:00 PM |
| `#303` | Pegas Bank North York Centre | 5000 Yonge St, North York, ON M2N 7E9 | Mon–Fri 9:30 AM–6:00 PM, Sat 10:00 AM–4:00 PM |

## Automated Tests & Linting

```bash
uv run pytest -v
uv run ruff check .
```

## Package Layout

- `docker-compose.yml` — runs `qdrant`, one-shot `pegas_ingest`, and `pegas_agent`
- `Dockerfile.pegas` — self-contained container image for `pegas_agent`
- `main_pegas.py` — primary Gemini Live voice & text WebSocket server (serves `static_pegas/`)
- `main_text.py` — secondary ADK REST API + Dev Web UI server
- `static_pegas/` — browser audio worklets and live voice/text client UI
- `pegas_agent/registry.yaml`, `pegas_agent/registry.py` — single source of truth for agents, intents, priorities, and gates
- `pegas_agent/agents/` — `pegas_orchestrator`, `language_agent`, `intent_analyzer_agent`, `task_planner_agent`, `knowledge_agent`, `mfa_agent`, `profile_agent`, `booking_agent`
- `pegas_agent/knowledge/` — Qdrant store, Gemini embeddings, chunker, sync planner, CLI ingest, and Markdown docs (`docs/*.md`)
- `pegas_agent/voice/server.py` — FastAPI WebSocket bridge (`/ws/{user_id}`, `/health`)
- `pegas_agent/config.py`, `pegas_agent/gates.py`, `pegas_agent/gates_callbacks.py`, `pegas_agent/planner.py` — runtime config, routing gates, and task queue planner
- `pegas_agent/mocks/store.py` — mock customers, OTP, branches, and appointments

## License

Released under the MIT License. Copyright (c) 2026 litvil.

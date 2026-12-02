# Laravel-FastAPI contract (v1)

The Python service implements the [OpenAPI definition](openapi.v1.yaml) for liveness, installed-model discovery, synchronous and streaming chat, and read-only source and barangay catalogs. FastAPI provides `/openapi.json` on loopback, and `backend/tests/test_llmrag_api.py` enforces route, field, and security parity with `docs/openapi.v1.yaml`. Laravel throttles browser requests and reports upstream failures without exposing internal details or tokens.

## Security & transport boundaries
- The browser talks only to Laravel (`main/`). FastAPI binds on loopback/local interfaces with no public CORS and no public Ollama exposure.
- `GET /api/v1/health` is liveness-only (`200 {"status": "ok"}`). All other endpoints (`GET /api/v1/models`, `POST /api/v1/chat`, `POST /api/v1/chat/stream`, `GET /api/v1/sources`, `GET /api/v1/locations/barangays`) require the server-only Bearer token (`SANDIG_SERVICE_TOKEN`).
- Laravel enforces CSRF, per-session serialization locks (`block(120, 10)` on chat routes), rate limits (`20/min` on `/chat` and `/chat/stream`; `30/min` on `/sources`, `/settings`, and delete routes), strict upstream payload validation, HTML escaping, and HTTPS-only link rendering.

## Model discovery (`GET /api/v1/models`)
- Returns `{default_model: string, models: [{name: string, size: int}]}` from local Ollama `/api/tags`, excluding embedding models (`*embed*`). Defaults to `SANDIG_CHAT_MODEL` (`llama3.1:8b`).

## Chat (`POST /api/v1/chat` and `POST /api/v1/chat/stream`)
- **Request fields:**
  - `message` (required, 1–4,000 non-whitespace chars), `conversation_id` (optional UUID), `barangay_id` (optional listed PSA code; unknown IDs return `422` on non-emergency routes), `language` (`en` | `fil` | `auto`, default `en` at raw API, `auto` from Laravel), `response_detail` (`brief` | `standard` | `detailed`, default `standard`).
  - `answer_mode`: `retrieval` (default) or `llm`. Retrieval returns the stored answer with `model: null`, `checked_at: null`, and `web_search_used: false` by default. It ignores history, GPS, and model parameters. Opt-in web search appends related links for eligible prompts without changing the answer or evidence status. On the NDJSON route, it emits one `token` between `meta` and `done`.
  - `allow_web_search` and `auto_web_search` (strict booleans, default `false` at raw API; Laravel defaults both to `false` in either mode and persists the composer switch in session).
  - `history` (optional list of up to 20 `{role: 'user'|'assistant', content}` turns; Laravel forwards up to the last 16 turns from the active session for local LLM memory).
  - Optional LM Studio-style parameters: `model`, `temperature` (`0.0–1.5`), `top_p` (`0.1–1.0`), `max_tokens` (`64–2048`), `num_ctx` (`1024–16384`), `system_prompt` (up to 2,000 chars).
  - Optional `location`: `{latitude, longitude, accuracy?}`. Sent by Laravel only for a single location-dependent request when the user grants browser geolocation permission; **never** persisted to Laravel session history or PostgreSQL.
- **Streaming format (`POST /api/v1/chat/stream`):** Returns `application/x-ndjson` lines:
  1. `{"type": "meta", "language": ..., "response_type": ..., "evidence_status": ..., "citations": [...], "web_search_used": ..., "checked_at": ..., "model": ...}`
  2. Zero or more `{"type": "token", "text": "..."}` chunks (live `<think>...</think>` blocks are stripped before emission)
  3. `{"type": "done", "answer": "..."}`
  - Laravel's `POST /chat/stream` emits an initial `{"type": "conversation", "id", "title", "url", "delete_url"}` event for real-time sidebar updates, proxies sanitized `meta`, `token`, and `done` events, and saves the completed turn to the session.
- **Deterministic routing & evidence semantics (document and provider paths apply only to Local AI):**
  - **Active emergencies (`emergency` / `emergency`):** Short-circuit immediately before retrieval, external calls, or Ollama (`web_search_used: false`, `model: null`).
  - **Explicit unrelated / prompt-injection (`refusal` / `out_of_scope`):** Deterministic refusal without web search or LLM invocation (`web_search_used: false`, `model: null`).
  - **Primary RAG (`preparedness` / `partially_supported`):** Semantic retrieval via ChromaDB + `qwen3-embedding:0.6b` enforces the strict browser publication gate (`ACTIVE`, `chat_language == language`, `jurisdiction == 'philippines'`, requested `hazard` in `hazards`), with PostgreSQL lexical fallback (`rag_chat_evidence.py`). Because generated prose is not claim-level verified, LLM answers grounded in indexed documents are labeled `partially_supported` (`supported` remains reserved).
  - **Live supplementary weather / USGS (`live_update` / `partially_supported`):** Weather prompts query **Open-Meteo** (`api.open-meteo.com`) when `SANDIG_ENABLE_WEATHER=true`, rounding any shared GPS coordinates to 2 decimal places (`~1.1 km`) or using Baguio's fixed reference point (`16.4023, 120.5960`) when no GPS is provided. `Recent USGS earthquake reports` queries USGS when `SANDIG_ENABLE_USGS=true`. Both are separate from the Web search toggle and never replace official PAGASA/PHIVOLCS warnings.
  - **Unverified local hazard claims & official warning requests (`hazard_assessment` / `insufficient_evidence`):** Skip web search (`web_search_used: false`), inject a mandatory safety-limitation prompt prohibiting local safety or active-warning claims, and direct users to PHIVOLCS, PAGASA, or Baguio City DRRMO.
  - **Supplementary web search (`web_search` citations):** When enabled and eligible, `external.py` sends up to 200 characters of trimmed query text to **Brave Search** (if `SANDIG_BRAVE_SEARCH_KEY` is configured) or **Wikipedia** (`en.wikipedia.org` / `tl.wikipedia.org`, free fallback). Coordinates and chat history are never sent to web search. Web search links never upgrade `evidence_status` (absent-corpus replies remain `insufficient_evidence`) and are displayed under `Related links (not evidence for this answer)`.
  - **Greetings / thanks (`general_information` / `not_applicable`):** Skip web search and render without an evidence warning banner.
  - **Offline Ollama fallback:** If Ollama is unreachable, `fallback_when_ollama_offline()` returns live weather context, a matching PostgreSQL excerpt, bundled offline `rag_curated_answers.py` (for narrowly matched go-bag/landslide prompts), or an explicit Ollama-offline notice.

## Catalogs (`GET /api/v1/locations/barangays` and `GET /api/v1/sources`)
- `GET /api/v1/locations/barangays` returns `{barangays: [{id, name}], source: {publisher, url, as_of}}` from the pinned local PSA snapshot (129 Baguio barangays, `2025-07-31`), without PostgreSQL or internet access. No geometry or hazard classifications are returned.
- `GET /api/v1/sources` lists active, approved, unexpired source metadata in stable `source_id` order with opaque HMAC-signed continuation cursors (`422` on tampered cursor, `503` if configured DB is unreachable, empty list if `SANDIG_DATABASE_URL` is blank).

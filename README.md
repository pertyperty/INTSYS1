# SANDIG

SANDIG is a local-first disaster preparedness prototype for Baguio City. It is **not** an official government service, an emergency responder, or a disaster prediction/warning system.

### What works today (local prototype)
- **Default: RAG — retrieval only, with web search off.** FastAPI matches questions against the [English/Filipino answer dictionaries](backend/data/answers/) and returns stored text and citations. No Ollama, embeddings, external search, location forwarding, or live feeds. See the [dictionary editor and demo guide](docs/guides/10-curated-answers.md).
- **Optional Local AI streaming chat:** Choose **Local AI — LLM generation** in Model & settings to opt in. Laravel (`main/`, port `8000`) proxies live NDJSON token streams from FastAPI (`backend/`, port `8001`) backed by local **Ollama** (default **`llama3.1:8b`**, switchable in the UI to installed chat models like `gemma3:4b` or `qwen3:4b` with tunable temperature, top-P, max tokens, context window, and optional system prompt).
- **Deterministic safety guardrails:** Active life-threatening emergencies (`911`, shaking, structure fire, flooding, trapped) short-circuit immediately without LLM latency or external calls. Explicit prompt-injection and unrelated coding/shopping requests return deterministic `out_of_scope` refusals. Unverified local safety claims and current official warning requests receive explicit limitation prompts and direct users to PHIVOLCS, PAGASA, or Baguio City DRRMO.
- **Local AI: approved-document RAG and live supplementary sources.** Approved, active, unexpired Philippine documents published in PostgreSQL + ChromaDB (`qwen3-embedding:0.6b`) are prioritized and cited (labeled `partially_supported` for generated prose). Live **Open-Meteo** weather estimates (and optional server-enabled **USGS** earthquake feeds) supplement answers without replacing PAGASA/PHIVOLCS.
- **Web search is opt-in in either mode.** For eligible questions, search sends up to 200 characters of trimmed query text to **Brave Search** (if configured) or **Wikipedia** (free fallback). In RAG mode it adds related links without changing the stored answer or its evidence status.
- **Local AI: session memory and optional browser GPS.** Up to 16 prior turns from the active browser session are forwarded to local Ollama for conversation memory (sessions are isolated, bounded, and deletable). Browser GPS is optional and permission-gated: if granted on a location-dependent prompt, coordinates rounded to 2 decimal places (~1.1 km) may be sent to Open-Meteo for that single weather estimate and are never stored in chat history.
- **Unified UI & offline fallback:** Chat and the read-only **Approved sources** catalog share the same sidebar shell. If local Ollama is offline, FastAPI degrades safely to PostgreSQL excerpts or offline `rag_curated_answers.py` checklists.
- **Intentionally deferred:** Phase 6 Baguio GIS hazard-zone polygon/raster layers (not ingested or classified from JPGs), machine-readable PHIVOLCS/PAGASA official alert connectors, and public internet deployment.

### Documentation
- [Codebase and architecture map (presentation reference)](docs/project-map.md)
- [Implementation status and pre-deployment review](docs/implementation-status.md)
- [Architecture and implementation sequence](docs/architecture.md)
- [API contract](docs/api-contract.md) & [OpenAPI v1 spec](docs/openapi.v1.yaml)
- [Source and provider review](docs/data-sources.md) & [Risk register](docs/risk-register.md)
- [Windows quickstart: database, backend and browser](docs/guides/01-getting-started.md)
- [Document intake, approval and retrieval](docs/guides/02-document-ingestion.md)
- [Model management](docs/guides/03-model-management.md), [Location & deferred GIS](docs/guides/04-gis-data-integration.md), [External APIs](docs/guides/05-external-api-integrations.md)
- [Testing, evaluation and manual acceptance checks](docs/evaluation.md) & [Testing guide](docs/guides/06-testing-and-evaluation.md)
- [Local demonstration and recovery](docs/guides/07-deployment-and-maintenance.md), [Admin workflows](docs/guides/08-administrator-workflows.md), and [Easy operator cheat sheet](docs/guides/09-easy-operator-cheat-sheet.md)

## Prepare Laravel on Windows

From the repository root in PowerShell:

```powershell
Set-Location main
composer install --no-interaction
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item .env.example .env
    php artisan key:generate
}
npm.cmd ci --ignore-scripts
npm.cmd run build
php artisan test
```

Follow the [quickstart](docs/guides/01-getting-started.md) to configure sessions and start both services for local or trusted ZeroTier testing. Install Ollama models only for Local AI or document indexing. Keep `APP_DEBUG=false`, follow the guide's firewall restrictions, and do not regenerate an existing `APP_KEY`.

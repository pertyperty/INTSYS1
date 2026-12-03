# SANDIG project map

This map describes the **Document RAG revision**. Use the [README](../README.md) to run it, [architecture](architecture.md) for the request flow, [final presentation guide](final-presentation.md) for the demonstration, and [validation](validation.md) for actual checks and limitations. Older phase reports and PostgreSQL guides are explicitly historical.

## The three answer paths

| Path | Role | Inputs used for an ordinary question |
| --- | --- | --- |
| **Document RAG — default** (`rag`) | Retrieve private source passages and generate a cited answer locally | Current question, local PDF pages or worksheet rows, local embeddings, embedded Chroma, selected local chat model |
| **Local AI — optional** (`llm`) | Conversational assistance with the existing supplementary-provider features | Current question, bounded session history, model settings, eligible optional providers and permission-gated GPS |
| **Legacy dictionary** (explicit API `retrieval`) | Return reviewed stored wording for compatible requests | JSON prompt aliases and reviewed answers; this is not the default document RAG pipeline |

Deterministic safety routing runs before generation. The web switch is independent and Off by default in the browser. In Document RAG, web links are supplementary and retrieved private passages are not supplied to the search provider. Questions seeking current warnings, an open shelter, or property/route safety cannot be answered from historical planning references.

## Document RAG in two stages

**Ingestion:** `scripts/sandig.py index` reads the private manifest. `rag_local.py` extracts PDF pages or the XLSX `Barangays` sheet, retains source identifiers and page/row locators, creates 320-word chunks with 60-word overlap within each page or row, obtains local embeddings, and publishes an embedded Chroma index. Source and embedding fingerprints detect changes that require rebuilding.

**Question answering:** Laravel sends the question to FastAPI. After safety/scope checks, the backend embeds the question, retrieves relevant local passages, and asks the local chat model to answer using those references. Document RAG waits for the complete answer and validates completion/citation markers before exposing it. Generated guidance is labeled **Partially supported**; citation validity does not prove every claim correct. Missing evidence or unavailable components produce a clear limitation, not an invented answer.

The default models are `qwen3-embedding:0.6b` for embeddings and `qwen2.5:3b` for answers. Model selection is available for both browser modes. Indexing does not train or fine-tune either model.

## Folder map

| Location | Responsibility |
| --- | --- |
| `scripts/` | Local setup, readiness checks, indexing, and coordinated server startup/shutdown |
| `backend/sandig/` | FastAPI contract, safety routing, document retrieval, Ollama calls, provider adapters, and retained legacy tools |
| `backend/tests/` | Synthetic regression fixtures and opt-in integration checks |
| `backend/data/` | Unified tracked data folder: `policy_safety.json`, `roster_baguio_barangays.tsv`, and `source-downloads/` (indexed PDFs, page-text sidecars, XLSX workbook, supplementary national archives, stored Q&A dictionaries `dictionary/dict_*.json` & `ref_*.pdf`, maps, manifest, and provenance) |
| `main/` | Laravel gateway, Blade/JavaScript interface, session history, settings, and feature tests |
| `private/index/` | Default private embedded Chroma index and state; excluded from Git |
| `docs/` | Current reference guides and clearly labeled historical records |

The local setup uses **SQLite for Laravel scaffolding and file-backed sessions/cache**. It does not require PostgreSQL for Document RAG. The backend service token is shared between the root and Laravel environment files and remains server-side.

## Files used by the current application

| File | What to know during a review or presentation |
| --- | --- |
| [`scripts/setup.py`](../scripts/setup.py) | Installs dependencies, preserves/synchronizes local credentials, prepares SQLite and file sessions/cache, builds assets, downloads model tags, and indexes the tracked knowledge inputs |
| [`scripts/sandig.py`](../scripts/sandig.py) | `doctor` checks local prerequisites/index state; `index` rebuilds private knowledge; `start` launches loopback FastAPI and Laravel and stops their process trees on exit |
| [`rag_local.py`](../backend/sandig/rag_local.py) | Private manifest validation, PDF/XLSX extraction, page/row chunks, embedding fingerprints, Chroma retrieval, source metadata, and readiness status |
| [`rag_knowledge_views.py`](../backend/sandig/rag_knowledge_views.py) | Deterministic hazard-map and complete barangay worksheet lookup views |
| [`llm_rag_api.py`](../backend/sandig/llm_rag_api.py) | API authentication and request validation, default `rag` mode, deterministic routing, mode-specific context, chat/stream responses, source catalog, and knowledge status |
| [`llm_rag_chat.py`](../backend/sandig/llm_rag_chat.py) | Installed-model listing, Ollama requests, immutable grounding/safety instructions, generation options, citation/completion validation, and optional Local AI generation |
| [`llm_ollama.py`](../backend/sandig/llm_ollama.py) | Local loopback Ollama URL validation and local-model residency checks |
| [`llm_rag_safety.py`](../backend/sandig/llm_rag_safety.py) and [`policy_safety.json`](../backend/data/policy_safety.json) | Shared language, scope, hazard, and emergency routing rules |
| [`llm_rag_external.py`](../backend/sandig/llm_rag_external.py) | Optional Brave/Wikipedia search and Local AI weather/earthquake provider adapters |
| [`llm_rag_locations.py`](../backend/sandig/llm_rag_locations.py) and [`roster_baguio_barangays.tsv`](../backend/data/roster_baguio_barangays.tsv) | Barangay roster metadata and name recognition; not a parcel-safety or geographic-boundary model |
| [`ChatController.php`](../main/app/Http/Controllers/ChatController.php) | Server-side API requests, readiness/model loading, stream event validation, citation normalization, and completion under the session lock |
| [`ConversationStore.php`](../main/app/Services/ConversationStore.php) | Bounded session conversations/preferences and cancelable pending stream tokens; prior turns are forwarded only in Local AI |
| [`SourceCatalogController.php`](../main/app/Http/Controllers/SourceCatalogController.php) | Read-only knowledge-source metadata and safe source links |
| [`web.php`](../main/routes/web.php) | Chat, history, settings, deletion, and source routes with session locks and separate throttling groups |
| [`chat.blade.php`](../main/resources/views/chat.blade.php) / [`app.js`](../main/resources/js/app.js) | Mode/web controls, readiness, composer, completed history, stream failure states, PDF/row citations, and optional location/map tools |
| [`sources.blade.php`](../main/resources/views/sources.blade.php) / [`sources.js`](../main/resources/js/sources.js) | Knowledge catalog, local/historical/unverified labels, page counts, filtering, and mobile keyboard drawer |

## Private knowledge and its limits

The XLSX reader loads the actual `Barangays` worksheet with `openpyxl`; it does not use a fixed text snapshot as a substitute for workbook updates. Each record retains its row number, source/qualification columns, and provisional status. Formula cells require saved cached results. Recalculate and save in Excel or LibreOffice before rebuilding an affected workbook.

PDF citations use the original PDF's one-based page index. Reviewed sidecar text must keep those page numbers. Worksheet citations use a section/row locator with no invented PDF page. Metadata and excerpts remain visibly qualified when a source is historical, private, local, or unverified.

The reference map and supplied worksheet do not implement a GIS intersection or certify an entire barangay or property. Typed coordinates or coordinates repeated in an answer can remain in saved text even though GPS fields are excluded from chat storage. See the current [location guide](guides/04-gis-data-integration.md) and interface privacy disclosure.

## Retained advanced and historical components

| Component | Scope |
| --- | --- |
| `rag_catalog.py`, `rag_index.py`, `rag_chat_evidence.py` | Shared source/embedding types plus the older PostgreSQL publication and retrieval workflow |
| `rag_source_cli.py`, `rag_operator_wizard.py` | Advanced PostgreSQL source lifecycle tooling; not the private PDF/XLSX importer |
| `rag_curated_answers.py`, `backend/data/source-downloads/dictionary/`, `Modelfile` | Reviewed dictionary compatibility/fallback material and optional prompt-authoring aid; dictionary lookup is not document RAG |
| `llm_rag_smoke.py`, `llm_benchmark.py` | Earlier operator probes and model-comparison tooling; old results do not establish current model accuracy or latency |

See the [historical PostgreSQL ingestion guide](guides/legacy-postgresql-ingestion.md), [historical implementation log](implementation-status.md), and [historical evaluation record](evaluation.md) only when investigating those earlier paths. Current pass counts and real-model observations belong in [validation](validation.md), not in this map.

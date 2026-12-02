# Laravel–FastAPI contract (v1)

[openapi.v1.yaml](openapi.v1.yaml) is the machine-readable contract. The backend exposes the same schema at `/openapi.json`; automated tests compare routes, fields, required properties and authentication. The default answer mode is **`rag`**.

## Endpoints and authentication

The browser calls Laravel. FastAPI is a loopback service with a server-only `SANDIG_SERVICE_TOKEN`; the token must match the Laravel setting. `/api/v1/health` is public liveness. All other application API routes require `Authorization: Bearer <token>`.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/health` | Liveness only: `{"status":"ok"}`. It does not assert model/index readiness. |
| `GET /api/v1/knowledge/status` | Local manifest, index freshness, configured model availability and counts. |
| `GET /api/v1/knowledge/maps/{map_id}` | One of the six allowlisted original map images; private/no-store. |
| `GET /api/v1/knowledge/documents/{source_id}` | A manifest-listed PDF or XLSX original; private/no-store. |
| `GET /api/v1/models` | Verified installed local chat models, excluding embedding and cloud/remote models, and default model. |
| `POST /api/v1/chat` | Complete structured response. |
| `POST /api/v1/chat/stream` | NDJSON response. RAG prose is buffered until validated. |
| `GET /api/v1/sources` | Paginated source metadata, including private local and provisional worksheet sources. |
| `GET /api/v1/locations/barangays` | Pinned 129-name roster; no geometry or hazard classifications. |

Readiness returns `status`, `ready`, `message`, `document_count`, `indexed_documents`, `chunk_count`, `embedding_model`, `chat_model`, `historical` and `confidential`. Failure states distinguish missing/invalid manifests, missing/stale indexes and unavailable models. The response exposes no filesystem paths or raw source text. A ready result means the prerequisites are available; a cited live answer is still required for demonstration acceptance.

## Chat request

| Field | Meaning |
| --- | --- |
| `message` | Required nonblank string, up to 4,000 characters. |
| `answer_mode` | `rag` by default; optional `llm`; explicit legacy `retrieval`. |
| `language` | `en`, `fil` or `auto`. Raw API default is `en`; Laravel requests `auto`. |
| `response_detail` | `brief`, `standard` (default) or `detailed`. RAG retrieves up to 4, 4 or 5 passages. |
| `allow_web_search`, `auto_web_search` | Strict booleans; both default false. The browser exposes one independent switch. |
| `conversation_id` | Optional UUID used by the gateway. |
| `barangay_id` | Optional listed identifier; invalid IDs receive 422 outside emergency short-circuits. |
| `history` | Up to 20 user/assistant turns; Laravel forwards at most 16 and only in Local AI mode. |
| `model` | Optional installed chat-model name; default `qwen2.5:3b`. |
| `temperature`, `top_p` | Optional generation settings: 0–1.5 and 0.1–1.0. Exact-quote RAG fixes temperature at zero. |
| `max_tokens`, `num_ctx` | Optional 64–2,048 output tokens and 1,024–16,384 context tokens for Local AI. Quote selection uses a fixed 64-token budget for span IDs and at least 8,192 context tokens. |
| `system_prompt` | Optional style preference, up to 2,000 characters; cannot replace the invariant source/safety rules. |
| `location` | Optional latitude, longitude and accuracy. Used only for a single consented Local AI request; never persisted in conversation history. |

Document RAG ignores history and location as evidence. Explicit dictionary mode ignores generation parameters. The schema forbids unknown fields.

The browser composer submits an optional `answer_mode` (`rag` or `llm`) with both normal form and streaming requests. The Laravel gateway validates it before saving preferences, uses the selected mode for that same request, and includes history/location only when that mode is `llm`. Omitting the field preserves the saved mode for older clients. The independent `web_off` preference sets both upstream search booleans together, so switching modes cannot leave a second search flag enabled accidentally.

## Responses and evidence status

Every completed answer includes `answer`, `language`, `response_type`, `evidence_status`, `citations`, `web_search_used`, `checked_at` and nullable `model`. Rich evidence arrays default to empty: `source_quotes`, `maps`, and `worksheet_results`.

| Result | Response type / evidence status |
| --- | --- |
| Validated model-selected source quotations | `preparedness` / `partially_supported` |
| Supplied reference map or provisional workbook lookup | `hazard_assessment` / `partially_supported` |
| Missing/insufficient evidence or rejected generation | `refusal` / `insufficient_evidence` |
| Historical sources cannot establish current local safety | `hazard_assessment` / `insufficient_evidence` |
| Explicit unrelated task | `refusal` / `out_of_scope` |
| Matched active emergency | `emergency` / `emergency` |
| Greeting/thanks | `general_information` / `not_applicable` |

`checked_at` is null for local references; index time and webpage retrieval date are not observations of current hazards. The model selects source span IDs in completed structured JSON. Invalid, repeated or out-of-range IDs reject the entire result. The backend assembles the original text, citation indices and contained search phrases and checks them against whitespace-normalized source passages; it does not accept rewritten quotation text from the model. Exact text can still be irrelevant, incomplete or dated, so the result remains partially supported.

`source_quotes` contains at most four objects with `citation` (one-based), `text` (at most 1,200 characters/100 words), and `search_text` (at most 240 characters/24 words). Source-language spelling and punctuation are retained even when the surrounding interface is Filipino. The browser provides copy buttons and a local PDF-page link.

`maps` contains up to six objects with a fixed `id`, `title`, `alt`, and `note`. Valid IDs are `landslide`, `seismic`, `sinkhole`, `forest-fire`, `physical-environmental`, and `fault-lines`. A map result does not invent a document citation or infer a barangay classification from pixels.

`worksheet_results` contains up to 129 records with `barangay`, actual `row`, `hazard`, qualified `value`, `note`, `source_id`, and one-based `citation`. Structured queries scan the current XLSX directly and can return all matching rows; nearest-neighbor retrieval is not treated as a complete filtered list. Class filters match the recorded class, not words such as “low confidence,” and preserve uncertainty. Named-area results are records from the provisional worksheet, not a safety determination.

Citation fields include `kind`, `source_id`, `version`, `title`, `publisher`, optional HTTPS `url`, `page`, `section`, `publication_date`, `observed_at`, `passage`, `historical`, `confidential`, `source_type`, `verification_status` and `source_note`. PDF pages are one-based physical PDF pages. Workbook citations use `section: "Barangays row N — Name"` with `page: null`. Workbook status is forced to `unverified`; importing a worksheet cannot turn it into an approved hazard assessment.

Web links have `kind: web_search` and remain supplementary. Enabling web search in RAG sends only the original question to the provider; retrieved private passages are not sent. Search results do not replace local evidence or upgrade its status.

## NDJSON lifecycle

FastAPI emits:

1. `{"type":"meta", ...validated response metadata...}`
2. One or more `{"type":"token","text":"..."}` events
3. `{"type":"done","answer":"..."}`

Document RAG performs quote selection and validation first, then sends its completed answer through this transport. Rich evidence is carried in the `meta` event and retained on reload. Structured map/worksheet responses use the same contract without model inference. Local AI can stream progressively. A Local AI failure after partial output emits `error` and no successful `done`; a partial response is not stored as a completed exchange. Model output ending without an explicit completion is an error.

Laravel also emits a provisional `conversation` event containing the conversation identifier and URLs. The browser commits navigation/sidebar state only after successful completion. The gateway requires valid metadata before tokens and an explicit terminal `done` before saving. It reloads the latest session under a lock and checks the pending stream token before recording the exchange; a deleted conversation or canceled stream cannot be restored by a late response.

Laravel sanitizes metadata rather than forwarding arbitrary upstream fields, escapes text, renders only HTTPS citation links, and preserves source locators and provisional flags on reload. An upstream HTML/JSON error, malformed stream or missing completion returns a visible error instead of a success-shaped answer.

## Catalogs and route controls

The source catalog combines local manifest metadata with any separately configured legacy PostgreSQL sources. Metadata is sorted by source ID and paginated with HMAC-signed cursors; malformed cursors return 422. Official online supplements retain HTTPS source URLs and retrieval dates. Private originals are available only through the authenticated backend and the loopback-only Laravel `/knowledge/documents/{source}` and `/knowledge/maps/{map}` proxies. These routes validate identifiers, MIME types and byte ranges, reject redirects and use no-store headers. They do not expose arbitrary filesystem paths or public static copies. Local index unavailability is shown separately from the existence of manifest metadata.

The gateway validates at most 160 citations and preserves row/quote citation indices. Rich metadata is bounded to 1 MiB; conversation history has a 4 MiB budget that evicts older complete exchanges. A partially-supported map response may have no textual citation only when validated map metadata is present. Document RAG uses a 210-second upstream timeout and 240-second PHP/route lock; the private quote selector has a 180-second read timeout. Local AI retains its shorter 90/120-second request timeouts.

The barangay roster is a pinned PSA-name snapshot dated 2025-07-31. It identifies names only and must not be interpreted as current geographic boundaries or a hazard dataset.

Laravel uses CSRF, session serialization and separate throttle groups: chat submissions are limited to 20/minute; settings, deletion and source-page routes each have their own 30/minute group. The default launcher keeps Laravel, FastAPI and Ollama on loopback. See [architecture](architecture.md) for data boundaries and [validation](validation.md) for tested behavior and limits.

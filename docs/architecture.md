# SANDIG architecture

**Document RAG is the default.** Laravel owns the browser, sessions and gateway. FastAPI owns safety routing, local retrieval, model-selected quotations and source metadata. The knowledge pack combines supplied references with verified supplementary references. Tracked inputs live in `backend/data/source-downloads/` and arrive with a clone; each machine builds its untracked index in `private/index/`. This presentation workflow does not require PostgreSQL.

The default document answer contains exact source spans selected by a local language model, with page or row citations and a copyable search phrase. It does not ask the model to write a general explanatory answer. Static limitations and historical/provisional notices accompany the quotations.

## The document RAG path

```mermaid
flowchart TD
    A["Local PDFs and editable workbook"] --> B["Extract pages and rows; create chunks"]
    B --> C["Local embedding model"]
    C --> D["Embedded Chroma index"]
    Q["Eligible document question"] --> E["Source intent and question embedding"]
    E --> F["Hybrid passage ranking"]
    D --> F
    F --> G["Local model selects exact quotations"]
    G --> H["Validate completion, JSON and exact text"]
    H --> I["Quotations, locators and search phrases"]
```

Emergency, current-safety and scope checks run before this path. Fixed map viewing and complete worksheet filters are separate deterministic features, described below; they do not pass through the diagram's vector retrieval and model-selection stages.

### Inputs, extraction and publication

[rag_local.py](../backend/sandig/rag_local.py) validates the manifest, confines source paths to the knowledge folder, and checks optional source-file hashes. The default manifest is `backend/data/source-downloads/manifest.json`; `SANDIG_KNOWLEDGE_MANIFEST` and `SANDIG_LOCAL_INDEX_DIR` can override the input manifest and index directory. Source metadata includes identity, title, publisher, version, historical/confidential flags, and optional public source URL and verified retrieval date. Those fields preserve attribution; a public URL is not a current-warning feed.

PDF extraction retains one-based **physical PDF page numbers**, which can differ from page numbers printed on the page. A reviewed page-text sidecar can provide reproducible extraction; otherwise pypdf extracts the original PDF. Sidecar text must represent the original page, not an operator-written summary presented as a quotation. Scanned pages may require reviewed OCR.

The workbook reader opens the actual XLSX file and the configured `Barangays` sheet. It preserves each row's literal values, uncertainty and source notes. Other tabs are not indexed again as duplicate evidence. A formula requires a saved cached result; the importer does not evaluate formulas or macros. Worksheet citations retain their real sheet/row locator and have no invented PDF page.

Chunks contain at most **320 whitespace-separated words with 60 words of overlap**. They never cross PDF pages or worksheet rows. This is a practical baseline for bounded context and traceable citations, not a measured optimum for every document.

Local Ollama runs `qwen3-embedding:0.6b`. Its installed model digest contributes to the embedding identity. Chroma runs as an embedded library with cosine distance, telemetry disabled and `embedding_function=None`; SANDIG provides the vectors. There is no separate Chroma HTTP server or automatic default embedding-model download.

Ingestion holds a local lock and builds a new collection. Exact unchanged passage text can reuse vectors only from the last complete published collection with matching embedding identity and chunk settings. Missing or corrupt caches trigger fresh embedding. Source fingerprints and the installed embedding model are checked again before an atomic `state.json` replacement. A failed build leaves the previous published state intact. Changed sources or configuration require reindexing. CLI progress reports counts, not private passages.

### Hybrid retrieval

Retrieval combines **BM25 lexical relevance and semantic vector similarity**. It reads only records belonging to the active manifest and uses a bounded candidate union. Lexical matching can recover an exact topic even when its vector is not a near neighbor; the cosine-distance threshold applies to semantic candidates, not to every possible lexical result.

Source intent is derived from manifest titles, IDs and filenames, with common document abbreviations. A confident explicit document request restricts the corpus. Ambiguous topic wording gives a softer preference instead. Matched source-name terms are removed from topical scoring so a cover repeating the title does not outrank an interior passage answering the question. Passage coverage, short-title/contents penalties and small generic expansions such as purpose/goal/objective contribute to ranking. These are documented retrieval heuristics, not a learned relevance guarantee.

Named worksheet rows are matched using their identity rather than whichever row has the closest vector. A bounded next-page continuation can accompany a leading PDF passage; it remains a separate citation with its own page number. The normal RAG context contains up to **4 passages for brief or standard answers and 5 for detailed answers**. Complete workbook lists use the deterministic table path, never an arbitrary handful of nearest rows.

### Exact quotation selection

[llm_rag_chat.py](../backend/sandig/llm_rag_chat.py) first splits the retrieved source passages into deterministic candidates at sentence boundaries where possible. Long sentences use windows of at most 80 words and 1,200 characters with at most 12 words of overlap. Each candidate has an ID tied to its original passage and citation. For a worksheet, retrieval also reads literal text cells from the exact cited row. Only a cell value contained in the indexed passage is eligible; a quote cannot stitch together column labels and multiple cells. The copyable worksheet search phrase must also occur literally within that original cell. Repeated identical candidates are deduplicated. Numeric and lettered list labels do not terminate the preceding sentence. Titles, source notes and application instructions receive no selectable IDs. A second question-aware ranking pass prioritizes topical wording and answer-bearing list structure, then offers at most 6 candidates within 600 source words in a flat ranked prompt.

The local `qwen2.5:3b` model receives the question and numbered source spans as untrusted reference data. It returns only `{"quote_ids": [...]}`, selecting at most four unique IDs. Direct fact and definition questions use a one-span limit. Explicit definitions offer defining clauses rather than repeated labels; simple counted lists offer complete matching enumerations. For a question with multiple recognized parts, the selector reserves separate explanatory candidates and checks that the selected set covers those parts. It is instructed to select evidence that answers the question, rather than merely repeating a matching topic word, and to return an empty list when no suitable answer exists. Other verified installed local chat models remain selectable; custom style preferences remain subordinate to the source and safety rules.

The backend requires a completed JSON response with valid, unique IDs. It then inserts the corresponding original text and derives a search phrase from its first 8–12 words, or fewer when the phrase/character limits require it. It verifies the assembled quotation as an exact case-sensitive substring of the cited passage after whitespace normalization. Each final quote fits 1,200 characters/100 words and each search phrase fits 240 characters/24 words. Source spelling, punctuation and language are preserved, including for Filipino questions. The model never has to copy or rewrite the source wording.

Selection uses temperature zero, at least 8,192 context tokens and a fixed 64-token output budget for IDs. The private quote call has a bounded 180-second read timeout for CPU execution. Actual latency depends on hardware, loaded models and retrieved context.

**Exact matching establishes wording in indexed text, not relevance, completeness or current truth.** A model can still select an unhelpful fragment or omit needed context. Extraction/OCR can also differ from the original PDF's searchable text. The UI retains `partially_supported`; a reader should open the cited physical page, search the phrase and compare the surrounding wording. Historical assignments can answer what a document says about a role without confirming its current holder.

RAG waits for full validation before emitting successful answer text through NDJSON. Invalid or repeated IDs, malformed JSON, truncated output and an empty evidence selection produce a clear refusal/unavailable result. Structural guards reject incomplete counted lists or missing recognized question parts. Only model-selected text can be retained or reordered; the application does not insert an unselected candidate as a fallback. These conservative rules do not verify every kind of semantic completeness and can cause an otherwise answerable question to be declined. There is no fallback that presents an unselected retrieved passage or uncited model prose as a successful answer. This is extractive RAG: the model makes a question-dependent evidence selection after retrieval, and the final wording comes directly from the source.

## Deterministic companion features and other modes

[rag_knowledge_views.py](../backend/sandig/rag_knowledge_views.py) handles explicit map and worksheet requests before ordinary document RAG. These features are useful source views, and the interface does not describe them as model-generated vector answers.

| Feature | Actual behavior |
| --- | --- |
| PDF/document RAG (`rag`) | Hybrid retrieval followed by local model selection and validation of exact quotations. This is the default document-answer path. |
| Worksheet class filter | Reads all records from the actual XLSX sheet, applies the requested single-class filter, and returns the matching rows with literal values and qualifiers. It does not classify locations from an image. |
| Named worksheet profile | Resolves named rows and shows the requested recorded hazard fields with row citations and provisional-status notes. |
| Map viewer | Opens fixed supplied map assets with their original legends and specific limitations. It does not infer parcel boundaries, hazard classes or distances. |
| Local AI (`llm`) | Optional conversational generation with bounded session history and existing supplementary providers. It is separate from quote-first Document RAG. |
| Web search | Independent and off by default. In document RAG it supplies related links, not evidence for the quoted local answer. |
| Legacy dictionary (`retrieval`) | Explicit API compatibility with the curated JSON entries. |

Worksheet filters distinguish a recorded class from wording such as “low confidence.” Mixed class ranges and `Needs validation` do not count as a requested single class; `Medium` is normalized to `Moderate`. Unsupported comparisons or oversized views do not silently become incomplete lists. Direct worksheet views read saved workbook changes immediately; the vector RAG index must still be rebuilt after a change.

The map uploaded under a flood-map filename has a **physical-environmental vulnerability** legend. Its viewer says so explicitly; it is not relabeled as a direct flood-susceptibility assessment. Uncolored fire-map areas are unclassified, not zero risk. Fault-line images do not establish exact distances or site safety.

When web search is enabled for an eligible question, only the original question goes to Brave, or Wikipedia when Brave is not configured. Retrieved private passages, GPS and conversation history are not appended to that search. A user-entered question itself therefore leaves the machine when this switch is on. Related links never upgrade evidence status. Local AI's optional weather/location and USGS features remain separate and are not live Philippine official warning feeds.

## Local privacy, assets and gateway

The default private path requires loopback HTTP Ollama, but loopback alone is insufficient: Ollama can proxy a cloud model. Before private generation and each private embedding batch, SANDIG checks the installed tag and `/api/show` metadata for `remote_host` or `remote_model`, including aliases. Remote or unverifiable models are rejected before private input is posted. Model listing excludes such entries, and a missing configured model does not silently select a cloud fallback. See [Ollama cloud behavior](https://docs.ollama.com/cloud) and its [API model metadata](https://github.com/ollama/ollama/blob/main/api/types.go).

The browser uses Laravel on `127.0.0.1:8000`; Laravel calls FastAPI on `127.0.0.1:8001` with a server-only Bearer token. Authenticated FastAPI asset routes expose only manifest PDF/XLSX sources or fixed map IDs. Laravel proxies originals and map images through internal application links, validates supported range requests for document viewing, and keeps the backend token and local paths out of the browser. Assets are served with private/no-store and content-type protections. These are local demonstration routes, not a public document-publishing workflow.

Laravel validates response metadata, escapes displayed quotations and worksheet cells, and restricts external citation URLs to HTTPS. It saves a streamed exchange only after valid metadata and an explicit completion event. Session state is reloaded under a lock before committing, so a late stream does not overwrite newer preferences or restore a deleted conversation. Complete explanatory refusals can be saved as refusals; interrupted streams are not saved as successes.

Local scaffolding uses SQLite and file sessions/cache. Conversations and history are bounded and expire under the configured TTL. Structured browser-location fields are request-only; free-text user messages and model answers remain conversation content. Document RAG does not supply GPS or previous answers as evidence.

## Safety and repository boundaries

Emergency recognition runs before retrieval, web access and inference. Matched emergencies receive deterministic guidance. Current-warning and house/route-clearance questions receive a limitation rather than a conclusion from historical references. Missing models, absent/stale indexes and unsupported questions remain visible failures; they do not silently become general model answers.

The supplied contingency plans and LDRRM planning documents have historical date ranges. Their hypothetical scenarios and casualty projections are not event reports. Worksheet values distinguish supplied unverified ratings, documented localized exposure, rough samples and unresolved cells. Neither local source access nor an exact quote turns those records into an official current assessment.

Code, synthetic tests, dependency locks and documentation belong in Git. The knowledge folder, confidential originals, extracted text, map assets, vectors, local databases and environment secrets stay excluded. The advanced PostgreSQL approval/catalog tools remain available for continuity but are not needed for this default local path.

See [validation](validation.md) for measured results and remaining limits, [the API contract](api-contract.md) for transport details, and [the presentation guide](final-presentation.md) for the demonstration and rubric discussion.

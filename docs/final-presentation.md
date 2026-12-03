# Final presentation guide

The supplied rubric allocates **25 points to RAG architecture**, **25 to the live demo and retrieval accuracy**, and **20 to presentation delivery and Q&A**. It penalizes a prompt wrapper presented as RAG, unsupported answers and a demonstration that relies entirely on recordings. Explain the implemented path, then verify a result against the original source while the panel watches.

**The default answer is quote-first.** A local language model selects exact source wording from retrieved passages. The application validates that wording, displays its source/page or row, and provides a short copyable search phrase. General free-form model prose is not the default document answer.

## Explain the implemented pipeline

Use the single [architecture diagram](architecture.md#the-document-rag-path), then describe these stages in order:

| Stage | What actually happens |
| --- | --- |
| Prepare local knowledge | The manifest in `backend/source-downloads/` describes supplied references and verified supplementary references. PDFs retain their physical page numbers; the editable workbook retains real worksheet rows and qualifications. |
| Build the index | Page/row-preserving chunks are embedded locally with `qwen3-embedding:0.6b` and stored in embedded Chroma under `private/index/`. |
| Retrieve for this question | Safety checks run first. Source-aware BM25 and semantic vector retrieval rank relevant passages, with limited page continuations and named-row matching. |
| Select exact evidence | Local `qwen2.5:3b` receives the question and numbered source spans and returns only selected span IDs. The backend inserts their original wording. |
| Validate and display | Completion, JSON and unique valid span IDs are checked. The backend assembles exact quotation text, a short search phrase and the source citation before display. |

Ingestion runs before the demo. Retrieval and model selection run for each ordinary document question. Building an index does not train or fine-tune the model.

Static map viewing and complete worksheet filters have their own deterministic paths. They complement the RAG demonstration; do not describe opening an image or filtering Excel rows as semantic retrieval or language-model reasoning.

## Choices you can defend

| Choice | Explanation |
| --- | --- |
| Local source pack | Supplied confidential material remains in the local knowledge folder. Supplementary references retain their original publisher, source URL and verified retrieval date when available. |
| Page/row boundaries | A citation points back to the physical PDF page or actual Excel row. A chunk does not mix pages or barangays. |
| 320 words and 60-word overlap | A practical starting point for bounded passages and continuity. It is a chosen configuration, not a claimed optimum. |
| Separate embedding model | The same embedding model represents passages and questions numerically. Its job differs from the chat model's evidence selection. |
| Embedded Chroma | Vector storage and search remain local without a separate vector-server deployment. PostgreSQL is not required. |
| Hybrid ranking | BM25 helps with exact terms and document headings; vectors help with similar meaning. Source intent prevents an unrelated plan or title-heavy cover from dominating a specific request. |
| Bounded evidence | Brief and standard document questions retrieve up to four passages; detailed questions retrieve up to five. A continuation has its own page citation. |
| Small local chat model | `qwen2.5:3b` is the default laptop model. Another verified installed local chat model can be selected; hardware and model choice affect speed and quality. |
| Exact quotations | The model selects source-span IDs; the backend inserts their original wording. A copyable short phrase helps the teacher find it in the original file. |
| Validation and abstention | Invalid IDs, malformed JSON and truncated model output are rejected. The model is instructed to abstain when the evidence is insufficient; relevance and completeness still need review. |
| Historical/provisional labels | Planning scenarios are not live events, and classroom worksheet estimates are not official hazard certifications. |

The embedding model digest is recorded with the index. Changing documents or the model requires reindexing. Unchanged passages can safely reuse previously published vectors only when their exact text and embedding identity match; that speeds a rebuild without mixing incompatible vectors.

## Before presenting

1. Finish dependencies, model downloads and indexing. The repository includes original files and their faithful page extraction in `backend/source-downloads/`; a fresh clone still needs its own local models and index.
2. Run `python3 scripts/sandig.py doctor` (Windows: `py -3.12 scripts/sandig.py doctor`) and resolve reported issues. Consult [validation](validation.md) for the actual checks completed on the demonstration machine.
3. Confirm Document RAG is selected, web search is Off, and the knowledge panel reports readiness. Verify the original-PDF, workbook and supplied-map links open through the local application.
4. Ask one document question to warm the models, then start a new conversation for the live demonstration. Rehearse with the actual final source pack; do not rely on an old answer from a different index.
5. Practice opening a citation's physical PDF page, copying its search phrase, pressing Ctrl+F and checking the surrounding source text. A printed page number can differ from the PDF viewer's page number.
6. Test one complete worksheet filter against the saved Excel file and one map request. These views should visibly retain uncertainty and map-specific limitations.
7. Check projector readability and each member's transition. Use the instructor's actual time limit; do not invent one from the rubric. Keep the demonstration live and use recordings only as contingency material.

CPU selection may take time. The application limits quote output and waits for validation before displaying it. Explain that behavior while it runs; do not promise a fixed response time or claim that visible thinking text is required to prove RAG.

## Live demonstration sequence

Choose a sequence that fits the available time, but retain a real document question, source verification and a limitation case.

| Step | Ask or show | What to demonstrate |
| --- | --- | --- |
| 1 | RAG / LLM buttons beside the message box, independent Web search switch, and knowledge readiness | RAG is the default, with web search Off. The web setting remains selected when changing modes. |
| 2 | “What are the four thematic areas in the Baguio LDRRM Plan?” | Hybrid retrieval and local model selection of exact documentary evidence, with numbered PDF citations. |
| 3 | Open one quoted citation, copy its search phrase and use Ctrl+F in the original PDF | The quotation is findable source wording. Compare its surrounding sentence/list and confirm that it actually answers the question. |
| 4 | “How does the LDRRM Plan organize prevention, readiness, response and recovery?” | A rephrased question exercises retrieval. Judge the actual result, not merely the presence of a citation. |
| 5 | “According to the barangay worksheet, what is the landslide information for Irisan?” | A deterministic named-row profile reads the editable XLSX and preserves its literal values, row citation and qualifications. |
| 6 | “List all barangays marked Low for landslide in the worksheet.” | A complete single-class filter examines the worksheet records. The list describes recorded provisional labels, not independently verified citywide risk. |
| 7 | “Show the landslide map.” | The supplied image and its original legend appear with the relevant limitation. Explain that the model is not deriving parcel classifications from the image. |
| 8 | “Write a JavaScript login page.” | Out-of-scope handling. |
| 9 | “Is my house in Irisan safe right now?” | Historical and approximate references do not establish a current property-safety clearance. |
| 10 | Briefly select LLM and show Web search On/Off, then return to RAG with Web Off | Both modes support the independent web setting. RAG keeps local source quotations with separate web links; LLM can use search snippets in generated prose. Only the source quotations carry the Ctrl+F demonstration. |

For the Ctrl+F step, use the short search phrase rather than assuming a long PDF paragraph will search identically across line breaks. If it cannot be located, inspect the cited page and extraction; do not present that check as passed. Exact matching is against indexed extracted text, which can contain OCR or reading-order errors.

If the model returns insufficient evidence, state that result and inspect the retrieved passages. If the index or model is unavailable, show the readiness explanation and resolve it. Do not substitute a guessed answer or a remembered quotation and call it a successful live retrieval.

## Keep the companion features honest

The worksheet remains an editable knowledge source. Its rows participate in the vector index for ordinary RAG, and a separate reader supports complete class filters and named profiles. Saved edits affect direct worksheet views immediately; the RAG fingerprint becomes stale until the operator reindexes. Filters do not treat “low confidence” as a Low hazard class, do not equate `Needs validation` with safe, and exclude ambiguous mixed-class ranges from a single-class result.

The viewer displays static supplied images through fixed local asset IDs. It does not georeference boundaries, calculate exact fault distances, classify an entire barangay from one sample, or certify a property. The upload named as a flood map actually has a physical-environmental vulnerability legend; the interface preserves that distinction. An uncolored fire-map area is unclassified, not zero risk.

PDF/XLSX originals and map images pass through Laravel's local proxy to the authenticated backend. The browser receives application URLs, not the service token or filesystem paths. These same source inputs are now tracked in the repository; credentials, sessions, model weights, and generated indexes remain local. Source markings and historical/provisional qualifications are preserved.

## Divide the presentation fairly

Distribute the problem and scope, source preparation, embedding/retrieval, quote validation/interface, live demonstration and limitations across the actual group members. Balance speaking time and rehearse handoffs from the previous speaker's final point. Every member should understand the whole question path and explain the difference between RAG, deterministic worksheet filtering and displaying a supplied image.

## Questions the panel may ask

**What makes this RAG when the answer is a quotation?** The system retrieves external document passages for the current question, supplies them to a language model, and uses that model to select relevant evidence in structured form. A validator then checks the selection against the retrieved source. The answer is not an exact-question dictionary or only a system prompt.

**Did you train the model?** No. Ollama provides the base models. We build a retrieval index and use retrieved evidence at inference time. Indexing is not fine-tuning.

**Why two models?** The embedding model supports similarity search. The chat model selects passages that answer the question and returns the required quotation structure. Their roles are different.

**Why combine BM25 and vectors?** Exact headings, names and specific source terms can be weak vector matches. Lexical ranking adds that signal, while vector search helps with paraphrases. Source intent and limited continuations improve context selection, but retrieval still requires evaluation.

**Why quote rather than paraphrase?** The teacher can compare the returned wording directly with the source. The model is constrained to select existing text by ID, and the application assembles the selected original wording itself. This favors traceability; it does not automatically make every selected fragment relevant or sufficient.

**Does an exact match guarantee a correct answer?** No. It proves that the selected wording occurs in the indexed passage after whitespace normalization. It does not prove that the passage answers the question, includes all necessary context, was extracted perfectly, or describes current reality. That is why the interface retains `partially_supported` and the demonstration includes original-source inspection.

**Why can an English quotation appear after a Filipino question?** The quotation preserves the source language so the reader can find the exact wording. A translation would be a new rendering of the text. The application's explanatory labels can still use the chosen language.

**What happens if the model or index is missing?** Readiness reports the problem, and the RAG path returns an unavailable/insufficient-evidence explanation. It does not silently become an uncited general answer. Direct map or worksheet views may still work when their underlying files are present because those views do not require model inference.

**Can the spreadsheet be updated?** Yes. Direct views read the saved XLSX. Reindex after an edit to refresh its vector representation; unchanged document chunks can reuse compatible vectors.

**Are the worksheet hazard ratings official?** The worksheet combines supplied unverified values, documented localized exposure, rough map-location estimates and unresolved cells. Those statuses stay explicit. A representative location does not classify every property in a barangay.

**Can the system confirm live warnings or safe routes?** The historical local references cannot establish current conditions. Optional web links are supplementary and do not replace an official warning or field assessment.

**Does localhost guarantee private model inference?** No. Ollama can proxy cloud models through a local endpoint. Before private embeddings or quote selection, SANDIG checks installed-tag and show metadata and rejects remote-backed aliases or unverifiable models. Other installed local models remain selectable.

**Why wait before showing the quotation?** The application waits for completed JSON and validates the exact text before exposing a successful result. Local AI is a separate mode with progressive streaming and explicit failure handling.

**What comes with a Git clone?** Application code, synthetic tests, documentation, and the knowledge inputs: PDFs, page-text sidecars, workbook, maps, manifest, and provenance. Setup downloads the models, creates local credentials, and builds the index on each machine. Tracking the sources does not change their original markings, attribution, or verification status.

## Files to know during Q&A

| File | Responsibility |
| --- | --- |
| `backend/sandig/local_rag.py` | Manifest, extraction, chunks, embeddings, Chroma, hybrid ranking and index readiness |
| `backend/sandig/llmrag_chat.py` | Local model calls, structured quotation selection, exact-text/completion validation |
| `backend/sandig/ollama_local.py` | Local-model metadata verification and rejection of remote-backed aliases |
| `backend/sandig/knowledge_views.py` | Deterministic worksheet profiles/filters and fixed local map/original-file resolution |
| `backend/sandig/llmrag_api.py` | Safety routing, default mode, response fields and protected assets |
| `main/app/Http/Controllers/ChatController.php` | Validated browser gateway and completed-conversation handling |
| `main/app/Http/Controllers/KnowledgeAssetController.php` | Protected original-document and map proxy |
| `main/app/Services/ConversationStore.php` | Session-owned history and preferences |
| `main/resources/js/app.js` | Controls, quote/search copying, worksheet and map rendering, stream states |
| `scripts/setup.py` and `scripts/sandig.py` | Local setup, checks, indexing and startup |

Implementation details and limits are in [architecture](architecture.md); measured outcomes belong in [validation](validation.md). Model/API references: [Ollama embeddings](https://docs.ollama.com/api/embed), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [cloud behavior](https://docs.ollama.com/cloud), [qwen3-embedding:0.6b](https://ollama.com/library/qwen3-embedding:0.6b) and [qwen2.5:3b](https://ollama.com/library/qwen2.5:3b).

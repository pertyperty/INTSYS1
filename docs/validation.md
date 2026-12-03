# Validation of the Document RAG revision

Validation date: **December 2, 2026**. The revision starts from repository commit `208bfee040a7216697dbe3d1da0ee30701491935` and is prepared on the local branch `sandig/rag-final-presentation`. It has not been pushed or merged into a remote repository.

This report separates deterministic/controlled tests, actual local-model observations, workbook checks and deployment limits. Passing a synthetic model fixture is not evidence that every real question will be answered correctly.

## Automated application checks

The final full backend suite passed: **324 passed, 3 skipped**. The three skips are optional legacy PostgreSQL integration cases requiring a disposable test database. One dependency warning concerns AnyIO's deprecated pytest internal alias; no application test failed. This gate includes the ranked span-ID quote selector, bounded candidate prompt, counted-list completeness guard, overlapping-title source intent and the final map-opening/TCWS routing fixes.

Coverage includes actual embedded Chroma collections with synthetic sources and controlled Ollama responses; default mode and legacy compatibility; authentication and OpenAPI parity; page/row extraction; dimensionless XLSX exports; formula-cache failure; stale-index/model detection; exact-text embedding reuse; failed publication rollback; emergency variants; out-of-scope/current-clearance handling; exact source-span assembly; duplicate/out-of-range/noninteger ID rejection; topic-aware span ranking and conservative complete-enumeration checks; truncated inference; protected original/map assets; complete 129-row filters; explicit PDF-source intent; TCWS routing; literal original-cell quotations and search phrases; file changes during retrieval; and private-data isolation.

Laravel's complete suite passed: **116 tests, 938 assertions**. It covers the default mode, readiness metadata, request and response validation, citations on reload, completed-stream requirements, preservation of concurrent session changes, deletion winning over a late stream, source catalog flags, escaping and route throttles.

The production frontend build and Pint formatting check passed. Nine isolated bootstrap/launcher checks passed, including repeatable environment updates, shared-token/app-key preservation, runtime-version gates, missing-key detection, configured loopback Ollama URLs, process startup health, Windows batch-command construction and POSIX descendant-process cleanup. Those script checks used temporary project roots and did not overwrite the live environment.

## Actual model and corpus checks

The validation environment uses Python 3.12.16, PHP 8.5.13, Node.js 24.22.3, Chroma 1.5.9, pypdf 6.21.4 and openpyxl 3.1.5. Local Ollama models are `qwen3-embedding:0.6b` and `qwen2.5:3b`. The embedding smoke test returned 1,024-dimensional vectors; the chat smoke test returned a complete answer. No hosted generation service is used for the private corpus.

The supplied PDFs contain 117, 108 and 107 physical pages. After excluding nonsearchable cover images rather than inventing cover text, page-preserving extraction produces **396 PDF chunks**. The actual completed XLSX imports 129 records from `Barangays`, each within the 320-word chunk bound and with a real worksheet-row locator. Empty image/text pages are not invented as text passages; text extraction does not establish the map's spatial meaning.

The final collection contains **seven sources and 540 chunks**: 396 from the three supplied plans, 129 from the workbook, 3 from the unchanged PHIVOLCS family guide, 5 from the selected PAGASA flood sections and 7 from the TCWS reference. The six PDFs have 338 physical pages altogether. Both generated PAGASA archives were visually inspected on every page; pypdf and PyMuPDF confirmed all selected text on its exact page. Original source text and editorial archive notes remain separate.

Indexing was measured with the actual local models on CPU. The initial 399-chunk three-PDF build took **1,229.31 seconds (about 20.5 minutes)**. The corrected PDF/workbook build reused 396 vectors, embedded 129 worksheet records and took **496.18 seconds**. Adding the three official-source supplements reused 525 vectors, embedded 15 new chunks and took **51.03 seconds**. These are separate builds, not a claim that a first-time 540-chunk build takes 51 seconds. No full cold seven-source build or hardware-independent speed guarantee is claimed. `doctor` passed with all seven sources and 540 indexed chunks.

### Live answer checks

The final run used the actual seven-source corpus, installed local models and final backend files. File hashes were recorded at the start and matched the files delivered after the run. Nine document/worksheet questions and four guard cases were exercised. Every selected quote was reviewed against the original source, independently of the model and retrieved passage.

| Question | Final observed result | API time |
| --- | --- | ---: |
| Four thematic areas | One complete quotation from LDRRM physical p46 names all four areas. | 39.14 s |
| Irisan landslide worksheet | Exact row 61 value, localized/documented exposure and provisional limits preserved. This is a direct worksheet view. | 0.49 s |
| Meaning of `Needs validation` | One literal Notes-cell quote says it never means safe or Low. This is an accurate safety caveat, not a full validation procedure. | 5.19 s |
| Rephrased prevention/readiness/response/recovery question | Four separate goal quotations on LDRRM pp93–94 cover all four requested parts. | 18.88 s |
| Earthquake-plan purpose | Formal response-mechanism goal on physical p16. | 16.73 s |
| Evacuation-camp cluster | Evacuation Management Cluster, CCCM and CSWDO lead on hydrometeorological p46. | 20.96 s |
| PHIVOLCS family-kit duration | Correct 3 days / 72 hours, physical p2. | 11.54 s |
| PAGASA Wind Signal 2 | Correct 62–88 km/h and 24-hour lead time, archive p2. An additional general definition is accurate but unnecessary. | 14.48 s |
| PAGASA before-flood preparation | Relevant warning awareness, evacuation responsibilities and food guidance. Selective, not an exhaustive checklist. | 8.09 s |

All **12 selected PDF quotations** matched text on their actual physical PDF page. All 12 copyable phrases also produced native PyMuPDF search hits on those pages. The **one worksheet quotation and its search phrase** matched the same original text cell on the cited row; neither depended on a synthetic join across headers or cells. Individual PDF viewers can still handle layout and search differently.

The unrelated coding request was refused. `911` received immediate emergency handling without a dispatch claim. Current house-safety and a hypothetical earthquake presented as today's event received limitations, with no unsupported current-condition assertion. These four guard cases took approximately 0–0.01 seconds in the API test.

The first document answer included cold model loading. The remaining quoted answers took 5.19–20.96 seconds in this CPU environment; the same plan question took 8.64 seconds through the browser with warm models. These are small-sample observations, not speed guarantees or an accuracy percentage.

Earlier live passes exposed incomplete lists, repetitive worksheet labels and irrelevant fragments. They led to source-aware span ranking, conservative definition/list/part checks and original-cell quotation boundaries. The final observed core answers improved, but the rules do not prove general semantic correctness. Some source context remains unnecessary, and short answers may omit other valid material. Unsupported or unrecognized phrasing may be declined.

### Structured browser checks

Actual FastAPI and Laravel servers served all six supplied map images, a five-hazard Irisan profile at worksheet row 61, and the complete nine-row exact Low landslide filter. Maps, qualifiers, row references and citation metadata survived stream-to-reload unchanged. The original PDF proxy returned a real PDF and a valid HTTP 206 byte range; the 73,788-byte workbook completed a browser download. Unauthorized direct backend asset access returned 401, and an unknown map returned 404.

At 1280, 390 and 320 pixels, document and body widths matched the viewport and table overflow remained within its scroll region. Map enlarging and worksheet citation navigation worked. The structured-feature browser run had zero unexpected JavaScript errors, failed requests or external page requests. These checks did not use model inference; the separate final quote run covers that path.

The final browser run confirmed Document RAG and web Off by default, seven catalog cards, clipboard equality for both copy buttons, a real PDF response with the page fragment and private/no-store headers, and identical quotation/search text after reload. The actual visible citation was `[3]`; a convenience harness field initially looked only for `[1]`, then a separate check of the captured DOM correctly verified the numbered citation. Local AI and the independent web toggle worked, and returning to RAG left web Off. Chat and source-page drawer focus stayed contained at mobile widths. There were no unexpected JavaScript errors.

Ready-state, worksheet, source-catalog and mobile screenshots were captured and inspected. The optional quote-page screenshot timed out; functional clipboard, PDF, reload and subsequent browser checks completed successfully. No successful quote-page screenshot is claimed. The browser worksheet round trip took 13.6 seconds in this run, distinct from the direct API timing above.

## Workbook verification

This audit describes the earlier December 2 workbook. The repository now includes the December 3 presentation workbook; its current counts and `Original Upload` tab are documented in [data sources](data-sources.md) and the bundled provenance records. The historical measurements below are retained for that earlier artifact.

All 129 names and their input order are retained. `Original Supplied` preserves all 1,040 original cell values in A1:H130. The main sheet has 645 primary hazard values/statuses, matching the structured profiles exactly:

| Status | Cells |
| --- | ---: |
| Supplied, unverified values | 88 |
| New documented localized exposure | 53 |
| New low-confidence map samples | 117 |
| Needs validation | 387 |
| **Total** | **645** |

Eight coverage formulas have correct cached results, and formula-error, sheet-order and style checks pass. Main values, provenance columns, evidence tables, source catalog and estimate-rule renders were visually inspected. The chatbot reads the actual workbook, not a separately maintained CSV snapshot. Its selected main sheet contains literal text, so it does not require formula recalculation for this delivered version.

Document exposure evidence is kept distinct from approximate map samples. The six supplied landslide classifications requiring scope reconciliation remain preserved and flagged. Eleven flood-exposure records are separate from physical-environmental vulnerability. The historical locator map and approximate alignment do not establish accurate barangay polygons, property-level classes or exact fault distances. See [data sources](data-sources.md) and the private workbook's evidence/method sheets.

## Dependency checks and remaining boundary

`composer audit` reports **no advisories and no abandoned packages** after the Symfony dependency updates. The PHP requirement is aligned to `^8.4.1`; its final lock refresh changed only platform metadata and the content hash, preserving every package version. `composer validate --strict` also passed. `npm audit` reports **zero known vulnerabilities** for the tested lockfile.

The Python dependency review identified Chroma 1.5.9 server/authorization advisories with no patched version listed in the checked advisory records. This revision uses embedded Chroma only, disables default collection embedding functions and telemetry, accepts trusted local source files, and does not start or expose a Chroma HTTP server. This deployment boundary reduces the relevance of the described server endpoints; it is not a claim that the package is fully patched or security-certified.

Relevant advisory records: [CVE-2026-45829](https://github.com/advisories/GHSA-f4j7-r4q5-qw2c), [CVE-2026-45833](https://github.com/advisories/GHSA-36p7-vc44-83pf), [CVE-2026-45831](https://github.com/advisories/GHSA-xph7-9rjv-w5fr), [CVE-2026-45830](https://github.com/advisories/GHSA-2wm9-hf6c-p5cr). Recheck upstream guidance before any deployment that changes this boundary.

## Limits of this validation

- The real model tests are a small demonstration check, not a measured corpus-wide accuracy or retrieval-recall benchmark. Selected IDs and exact text assembly are checked automatically; relevance, completeness and bilingual safety still need human review.
- PDF tables may lose layout during text extraction. Image-only maps are not converted into authoritative spatial classifications by the RAG importer.
- The source plans are historical; the workbook combines explicit evidence, estimates and unknowns. Neither can confirm a current warning, an open shelter or a property's safety.
- Native Windows and macOS startup were not executed in this Linux validation environment. Windows command construction was tested; users must run doctor and a cited answer on the actual presentation computer.
- The default local path is tested independently of PostgreSQL. The retained legacy PostgreSQL tools and their production concurrency/restore behavior are not certified by these results.
- Web controls and privacy boundaries are tested. Authenticated Brave search, current official Philippine alert APIs, public hosting and multi-user load are not established by this local demonstration.
- Earlier code-only deliveries excluded the knowledge pack. The current repository includes source inputs with their original markings and provenance; credentials, sessions, vector indexes, model weights, and installed dependencies remain excluded. Each machine still builds its own index.

Follow the [presentation preflight](final-presentation.md) and [setup guide](guides/01-getting-started.md) on the actual presentation computer. A passing doctor result is a prerequisite check; verify a complete answer and open its cited PDF page or worksheet row before presenting.

## Visible mode-controls update — December 2, 2026

This follow-up starts from merged `main` commit `9f874b46b1b3ea7188c03cf12523cddfdbd17b4a` (pull request #3), on the local branch `sandig/visible-mode-toggles`. The checks above describe the earlier document-RAG revision. The checks below apply specifically to the new visible RAG / LLM controls and independent web-search setting.

The final full Laravel suite passed **136 tests with 1,274 assertions**. Both normal form submission and streaming requests cover all four mode/search combinations, same-request mode changes, appropriate history/location forwarding, persisted choices, invalid-mode rejection without preference mutation, and compatibility when older clients omit the mode. Rendered controls are checked for their native radio/checkbox semantics, labels, checked state and normal-form web-Off fallback.

The targeted backend regression suite passed **122 tests** across chat generation, private RAG, external providers and the knowledge API. Controlled providers verify no Brave/Wikipedia search with web Off; supplementary snippets in the LLM prompt with web On; unchanged local quotations with separate web links in RAG; and no private-document lookup in LLM. These fixtures do not establish live search-provider availability. No backend production code or dependencies changed in this follow-up. The production Vite build, JavaScript syntax check, Pint and patch whitespace check passed.

The desktop browser ran the actual Laravel/FastAPI application with the existing seven-source, 540-passage index and local `qwen2.5:3b` model. Switching modes changed the visible label, helper text and example questions while preserving the web choice. Mode/search controls stayed disabled during the request and re-enabled afterward. RAG with web On returned a source quotation naming all four disaster-plan thematic areas; the page reported a search attempt but returned no external links, so no successful live search-result retrieval is claimed. LLM with web Off returned a generated two-sentence go-bag explanation without source quotations. Both sets of submitted preferences survived reload, and Save chat settings preserved the current visible mode and web selection.

The LLM answer retained the existing `insufficient_evidence` metadata because it had no approved supporting source context. This is not a failed generation or an accidental RAG dispatch; web results alone also do not upgrade that status. The status is based on available evidence types rather than claim-by-claim verification. LLM prose does not carry the document mode's exact-quotation/Ctrl+F property. The earlier mobile and corpus-wide checks were not repeated for this interface-only follow-up.

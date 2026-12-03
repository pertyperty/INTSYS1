# SANDIG

A local, document-grounded disaster preparedness assistant for Baguio City. **RAG** is the default answer mode. The message composer also exposes **LLM** mode and an independent **Web search** switch for either mode.

## What the default mode does

SANDIG extracts text from your PDFs and the `Barangays` sheet of your Excel workbook, preserves page or worksheet-row references, splits text into 320-word chunks with a 60-word overlap, and embeds the chunks with local Ollama. Chroma stores the vectors on your computer. Retrieval combines vector similarity, BM25 word matching, explicit source names and bounded page continuations. The backend prepares numbered exact source spans from those passages and ranks a bounded set against the question. The local language model selects span IDs; the backend inserts the corresponding original text and verifies it before displaying numbered citations.

This **extractive RAG** mode is designed for the instructor's Ctrl+F requirement. Use **Copy search phrase**, open the cited PDF page, and search for the original wording. The backend retains the source language and punctuation; the model does not rewrite quotation text. Worksheet quotations stay within an original text cell, with a search phrase present in that cell. Selecting a real quote does not prove it completely answers the question, so review its context and qualifications as well.

| Component | Choice |
| --- | --- |
| Browser / gateway | Laravel 13, Blade, JavaScript, Tailwind |
| Internal API | FastAPI / Python |
| Embedding model | `qwen3-embedding:0.6b` |
| Answer model | `qwen2.5:3b`, selectable from installed chat models |
| Vector store | Embedded Chroma, cosine distance |
| Default retrieval | Hybrid lexical/vector ranking; up to 4 passages for brief/standard and 5 for detailed |
| Default answer | Model-selected exact quotations, validated against retrieved text |
| Citation locators | Original PDF page or actual Excel worksheet row |
| Local application state | SQLite for Laravel scaffolding; file sessions/cache in the setup script |

The normal document workflow does **not** require PostgreSQL. The older PostgreSQL source-approval tools remain available as an advanced workflow; they are not the default presentation setup.

## Before first setup

Install **Python 3.12**, **PHP 8.4.1 or newer** (8.5 tested), **Composer 2**, **Node.js 22.12+ or 24**, and [Ollama](https://ollama.com/download). Open the Ollama app, or run `ollama serve` in a separate terminal.

The first setup downloads dependencies and approximately 2.6 GB of model weights. Complete this before the presentation. The models and indexed documents then run locally; web search is optional.

The repository includes all tracked knowledge sources under `backend/data/source-downloads/`: supplied PDFs, their page text, the completed workbook, source maps, verified supplementary references, stored Q&A dictionaries (`dictionary/`), provenance records, and a manifest. Cloning or pulling the repository supplies these inputs; a separate knowledge ZIP is not required. Confirm that `backend/data/source-downloads/manifest.json` exists. Keep the source files in this folder, not in `main/public/`.

```text
SANDIG/
  backend/
    data/
      policy_safety.json           # deterministic emergency & routing policy
      roster_baguio_barangays.tsv  # official PSA Baguio barangay roster
      source-downloads/            # unified tracked knowledge inputs
        manifest.json
        ... PDF and XLSX sources ...
        supplementary/
        dictionary/                # dict_*.json answers & ref_*.pdf archives
        maps/
        provenance/
  docs/
  main/
  scripts/
  private/
    index/                         # ignored by Git; generated local index
```

The supplied PDFs retain their original markings, including two marked Confidential Copy; source attribution and historical/provisional metadata are preserved. Model weights, generated vectors, local databases, sessions, credentials, and installed dependencies remain outside Git. Each machine still needs setup and a local index before the classroom demonstration.

## Run it

From the repository root on macOS/Linux:

```bash
python3 scripts/setup.py
python3 scripts/sandig.py doctor
python3 scripts/sandig.py start
```

On Windows, use `py -3.12` instead of `python3`:

```powershell
py -3.12 scripts/setup.py
py -3.12 scripts/sandig.py doctor
py -3.12 scripts/sandig.py start
```

Open **http://127.0.0.1:8000**. Keep the start terminal open. Ctrl+C stops the local application servers; keep Ollama running while using the chatbot.

Setup creates a project virtual environment, installs the locked Laravel and JavaScript dependencies, creates and synchronizes the backend service token, prepares the local database, builds the frontend, pulls the two model tags, and builds the private document index. It preserves an existing app key and does not print the token. Run `doctor` before the demo; the readiness panel must show that the knowledge is indexed and the models are available.

For an app-only installation, `scripts/setup.py --skip-models` skips model downloads and indexing. That option is useful for development; it does not prepare a working RAG demo.

## Modes and web search

Choose **RAG** or **LLM** beside the message box, then set **Web search** independently. New sessions start with RAG selected and web search Off. The submitted choices are saved for subsequent questions and reloads; switching the answer mode does not change the web setting.

| Answer mode | Web search | Behavior for eligible preparedness questions |
| --- | --- | --- |
| **RAG** (default) | **Off** (default) | Retrieves local document/workbook evidence and returns validated exact quotations with citations. |
| **RAG** | **On** | Keeps the same local quotation answer and adds separate related web links when search results are available. |
| **LLM** | **Off** | Uses the local chat model for general conversational assistance, without a Brave/Wikipedia search. |
| **LLM** | **On** | Lets the local chat model use supplementary search snippets when available and displays the related links. |

RAG refuses when no valid quotation can be selected and does not treat GPS or earlier conversation turns as document evidence. LLM is the mode previously labeled Local AI; its generated wording is not guaranteed to be findable in a source document. It retains the existing optional supplementary feeds and legacy approved-source configuration. Emergency, local-hazard, and structured-reference routes keep their existing safeguards; selecting Web On does not force a search for every question.

An LLM answer without approved supporting sources retains the `Insufficient evidence` label even when generation succeeds. That label describes the available evidence, not a failed mode switch; it does not rate every claim in the generated answer.

The web switch controls Brave/Wikipedia lookups. Weather and optional USGS feeds in LLM mode remain separate. Private retrieved passages are never sent to the search provider.

The old JSON dictionary remains available through explicit API `answer_mode: retrieval` for compatibility and emergency/preparedness fallback support. It is not presented as the default RAG pipeline.

## Maps and complete worksheet lookups

The default mode also has structured local-reference tools:

- **"Show me the Baguio hazard map for landslide."** Displays the supplied landslide image with an enlarge link.
- **"What are the risks in Irisan?"** Displays its recorded worksheet values, actual row number, source notes and unresolved fields.
- **"Show all low risk areas in Baguio for landslide."** Scans all 129 workbook rows and returns the entries whose recorded landslide class is Low. It excludes mixed ranges and unknowns, and preserves every estimate qualifier.

These tools read the actual images/workbook directly. They are deterministic lookups alongside the vector RAG pipeline; they do not ask the LLM to invent a geographic classification. The supplied file called `Flood Hazard map.webp` is correctly presented as **Physical-Environmental Vulnerability**, because that is its map title. No georeferenced boundaries, property-level risk assessment or claim of complete official low-risk coverage is implied.

Original PDFs, the XLSX and maps can be opened through the authenticated local backend and loopback-only Laravel asset gateway. They are not copied into public static assets. The six maps retain their original filenames and imagery.

## Update the workbook or documents

Edit `backend/data/source-downloads/Barangay_Hazard_Risk_Assessment_Completed.xlsx`, save it, and rebuild:

```bash
python3 scripts/sandig.py index
python3 scripts/sandig.py doctor
```

The XLSX importer reads the `Barangays` sheet directly and preserves its value qualifiers, sources, confidence, and notes. Structured row/class lookups read the saved workbook on each request; general vector retrieval requires the rebuilt index. Formula cells need cached results: recalculate and save them in Excel or LibreOffice before indexing. The other workbook tabs are not silently indexed as duplicate evidence.

Document or workbook changes, including updates pulled from Git, make the existing index stale. Rebuild after changes; unchanged passages can reuse their previously published embeddings when the embedding model identity is unchanged. For a replacement PDF, verify the intended file and update its manifest checksum. Regenerate its matching page-text sidecar, or remove `pages_file` so the new PDF is extracted directly; never pair a new PDF with old extracted text. Commit intended source updates with their matching manifest/sidecars so teammates receive a consistent set. No source upload through the browser is required.

## What the evidence means

- The earthquake and hydrometeorological contingency plans are dated **November 2025**.
- The LDRRM plan covers **2023-2025**.
- Contingency scenarios and projected casualties are planning assumptions, not live incident reports.
- The worksheet distinguishes supplied values, document exposure evidence, approximate map-location estimates, and cells needing validation. A localized exposure finding is not a whole-barangay risk classification.
- A map legend or uncolored area alone does not establish a barangay rating or absence of risk.
- The chatbot cannot certify a house or route as safe, verify an open shelter, dispatch responders, or turn these references into a current warning.

Quoted answers remain labeled as partially supported: exact text validation establishes that the words occur in a retrieved passage, not that the selected passage fully answers the question or describes current conditions. The application checks completed structured output and valid, unique span IDs, then assembles exact quote text and a contained search phrase from the source. It accepts no model-authored replacement quotation text. PDF line wrapping is normalized; scanned text, table reading order and PDF-viewer search behavior can still affect Ctrl+F.

Supplementary online references retain their real publisher, title, source URL, edition where known, and retrieval date. Any locally prepared web-reference copy is explicitly labeled as an academic archive. It is not a fabricated CDRRMO issuance, endorsement or new government publication. See [source provenance](docs/data-sources.md).

## Presentation and contribution guides

- [Final presentation guide](docs/final-presentation.md): architecture, demonstration sequence, and Q&A tied to the 70-point rubric.
- [Architecture](docs/architecture.md): ingestion, retrieval, generation, and failure behavior.
- [API contract](docs/api-contract.md) and [OpenAPI schema](docs/openapi.v1.yaml).
- [GitHub handoff](docs/github-handoff.md): update a branch in the shared repository, review the intended code and knowledge-source changes, and create a pull request.
- [Validation](docs/validation.md): the checks performed on this revision and their limits.

## Development checks

```bash
# macOS/Linux: run in the repository root
.venv/bin/python -m pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest backend -q

# Laravel and frontend: run inside main/
php artisan test
php vendor/bin/pint --test
npm run build
composer audit
npm audit
```

On Windows the virtual environment interpreter is `.venv\Scripts\python.exe`. Tests use synthetic sources and isolate the bundled knowledge files. The default test suite exercises the new embedded-Chroma pipeline with controlled model responses; live-model validation is reported separately.

Chroma is embedded and is not exposed as an HTTP server. The pinned Chroma version has server/authorization advisories with no patched version established in this review. See the validation notes before changing that deployment boundary.

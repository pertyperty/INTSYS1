# 02 - Index the bundled PDFs and barangay workbook

This is the **current Document RAG workflow** implemented by [`rag_local.py`](../../backend/sandig/rag_local.py). It uses the local manifest, page/row extraction, Ollama embeddings, and embedded Chroma. It does not require PostgreSQL or the old publication wizard. The earlier approval workflow remains available as a [historical reference](legacy-postgresql-ingestion.md).

## Use the tracked knowledge sources

Complete [setup](01-getting-started.md). The tracked `backend/data/source-downloads/` folder keeps the originals, workbook, manifest, stored dictionaries, and reviewed page-text sidecars together. The generated index at `private/index/` remains excluded from Git and is built on each machine. The catalog and citations link to originals through the authenticated backend and loopback-only Laravel asset proxy; originals are not placed in public static assets.

The root environment selects the source location, local index, and embedding tag:

```dotenv
SANDIG_KNOWLEDGE_MANIFEST=backend/data/source-downloads/manifest.json
SANDIG_LOCAL_INDEX_DIR=private/index
SANDIG_EMBEDDING_MODEL=qwen3-embedding:0.6b
```

These settings are separate from the legacy `SANDIG_DATABASE_URL` and `SANDIG_CHROMA_DIR` settings. The manifest is authoritative for which local sources are indexed.

## Rebuild after an edit

Save any workbook/PDF/manifest changes, or finish pulling an updated source revision, then run from the repository root:

```bash
python3 scripts/sandig.py index
python3 scripts/sandig.py doctor
```

On Windows, use `py -3.12` in place of `python3`. Stop the app with Ctrl+C and restart it after a source/configuration update, then verify a fresh question. An older saved answer is a snapshot; rebuilding does not rewrite previous conversations.

The importer extracts text, chunks within each page or worksheet record using 320 words and 60 words of overlap, embeds the chunks locally, and publishes a replacement index only after ingestion succeeds. Fingerprints cover source content and embedding identity. A changed source or embedding model requires rebuilding; an unsuccessful rebuild must be resolved before demonstrating retrieval.

## Workbook rules

The current pack uses the actual `.xlsx` file and its **`Barangays`** sheet. The reader looks for a `Barangay` header in column A within the first ten rows and retains the populated columns, including source notes, confidence, and qualification fields. It creates section locators such as `Barangays row 12 — Example barangay`; worksheet citations have no PDF page number.

Formula cells need cached results. Recalculate and save with Excel or LibreOffice before indexing. The importer rejects formulas without a saved value instead of treating an empty cached value as evidence. It reads the selected worksheet directly; other sheets are not silently duplicated into the knowledge collection.

Keep distinctions between a supplied rating, documented local exposure, an approximate map-location estimate, and a value needing validation. The importer labels worksheet records unverified/provisional. Editing a worksheet does not make its content an official hazard determination.

## PDF pages and reviewed sidecars

Searchable PDFs can be read directly using `pypdf`. Citations retain the original PDF's **one-based page index**, which may differ from the printed page label on a cover or preface. Check that a citation opens the intended page in the original file.

If a supplied manifest uses `pages_file`, that JSON sidecar supplies reviewed text with explicit page locators. Keep it beside the original and check its reading order, tables, units, and qualifiers against the PDF. A PDF sidecar page must fall within the original document's page count. Do not put editorial summaries or invented cover text in a quotation source. A scanned document with no extractable text needs reviewed OCR; a sidecar alone does not make Ctrl+F work in the original scanned PDF. Automated image georeferencing or hazard classification is not part of this importer.

A source with a recorded `sha256` must still match that checksum. When replacing a file, verify the replacement and deliberately update its manifest/checksum. Regenerate the matching page-text sidecar, or remove `pages_file` to extract the replacement PDF directly. Never pair a new PDF with old sidecar text, or remove a failing checksum simply to hide an unexpected change.

## Add an authorized source

Append an entry to the tracked manifest's `documents` list. Keep source IDs unique, paths relative to the knowledge folder, and dates/versions accurate. Commit the intended source, manifest, and matching sidecar together. This illustrative metadata contains no source text:

```json
{
  "source_id": "example-local-reference",
  "file": "example.pdf",
  "title": "Replace with the verified title",
  "publisher": "Replace with the source publisher",
  "version": "edition-1",
  "publication_date": null,
  "historical": true,
  "confidential": true,
  "source_type": "document",
  "verification_status": "local"
}
```

Use the existing pack manifest as the full template. An XLSX entry can specify `"sheet_name": "Barangays"` and `"source_type": "worksheet"`; worksheet data is forced to an unverified status. Local metadata is a provenance record, not authenticated agency approval. Do not put credentials or private personal review notes into fields that may be shown with citations.

After indexing, check the knowledge panel and catalog, ask a known page/row question and a paraphrase, inspect each returned excerpt, and try an unsupported or current-safety question. Record actual observations using [the test guide](06-testing-and-evaluation.md). Current measured results belong in [validation](../validation.md), not in this procedure.

See the [README](../../README.md), [architecture](../architecture.md), and [final presentation guide](../final-presentation.md) for the current scope and explanation.

## Stored answers and source PDFs

Reviewed FAQs live alongside their cited FEMA/Ready.gov PDFs (`ref_*.pdf`) under `backend/data/source-downloads/dictionary/`, organized into publisher-scoped `dict_*.json` files (`dict_core.json`, `dict_baguio_preparedness.json`, `dict_pagasa_guidance.json`, `dict_phivolcs_earthquake.json`, `dict_fema_preparedness.json` — see [`backend/data/source-downloads/dictionary/README.md`](../../backend/data/source-downloads/dictionary/README.md)). Add an entry with English and Filipino answers, unique prompt aliases, and an official citation to the matching topic file (or a new `dict_*.json` file under `backend/data/source-downloads/dictionary/`). The server loads nested JSON files at startup. Restart FastAPI after editing. A default RAG chat returns a matching stored answer without Ollama; questions that do not match can still go through local document RAG. With Web Search on, search links are supplementary and do not replace the stored answer.

Add aliases for common variants. Matching handles missing or extra spaces and a single letter typo when there is one clear match; it does not guess between signal numbers. Keep current alerts and site-specific safety questions out of static entries.

For a PDF that may be redistributed, retain the original file under `backend/data/source-downloads/dictionary/` with a `ref_` prefix, keep the official URL in the citation, and record `archive_path` (relative to `backend/data/source-downloads/`) and `archive_sha256` together. Keep the root of `backend/data/source-downloads/` reserved for files registered in `manifest.json` (and put indexed national reference archives under `backend/data/source-downloads/supplementary/`). On Windows, get the checksum with `Get-FileHash -Algorithm SHA256 <path-to-pdf>` and record it in lowercase. From the repo root, run `$env:PYTHONPATH='backend'; .\.venv\Scripts\python.exe -m pytest backend/tests/test_rag_curated_answers.py -q`. This checks the stored files, dictionary archives, manifest integrity, and answer routes; it does not publish an indexed document.

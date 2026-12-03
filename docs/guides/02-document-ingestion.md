# 02 - Index the bundled PDFs and barangay workbook

This is the **current Document RAG workflow** implemented by [`local_rag.py`](../../backend/sandig/local_rag.py). It uses the local manifest, page/row extraction, Ollama embeddings, and embedded Chroma. It does not require PostgreSQL or the old publication wizard. The earlier approval workflow remains available as a [historical reference](legacy-postgresql-ingestion.md).

## Use the tracked knowledge sources

Complete [setup](01-getting-started.md). The tracked `backend/source-downloads/` folder keeps the originals, workbook, manifest, and reviewed page-text sidecars together. The generated index at `private/index/` remains excluded from Git and is built on each machine. The catalog and citations link to originals through the authenticated backend and loopback-only Laravel asset proxy; originals are not placed in public static assets.

The root environment selects the source location, local index, and embedding tag:

```dotenv
SANDIG_KNOWLEDGE_MANIFEST=backend/source-downloads/manifest.json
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

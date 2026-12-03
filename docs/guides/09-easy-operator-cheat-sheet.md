# 09 - Operator quick reference

Use **Document RAG** for the presentation. It reads the indexed private PDFs and the actual barangay workbook, retrieves passages, and generates a cited answer locally. Editing JSON dictionary aliases is not how you add knowledge to this default mode.

## Everyday commands

Run these from the repository root. On Windows replace `python3` with `py -3.12`.

| Task | Command |
| --- | --- |
| First setup, or finish an incomplete setup | `python3 scripts/setup.py` |
| Check prerequisites, models, and index | `python3 scripts/sandig.py doctor` |
| Start the local app | `python3 scripts/sandig.py start` |
| Rebuild after updating sources/workbook | `python3 scripts/sandig.py index` |
| Stop the app | Ctrl+C in the start terminal |

Open **http://127.0.0.1:8000** after startup. Keep Ollama running. A successful doctor check still needs a real cited-answer check before presenting.

## Update the workbook or a document

1. Edit the authorized file under `backend/source-downloads/`. Preserve source notes and provisional/uncertain labels.
2. If the workbook contains formulas, recalculate and save it in Excel or LibreOffice so cached values are available.
3. Stop the app, run `index`, then `doctor`, and start again.
4. Ask a new question and verify its PDF page or `Barangays` row against the original.

The manifest determines which sources are indexed. A changed PDF with a recorded checksum needs deliberate verification and an updated checksum. Use the [ingestion guide](02-document-ingestion.md) when adding or replacing a source. The browser catalog is a metadata viewer, not an upload/publish dashboard.

## Controls that matter

- **Answer mode:** Document RAG is the default; Local AI remains optional conversational assistance.
- **Web search:** Independent and Off by default. In Document RAG it adds supplementary links, not new verified document evidence. Pasted question text can be sent to the search provider when enabled.
- **Model:** `qwen2.5:3b` is the default answer model. `qwen3-embedding:0.6b` builds/searches vectors and is not the answer-model choice.
- **Knowledge status:** Resolve missing/stale index or unavailable model messages before relying on a document demonstration.
- **Citations:** Check the actual page or worksheet row, excerpt, date, and local/private/unverified qualifications.

Root environment settings `SANDIG_KNOWLEDGE_MANIFEST` and `SANDIG_LOCAL_INDEX_DIR` select the private manifest/index. `SANDIG_CHAT_MODEL` and `SANDIG_EMBEDDING_MODEL` select the defaults. Restart after settings changes; rebuild after an embedding change. Keep service tokens and provider keys out of Git and screenshots.

## When something fails

Start with the displayed readiness message and `doctor`. Check that Ollama is open, the tracked `backend/source-downloads/manifest.json` and source files are present, and only one launcher owns ports 8000/8001. A missing source, incomplete answer, or uncertain worksheet value should stay visible as a limitation; it is not a reason to invent an answer.

The old PostgreSQL wizard is preserved in the [historical operator guide](legacy-postgresql-wizard.md). The [legacy dictionary guide](10-curated-answers.md) concerns explicit API compatibility/authoring and does not populate the new private index.

Use the [README](../../README.md), [architecture](../architecture.md), [final presentation](../final-presentation.md), and [validation](../validation.md) as the current references.

# 07 - Maintain the local presentation setup

The supported presentation path is the local launcher from [getting started](01-getting-started.md). It binds Laravel and FastAPI to loopback and uses local Ollama, the tracked knowledge sources, embedded Chroma, SQLite scaffolding, and file-backed sessions/cache. The old PostgreSQL/ZeroTier demonstration and dump commands are retained as a [historical workflow](legacy-postgresql-maintenance.md), not the current setup.

## Before a demonstration

Run `python3 scripts/sandig.py doctor` (Windows: `py -3.12 scripts/sandig.py doctor`), start the app, and verify an actual cited answer. Confirm Document RAG is selected, web is Off unless deliberately demonstrating it, and the private source qualifiers remain visible. Open the source originals locally for page/row verification. Use [the presentation guide](../final-presentation.md) and [validation](../validation.md) for the actual evidence and limits.

Keep the start terminal open. Ctrl+C stops the application server process trees. Ollama is a separate application and must remain running during use. Avoid starting a second launcher on the same ports.

## Back up the right material

Stop the app and ingestion before copying an index or application state. Keep protected copies of:

- The code revision and intentional uncommitted changes.
- The authorized `backend/source-downloads/` pack, including originals, workbook, manifest, sidecars, and source/permission notes.
- The configured private index directory if preserving it saves a rebuild.
- Root/Laravel environment settings and the application key through an appropriate private channel.
- SQLite and Laravel session files only if the application's saved state needs preserving; these may contain conversation text and source excerpts.

Git preserves the committed code and knowledge-source revision. Keep credentials, sessions, local databases, and generated-index backups separate. A restored index must match its manifest, source files, and embedding identity. Verify a backup in a disposable copy with separate state and ports before relying on it; do not overwrite the working demo to test restoration.

## Update sources or code

After changing the workbook, PDF, sidecar, manifest, or embedding model, follow [document ingestion](02-document-ingestion.md), rebuild, run doctor, and verify fresh citations. Old saved chats remain historical snapshots.

After changing dependencies or application code, use the [test guide](06-testing-and-evaluation.md) and review the actual results. If an update fails, restore a compatible verified code/configuration/source/index set rather than mixing an old index with changed sources. Keep credentials and private passages out of shared diagnostics.

The local scripts do not implement public hosting, HTTPS authentication for remote users, a production process supervisor, or a validated Docker deployment. Their loopback startup should not be widened merely to work around a connectivity problem. Public use requires a separate deployment and source-permission review.

Current references: [README](../../README.md), [architecture](../architecture.md), [presentation](../final-presentation.md), and [validation](../validation.md).

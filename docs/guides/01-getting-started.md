# 01 - Getting started with Document RAG

The default application retrieves from the bundled PDF/XLSX sources and uses a local Ollama model to generate a cited answer. Start here for the current macOS or Windows presentation workflow. The earlier PostgreSQL/ZeroTier setup is preserved separately as a [historical guide](legacy-postgresql-setup.md).

## Prerequisites

Use Python **3.12**, PHP **8.4.1 or newer** (8.5 tested), Composer **2**, Node **22.12 or newer** (24 tested), and Ollama. The setup script validates runtime versions. If `python3` resolves to an unsupported version on macOS, use the installed `python3.12` executable instead. On Windows, `py -3.12` selects the intended interpreter.

Clone or update the repository. Its tracked `backend/source-downloads/` folder contains the PDFs, page-text sidecars, workbook, maps, manifest, and provenance; no separate ZIP extraction is required. Confirm that `backend/source-downloads/manifest.json` exists. Keep the originals in that folder rather than `main/public/`. Preserve a separate copy of any local workbook/source edits before updating an older checkout that ignored these files.

Open the Ollama app, or run `ollama serve` in another terminal. Complete the first installation and model downloads while internet access is available. The document pipeline then runs locally; optional web providers still require connectivity.

## Install and check

From the repository root on macOS/Linux:

```bash
python3 scripts/setup.py
python3 scripts/sandig.py doctor
```

On Windows PowerShell:

```powershell
py -3.12 scripts/setup.py
py -3.12 scripts/sandig.py doctor
```

Setup creates the project virtual environment, installs Python/Composer/npm dependencies, synchronizes the service token, preserves an existing valid Laravel application key, prepares SQLite and file-backed sessions/cache, builds assets, pulls the chat and embedding models, and indexes the private sources. PostgreSQL is not needed for this workflow.

`doctor` checks runtime/dependency availability, local credentials, model tags, and index status. A successful preflight is not an answer-quality benchmark: still verify a real cited answer on the presentation machine. Current execution results and platform limits are recorded in [validation](../validation.md).

`setup.py --skip-models` installs the application without downloading models or building an index. It is useful for code work, but it does not prepare a functioning RAG demonstration.

## Verify the browser bridge

Start both application servers from the same terminal:

```bash
python3 scripts/sandig.py start
```

Windows equivalent:

```powershell
py -3.12 scripts/sandig.py start
```

The launcher checks its fixed ports, starts FastAPI on `127.0.0.1:8001` and Laravel on `127.0.0.1:8000`, and waits for their health responses. Open **http://127.0.0.1:8000**. Keep the terminal and Ollama open. Ctrl+C stops the application servers; it does not close the independently running Ollama app.

Check that **RAG** is selected beside the message box and **Web search** is Off. The knowledge panel should report a usable local index. Open **Knowledge sources**, then ask a question you have verified on a source page or worksheet row. Compare the answer, numbered citation, locator, and excerpt with the original. Reload the chat to verify that the completed result remains visible.

Use the [final presentation guide](../final-presentation.md) for the live sequence. Switch to **LLM** for general conversational assistance. Web search is available in both modes and keeps its current setting when you switch modes. Each submitted message saves both choices for the next question and reload. Keep the document-grounded path explicit when explaining RAG; generated LLM wording does not have the same Ctrl+F guarantee as a source quotation.

## Common problems

| Message or symptom | Action |
| --- | --- |
| Runtime not on PATH / unsupported version | Install or select the prerequisite, reopen the terminal, and rerun setup |
| Shared token missing or mismatched | Rerun setup to synchronize the local files; do not copy a token into browser JavaScript or logs |
| Invalid existing Laravel key | Preserve the original key if encrypted sessions must remain readable; follow the setup error instead of silently replacing it |
| Manifest missing | Restore/update `backend/source-downloads/` from the repository or correct `SANDIG_KNOWLEDGE_MANIFEST` |
| Index missing or stale | Run `scripts/sandig.py index`, then `doctor` using the same Python launcher as above |
| Workbook formula has no cached result | Recalculate and save the workbook in Excel or LibreOffice, then rebuild the index |
| Ollama/model unavailable | Open Ollama and rerun setup to finish model downloads; confirm the configured tags |
| Port 8000 or 8001 already in use | Stop the old application launcher before starting another instance |
| Cached Laravel configuration | In `main/`, run `php artisan config:clear`, then start again |
| Unavailable or insufficient-evidence answer | Read the readiness message and verify source coverage; do not switch to invented guidance to mask the failure |

Knowledge inputs are tracked; credentials, generated indexes, model weights, sessions, and installed dependencies remain outside Git. Source changes, including files received through `git pull`, require a rebuild; use [document ingestion](02-document-ingestion.md). See the [README](../../README.md), [architecture](../architecture.md), and [validation](../validation.md) for the current contract and recorded checks.

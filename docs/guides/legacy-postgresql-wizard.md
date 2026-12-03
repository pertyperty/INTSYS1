# Historical PostgreSQL operator wizard

> **Historical workflow — superseded for the current presentation.** The instructions below record an earlier Windows/PostgreSQL or dictionary-based revision. They are retained for context, not as the current setup or evidence of current test results.
>
> Use the [README](../../README.md), [architecture](../architecture.md), [final presentation](../final-presentation.md), and [validation](../validation.md) for the Document RAG revision. The current default uses the private PDF/XLSX pack, embedded Chroma, and local Ollama; PostgreSQL is optional legacy tooling.

## Archived instructions

**Original title: 09 - Easy Operator Cheat Sheet (No RAG Jargon)**

**Adding a default chat answer?** Edit `backend/data/source-downloads/dictionary/`, not the document upload menu. Validate and restart FastAPI using the [dictionary guide](10-curated-answers.md). Model settings affect Local AI or indexing; search is optional in both answer modes.

Use this 1-page guide when you want to **add a document**, **change a setting**, or **edit a canned response** without memorizing CLI flags.

---

### 1. Open the Easy Operator Helper

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m sandig.rag_operator_wizard
```

You will see a simple numbered menu:

- **1) Add a document** — Guided Q&A. Drag and drop a `.txt` or `.md` file, answer plain questions (title, publisher, URL, hazards), preview the extracted text, and choose whether to publish immediately. No hand-written `manifest.json` needed.
- **2) View or change global settings (`.env`)** — Toggle live weather, USGS earthquake feed, Ollama models, or Brave Search key without editing `.env` by hand. Secrets are masked on screen.
- **3) List or deactivate documents** — See every staged/active document and turn off outdated ones by number.
- **4) Initialize database tables** — Safe one-time setup (can be re-run anytime).

Direct shortcuts:
- `.\.venv\Scripts\python.exe -m sandig.rag_operator_wizard add`
- `.\.venv\Scripts\python.exe -m sandig.rag_operator_wizard settings`
- `.\.venv\Scripts\python.exe -m sandig.rag_operator_wizard list`

---

### 2. Global Settings Quick Reference (`.env`)

All backend settings live in the repo-root `.env` file (template: `.env.example`). Restart FastAPI after changing any setting.

| Setting | Default | What it does |
| --- | --- | --- |
| `SANDIG_ENABLE_RAG_CHAT` | `true` | Turn local Ollama + Chroma RAG retrieval on/off in chat (emergency safety rules always run first) |
| `SANDIG_ENABLE_LLM_FALLBACK` | `true` | Enable live local Ollama AI chat (`llama3.1:8b` default; approved documents always take priority once published) |
| `SANDIG_ENABLE_WEATHER` | `true` | Turn live Open-Meteo weather feed on/off (separate from browser Web search toggle) |
| `SANDIG_ENABLE_USGS` | `false` | Turn supplementary USGS earthquake feed on/off (separate from browser Web search toggle) |
| `SANDIG_CHAT_MODEL` | `llama3.1:8b` | Default local Ollama chat model (users can also switch installed models in **Model & settings**) |
| `SANDIG_EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | Local Ollama model used when publishing and searching approved documents |
| `SANDIG_CPU_ONLY` | `false` | Set `true` if running Ollama without GPU |
| `SANDIG_CHROMA_DIR` | `.sandig-index` | Folder where local document vectors are stored |
| `SANDIG_BRAVE_SEARCH_KEY` | *(blank)* | Optional Brave Search API key; when blank, Web search uses the free Wikipedia API fallback |

---

### 3. Where to Edit Built-In Safety & Offline Fallback Responses

- **Editable default replies and Local AI offline fallback:** `backend/data/source-downloads/dictionary/` (English/Filipino prompts, answers, and citations alongside their archived PDFs).
- **Instant emergency alerts, prompt-injection/off-topic refusals, and safety rules:** `backend/sandig/llm_rag_safety.py` and `backend/data/policy_safety.json`

After editing either file, restart FastAPI (`.\.venv\Scripts\python.exe -m uvicorn sandig.llm_rag_api:create_app --factory --app-dir backend --host 0.0.0.0 --port 8001 --env-file .env --no-proxy-headers`) and run `.\.venv\Scripts\python.exe -m pytest backend/tests -q` from the repo root to verify everything still passes.

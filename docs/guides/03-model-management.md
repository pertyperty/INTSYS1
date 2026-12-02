# 03 - Manage and compare local models

Ollama is optional for chat. The default retrieval-only mode never calls a model. To test generation, choose **Local AI — LLM generation** in **Model & settings** and save. For the checked-in Modelfile and the prompt-case drafting workflow, see [Edit the answer dictionary](10-curated-answers.md#3-use-llama-to-draft-prompt-variants-only).

## Purpose and prerequisites

Use the local Ollama runtime (`http://127.0.0.1:11434`) for streaming chat, approved-document RAG, and offline model comparisons. Start Ollama, finish [getting started](01-getting-started.md), and ensure enough disk space and RAM/VRAM for the models.

- **Default chat model:** `llama3.1:8b` (set via `SANDIG_CHAT_MODEL` in root `.env`; also selectable live in the browser under **Model & settings** along with any other installed non-embedding Ollama chat model such as `gemma3:4b` or `qwen3:4b`).
- **Embedding model:** `qwen3-embedding:0.6b` (`SANDIG_EMBEDDING_MODEL`). Changing it requires reindexing approved documents ([document ingestion guide](02-document-ingestion.md)).
- **Browser parameter controls:** Under **Model & settings** in the sidebar, you can adjust `model`, `response_detail`, `temperature` (`0.0–1.5`), `top_p` (`0.1–1.0`), `max_tokens` (`64–2048`), `num_ctx` (`1024–16384`), and an optional custom `system_prompt` per browser session. Restart FastAPI after editing root `.env`.

## Install, switch and verify

From the repository root in PowerShell, use `ollama` on PATH or the default Windows executable:

```powershell
$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
& $ollama --version
& $ollama list
& $ollama pull llama3.1:8b
& $ollama pull gemma3:4b
& $ollama pull qwen3-embedding:0.6b
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m sandig.llmrag_smoke ollama
```

FastAPI's `GET /api/v1/models` automatically discovers installed non-embedding models from local Ollama and populates the **Local AI model** dropdown in Laravel.

## Benchmark or troubleshoot

Run the [offline comparison](06-testing-and-evaluation.md) and inspect exact tag digests in the JSON output. Note that the saved Phase 7 benchmark (`docs/evaluation-runs/phase-7-local.json`) compared `qwen3:4b` vs `gemma3:4b`; a formal benchmark run including `llama3.1:8b` is still open. If VRAM is tight, close competing workloads or set `SANDIG_CPU_ONLY=true` in root `.env` and restart FastAPI.

## Completion checklist

- [ ] `llama3.1:8b` and `qwen3-embedding:0.6b` installed and visible in `& $ollama list` and the browser **Model & settings** dropdown.
- [ ] Streaming chat works with Web search both On and Off; switching models or tuning temperature/max tokens applies to subsequent turns.
- [ ] Approved-document RAG is verified against a vetted source (labeled `Partially supported` for generated prose), and any embedding change is reindexed.

Official references: [Ollama CLI](https://docs.ollama.com/cli), [chat API](https://docs.ollama.com/api/chat), [running models API](https://docs.ollama.com/api/ps).

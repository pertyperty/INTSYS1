# 03 - Manage the local embedding and answer models

**Document RAG requires local Ollama for embeddings and answer generation.** Local AI is an optional second mode using the installed chat models. Deterministic safety/refusal replies and the legacy dictionary are separate paths; they do not demonstrate document RAG by themselves.

## Current model roles

| Setting | Default | Effect of a change |
| --- | --- | --- |
| `SANDIG_EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | Rebuild the private index before querying with the new embedding model/digest |
| `SANDIG_CHAT_MODEL` | `qwen2.5:3b` | Restart the app and verify grounded answers with the new default; embedding vectors do not need rebuilding solely because the answer model changes |
| `SANDIG_CPU_ONLY` | `false` | Requests CPU-only model options when enabled; test actual behavior and speed on the presentation machine |

The selected chat model and generation settings also live in the browser session. An existing saved model selection can override the server default for that session. Select the intended model under **Model & settings** before evaluating a change.

## Install and verify

The normal [setup script](01-getting-started.md) pulls both default tags. With Ollama running, the equivalent model commands are:

```bash
ollama pull qwen3-embedding:0.6b
ollama pull qwen2.5:3b
ollama list
```

Run `python3 scripts/sandig.py doctor` from the repository root, or `py -3.12 scripts/sandig.py doctor` on Windows. The readiness check covers configured models and the private index. The browser model dropdown lists chat models; the embedding model is not an answer-model choice.

Change root environment settings only in the ignored local file, then stop and restart the app. If the embedding tag or digest changed, follow [document ingestion](02-document-ingestion.md) and rebuild first. Do not retag a model while an ingestion is running.

## Evaluate a model change

Keep the source pack, questions, retrieval configuration, and response settings constant. Compare a direct source question, a paraphrase, a worksheet question, an unsupported question, a current-safety request, and an English/Filipino pair. Check the cited pages and every material claim, not just whether the answer sounds fluent.

Document RAG buffers generation until completion and citation checks finish. A wait before the answer appears is expected; it is not progressive token display. Local AI retains progressive streaming and must report interruptions clearly. Lower output budgets can truncate generation; larger contexts/models can increase memory use. The RAG generator reserves a minimum context budget for its source passages even when an old session saved a smaller value.

Additional instructions may influence wording but cannot replace the grounding/safety rules. A valid citation identifier is necessary, not sufficient, for factual accuracy. Record actual hardware, model tag/digest, settings, completion state, locators, and observed duration when making a comparison.

The old `qwen3:4b`/`gemma3:4b` benchmark and previous `llama3.1:8b` defaults are [historical records](../evaluation.md); they are not measurements of the current default. See [validation](../validation.md) for the results actually obtained on this revision, and [the test guide](06-testing-and-evaluation.md) for the procedure.

Official references: [Ollama CLI](https://docs.ollama.com/cli), [embeddings API](https://docs.ollama.com/api/embed), and [chat API](https://docs.ollama.com/api/chat). Current project context: [README](../../README.md), [architecture](../architecture.md), and [presentation](../final-presentation.md).

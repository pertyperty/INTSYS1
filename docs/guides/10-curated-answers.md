# 10 - Legacy answer dictionary and historical authoring workflow

> **Historical workflow — superseded for the current presentation.** The instructions below record an earlier Windows/PostgreSQL or dictionary-based revision. They are retained for context, not as the current setup or evidence of current test results.
>
> Use the [README](../../README.md), [architecture](../architecture.md), [final presentation](../final-presentation.md), and [validation](../validation.md) for the Document RAG revision. The current default uses the private PDF/XLSX pack, embedded Chroma, and local Ollama; PostgreSQL is optional legacy tooling.

Explicit API `answer_mode: retrieval` remains available for compatibility. The old browser label **RAG — retrieval only** is no longer a current mode choice, and dictionary matching is not semantic document RAG. Editing these JSON entries does not update the private index. For current source updates use [document ingestion](02-document-ingestion.md).

## Archived instructions

**Original title: 10 - Edit the answer dictionary**

### Purpose

**RAG — retrieval only** with **Web search Off** is the default defense mode. FastAPI retrieves the stored English or Filipino answer verbatim without Ollama, embeddings, Chroma, PostgreSQL, GPS, prior turns, or network calls. Laravel still needs its configured session store. The opt-in reference map is separate.

### 1. Add or edit a reviewed answer

**Prerequisites:** Complete [Windows setup](01-getting-started.md), open the repository in VS Code, and identify a reliable source with an exact section or page. Review source reuse terms. Public availability is not permission to republish entire documents or an endorsement of SANDIG.

1. Use [core.json](../../backend/data/answers/core.json) as a template. Add an entry to an existing file or create a topic file with an `entries` array under `backend/data/answers/`. Every `.json` in that directory and its subdirectories loads on startup. Give each entry a unique lowercase hyphenated `id`. Keep safety policy in `backend/data/safety.json`, outside this answer directory.
2. In `prompts`, put full prompts or short phrases you want to match. Include both English and Filipino. Case, punctuation, and spacing are normalized, so do not add duplicates like `Go-bag checklist` and `go bag checklist?`. Start with explicit prompts; the two existing optional full-match regular expressions are for controlled legacy phrasing, not broad keyword matching.
3. Fill in both `answers.en` and `answers.fil`. Write a short paraphrase specific to the reviewed prompts. In `citations`, keep `kind` as `curated_guidance` and supply the exact title, publisher, HTTPS URL, and section or publication date if verified. If a date is unknown, omit it. Do not enter unverified contact numbers, current warnings, shelter availability, property-level safety judgments, or hazard classifications.
4. For greetings and no-match wording, edit `fallbacks` in `core.json`. For emergency cases, language signals, and routing patterns, see [safety.json](../../backend/data/safety.json). Test those changes independently. Do not use generated emergency instructions. Approved-document ingestion remains separate; uploading a PDF does **not** create a dictionary entry.

### 2. Validate and test

From the repository root in PowerShell:

```powershell
Push-Location backend
try {
    ..\.venv\Scripts\python.exe -m sandig.rag_curated_answers
    ..\.venv\Scripts\python.exe -m pytest tests/test_rag_curated_answers.py tests/test_llmrag_api.py -q
} finally { Pop-Location }
```

Expect a report listing validated entries, prompts, and fallback records. Restart FastAPI after a successful edit; the dictionary is loaded once per process. Do not start a second FastAPI instance on the same port. If you see an invalid JSON, duplicate prompt, blank answer, or source URL error, fix the named record and rerun validation before restarting. If a well-formed question returns no match, check that it is in `prompts` and that it does not ask for a live or location-specific determination.

In a fresh browser session, leave **Model & settings → Answer mode** at **RAG — retrieval only**. With Ollama stopped, try:

| Question | Expected result |
| --- | --- |
| `How do I prepare for a typhoon?` | The English typhoon entry and a Baguio CDRRMO citation |
| `Paano maghanda sa bagyo?` | The same entry in Filipino |
| `Is there a storm here right now?` | The current-information limitation; no GPS prompt or live lookup |
| `My house is on fire!` | The stored emergency reply; test in chat only, do not call emergency services for a test |
| `How can I prepare for disaster recovery?` | No reviewed dictionary match; no invented answer |

For all four checks, ask `What should I pack in a go-bag?`. Save the answer mode under **Model & settings** and set **Web search** independently in the composer.

| Answer mode | Web search | Expected result |
| --- | --- | --- |
| RAG | Off (default) | Saved answer and citation with Ollama stopped. |
| RAG | On | Same saved answer, plus related links if found. No model starts. |
| Local AI | Off | With Ollama running, a generated reply without Brave/Wikipedia. Separately configured live feeds may still run. |
| Local AI | On | Generated reply with supplementary search context when available. Search results are not verification. |

For a local reference copy of the reviewed historical PAGASA PDF, run from the repository root:

```powershell
New-Item -ItemType Directory -Force backend/source-downloads | Out-Null
Invoke-WebRequest -UseBasicParsing 'https://pubfiles.pagasa.dost.gov.ph/pagasaweb/files/agriculture/tropical_cyclone/pdf/tc_agriculture_68cf7c16c6d5d.pdf' -OutFile backend/source-downloads/pagasa-tcws-reference.pdf
Get-FileHash backend/source-downloads/pagasa-tcws-reference.pdf -Algorithm SHA256
```

The reviewed copy had SHA-256 `4F058DB9033C3656537023B7425473AF98112BB329AD034D0929A937B762FBCC`. If it changes, review the copy again. This ignored local file is a historical bulletin, not a current alert. The dictionary cites the evergreen PAGASA wind-signal reference instead.

### 3. Use Llama to draft prompt variants only

With `llama3.1:8b` already installed and Ollama running, use the repository-root [Modelfile](../../Modelfile). If Ollama is not on PATH, use the executable path from the [model guide](03-model-management.md).

```powershell
ollama show --modelfile llama3.1:8b
ollama create sandig-case-drafter -f .\Modelfile
ollama run sandig-case-drafter "Entry: typhoon. Scope: before a typhoon, no live alerts. Known question: How do I prepare for a typhoon? Suggest 5 English and 5 Filipino aliases."
```

Expect a proposed JSON array, not a saved record. Discard unrelated or ambiguous suggestions, review the Filipino phrasing, and copy only approved aliases into `prompts`. This tag is for authoring, not the default chat model. There is no automatic import, training, or publication.

### Completion checklist and references

- [ ] Both language versions answer the same question and match the cited source.
- [ ] Validated JSON, restarted FastAPI, and reproduced the exact saved answer with Ollama stopped.
- [ ] Checked a similar but unsupported prompt, a live or local question, and an emergency test case.
- References: [Baguio CDRRMO Hazards](https://www.cdrrmo.baguio.gov.ph/advisory/hazards) (public evergreen guidance, no visible publication date), [PAGASA severe weather bulletins](https://pagasa.dost.gov.ph/tropical-cyclone/severe-weather-bulletin) (live source to consult directly), and [Ollama Modelfile reference](https://docs.ollama.com/modelfile).

# 06 - Test the current Document RAG revision

Use [validation](../validation.md) for actual results, test counts, environment details, and outstanding limits. This guide describes what to run; it does not claim those checks have passed on every machine. [Earlier evaluation results](../evaluation.md) are historical and must not be presented as a benchmark of the current model or private corpus.

## Separate the types of evidence

Automated regressions use synthetic data and controlled model/provider responses to test contracts, retrieval mechanics, safety routing, and failures. A live-model check separately tests the bundled sources, Ollama model, and presentation hardware. Neither alone proves all answers accurate or establishes independent bilingual/accessibility review.

Run `scripts/sandig.py doctor` before a live test, using `python3` on macOS/Linux or `py -3.12` on Windows. It is a preflight, not a generation-quality test. Follow [getting started](01-getting-started.md) to launch the app.

## Browser acceptance checklist

| Scenario | What to verify |
| --- | --- |
| Fresh session | Document RAG selected, web Off, clear knowledge readiness, private/historical qualifications visible |
| Known PDF question | Answer is supported by the retrieved text; numbered citations identify the correct original PDF page and excerpt |
| Paraphrase | Relevant evidence can be found without an exact stored question alias; compare the resulting claims with the source |
| Workbook question | Actual `Barangays` row and qualification fields appear; no fabricated PDF page or official rating |
| Unsupported question | Clear insufficient-evidence/refusal behavior rather than an invented source-backed answer |
| Current safety request | Historical references do not certify a safe house/route, an open shelter, or a live warning |
| Simulated emergency and unrelated request | Correct deterministic safety/scope routing; do not call real emergency services during a test |
| RAG completion and reload | Only a completed validated result is shown as finished guidance; page/row citations and qualifications survive reload |
| Interrupted Local AI stream | Clear failure state rather than treating early EOF or partial output as a completed saved answer |
| Mode and web controls | Local AI remains available; web preference is independent; return to Document RAG for the RAG demonstration |
| Conversation isolation | A separate browser session cannot read another session's history; deletion during a pending stream does not restore deleted history |
| Optional Local AI GPS | Denial leaves chat usable; editing the draft during the permission wait does not alter the originally submitted question or erase the newer draft |
| Mobile and keyboard UI | Chat and source drawers contain keyboard focus and close correctly; inspect citations and controls at presentation zoom |

An explicit completed refusal or unavailable message can be stored as a valid response. The failure requirement is that incomplete generated text must not be presented as successful guidance. After a browser/network interruption, reload before retrying to inspect the server's actual saved state.

## Automated checks

From the repository root on macOS/Linux:

```bash
.venv/bin/python -m pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest backend -q
.venv/bin/python -m pip check
```

Windows equivalents:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend -q
.\.venv\Scripts\python.exe -m pip check
```

From `main/` on either platform:

```bash
php artisan test
php vendor/bin/pint --test
npm run build
composer audit
npm audit
```

Keep ordinary regression fixtures synthetic and isolated from the bundled source files. Keep credentials, local conversations, and unrelated private material out of logs, screenshots, and issue reports. Run any additional live-source tests against the intended local source revision.

## Record live observations

Record the code revision, source/index fingerprint, model tags/digests, hardware, selected settings, exact question, cited page/row, observed answer, completion/refusal result, and measured duration. Separate cold-start observations from warmed requests. Mark failures and untested cases explicitly; do not convert an old model's timing or a mocked pass into a live result.

Use [the final presentation sequence](../final-presentation.md) and verify each proposed answer in its original source. The historical PostgreSQL opt-in tests (`SANDIG_RAG_INTEGRATION` / `SANDIG_RAG_OLLAMA`) concern retained advanced tooling and require isolated PostgreSQL/Chroma/Ollama resources; they are not required to install the new default workflow. Follow their code fixtures before enabling them and never target an existing production catalog.

Current context: [README](../../README.md), [architecture](../architecture.md), and [validation](../validation.md).

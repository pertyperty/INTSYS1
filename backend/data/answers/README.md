# Stored Answer Dictionaries (`backend/data/answers/`)

`backend/sandig/rag_curated_answers.py` recursively loads every `*.json` file in this directory on FastAPI startup. Entries are grouped by publisher/scope so each topic has one home without duplicate prompts or split files:

| File | Scope & Publisher | Contents |
| --- | --- | --- |
| `core.json` | Core national/international baseline + shared fallbacks | `preparedness` (FEMA Ready), `landslide` (USGS), `earthquake-safety` (PHIVOLCS), plus the 7 required `fallbacks` (`greeting`, `check_in`, `thanks`, `profanity`, `out_of_scope`, `unverified`, `missing`). |
| `baguio-preparedness.json` | Baguio City CDRRMO (`CDRRMO-BAGUIO - Hazards`) | All 7 Baguio CDRRMO preparedness entries: `typhoon`, `typhoon-indoor-shelter`, `evacuation-plan`, `landslide-signs`, `flood-preparation`, `floodwater-crossing`, and `post-disaster-reentry`. |
| `pagasa-guidance.json` | DOST-PAGASA (`Floods`, `Tropical Cyclone Wind Signal`) | `flood-recovery-electrical-safety` and evergreen definitions `pagasa-wind-signal-1-definition` through `pagasa-wind-signal-5-definition`. |

## Relationship to other data folders

- **Emergency routing & policy (`../safety.json`):** Kept outside `answers/` so deterministic 911/emergency overrides, language signals, and scope patterns stay isolated from preparedness FAQs.
- **Cited PDF audit archive (`../source-downloads/dictionary/`):** Holds original FEMA/Ready.gov PDFs cited via `archive_path` + `archive_sha256` in `core.json` and `../safety.json`. These files are verified by `backend/tests/test_rag_curated_answers.py` and are **not** indexed into `manifest.json`.
- **Indexed document RAG pack (`../source-downloads/manifest.json`):** Separate from these dictionaries. Editing a JSON file here updates reviewed stored FAQ answers (after restarting FastAPI), not the embedded Chroma document index.

## Validation

From the repository root:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m sandig.rag_curated_answers
.\.venv\Scripts\python.exe -m pytest backend/tests/test_rag_curated_answers.py -q
```

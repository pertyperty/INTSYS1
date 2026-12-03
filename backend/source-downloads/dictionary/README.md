# Answer Dictionaries & Cited Source PDFs (`backend/source-downloads/dictionary/`)

This folder unifies SANDIG's reviewed bilingual FAQ answer dictionaries (`*.json`) with the unchanged FEMA/Ready.gov PDFs cited by those answers and by `backend/data/safety.json`. It is loaded directly by `backend/sandig/rag_curated_answers.py` and is **not** an input to `../manifest.json` (the embedded Chroma document index).

## Stored answer dictionaries (`*.json`)

`backend/sandig/rag_curated_answers.py` recursively loads every `*.json` file in this directory on FastAPI startup. Entries are grouped by publisher/scope so each topic has one home without duplicate prompts or split files:

| File | Scope & Publisher | Contents |
| --- | --- | --- |
| `core.json` | Core national/international baseline + shared fallbacks | `preparedness` (FEMA Ready), `landslide` (USGS), `earthquake-safety` (PHIVOLCS), plus the 7 required `fallbacks` (`greeting`, `check_in`, `thanks`, `profanity`, `out_of_scope`, `unverified`, `missing`). |
| `baguio-preparedness.json` | Baguio City CDRRMO (`CDRRMO-BAGUIO - Hazards`) | All 7 Baguio CDRRMO preparedness entries: `typhoon`, `typhoon-indoor-shelter`, `evacuation-plan`, `landslide-signs`, `flood-preparation`, `floodwater-crossing`, and `post-disaster-reentry`. |
| `pagasa-guidance.json` | DOST-PAGASA (`Floods`, `Tropical Cyclone Wind Signal`) | `flood-recovery-electrical-safety` and evergreen definitions `pagasa-wind-signal-1-definition` through `pagasa-wind-signal-5-definition`. |

> **Emergency routing & policy (`../../data/safety.json`):** Kept outside `source-downloads/` so deterministic 911/emergency overrides, language signals, and scope patterns stay isolated from preparedness knowledge sources.

## Cited PDF audit archive (`*.pdf`)

These copies preserve the original bytes downloaded from FEMA's Ready.gov on December 3, 2026. They support the specific guidance cited in `core.json` and `../../data/safety.json`; they are not Philippine alerts, local hazard assessments, or official endorsements of SANDIG.

| File | Original source and use |
| --- | --- |
| `ready-supply-kit-checklist.pdf` | [Ready.gov supply kit checklist](https://www.ready.gov/sites/default/files/2024-05/ready_supply-kit-checklist.pdf), for general emergency supplies. |
| `fema-hazard-info-sheets.pdf` | [FEMA Be Prepared for Any Hazard](https://www.ready.gov/sites/default/files/2025-02/fema_full-suite-hazard-info-sheets.pdf), including flood guidance on physical PDF page 12. Replaces the former flood PDF URL, which returned 404. |
| `fema-cert-hazard-annexes.pdf` | [FEMA Community Emergency Response Team Basic Training Participant Manual: Hazard Annexes](https://www.ready.gov/sites/default/files/2019.CERT_.HazardAnnexes.PM_.FINAL_.508c.pdf), retained as an attributed, unchanged agency-issued training reference. |

Follow [Ready.gov's publication guidance](https://www.ready.gov/publications) when reproducing its materials: preserve the originals and do not imply government endorsement. The dictionaries and `../../data/safety.json` hold the corresponding `archive_path` (relative to `backend/source-downloads/`), `archive_sha256`, and original HTTPS URLs.

## Validation

From the repository root:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m sandig.rag_curated_answers
.\.venv\Scripts\python.exe -m pytest backend/tests/test_rag_curated_answers.py -q
```

# Answer Dictionaries & Cited Source PDFs (`backend/data/source-downloads/dictionary/`)

This folder unifies SANDIG's reviewed bilingual FAQ answer dictionaries (`dict_*.json`) with the unchanged FEMA/Ready.gov PDFs (`ref_*.pdf`) cited by those answers and by `backend/data/policy_safety.json`. It is loaded directly by `backend/sandig/rag_curated_answers.py` and is **not** an input to `../manifest.json` (the embedded Chroma document index).

## Stored answer dictionaries (`dict_*.json`)

`backend/sandig/rag_curated_answers.py` recursively loads every `*.json` file in this directory on FastAPI startup. Entries are grouped by publisher/scope so each topic has one home without duplicate prompts or split files:

| File | Scope & Publisher | Contents |
| --- | --- | --- |
| `dict_core.json` | Core baseline + shared fallbacks | `preparedness` (FEMA Ready), `landslide` (USGS), `earthquake-safety` (PHIVOLCS), plus the 7 required `fallbacks` (`greeting`, `check_in`, `thanks`, `profanity`, `out_of_scope`, `unverified`, `missing`). |
| `dict_baguio_preparedness.json` | Baguio City CDRRMO (`CDRRMO-BAGUIO - Hazards`) | All 7 Baguio CDRRMO preparedness entries: `typhoon`, `typhoon-indoor-shelter`, `evacuation-plan`, `landslide-signs`, `flood-preparation`, `floodwater-crossing`, and `post-disaster-reentry`. |
| `dict_baguio_ldrrm_plan.json` | City Government of Baguio / CDRRMC (`Baguio LDRRM Plan 2023-2025` & Contingency Plan Directories) | 10 entries covering the LDRRM vision & 4 thematic areas, 2020 Census population & Top 10 populated barangays, land area & Top 10 densest barangays, 4 major rivers/drainage catchments, 7 hospitals (988 beds), 16 district health centers, evacuation center tiers, climate/typhoon/78% landslide exposure, Baguio EOC Smart City Command Center directory, and Baguio City Fire & Rescue stations directory. |
| `dict_baguio_earthquake_plan.json` | City Government of Baguio / CDRRMC (`Contingency Plan for Earthquake - Nov 2025`) | 4 entries covering plan goal & 7 objectives, Philippine Fault splays & local Baguio faults, 1990 vs. worst-case M7.2–7.4 scenario table, and 8 response clusters & lead offices. |
| `dict_baguio_hydromet_plan.json` | City Government of Baguio / CDRRMC (`Contingency Plan for Hydrometeorological Hazards - Nov 2025`) | 4 entries covering plan goal & scope, Typhoon Pepeng/Ondoy 2009 vs. Super Typhoon worst-case scenario table, CDRA Table 5 exposed population (83,975 across 60 barangays), and 8 response clusters & lead offices. |
| `dict_baguio_barangay_hazards.json` | City Government of Baguio / CDRRMC & SANDIG Workbook (`Barangay_Hazard_Risk_Assessment_Completed.xlsx`) | 9 entries covering the citywide 129-barangay hazard overview, worksheet label/mixed-range/uncolored definitions, 29 classified Forest Fire barangays, Sinkhole High/Very High summary, Seismic summary (0 Low/Moderate), Landslide distribution, 11 documented Flood-exposure barangays (Hydromet Table 5), 7 documented/suspect Fault-proximity barangays, and Physical-Environmental Vulnerability distribution. (Full 129-row machine-readable JSON export lives in `../provenance/barangay_hazards_129.json`.) |
| `dict_pagasa_guidance.json` | DOST-PAGASA (`Floods`, `Tropical Cyclone Wind Signal`) | 18 entries covering TCWS Signal No. 1–5 definitions, TCWS overview/local-wind/impact summaries, flood definition/types/flash floods/causes, flood bulletin categories, and before/during/after flood safety & mitigation. |
| `dict_phivolcs_earthquake.json` | DOST-PHIVOLCS / Project #MAGHANDA (`Earthquake Safety Guide for Family`, Dec 2022) | 7 entries covering the 72-hour earthquake kit, home preparation, family evacuation & communication plans, aftershocks, near-shore evacuation, HazardHunterPH / house-safety tools, and utility shutoff skills. |
| `dict_fema_preparedness.json` | FEMA Ready Campaign & FEMA P-2143 (`Be Prepared for Any Hazard`) | 18 entries covering go-bag documents/cash, medical/hygiene, kids/pets, tools/clothing, special earthquake situations, trapped-person signaling, extreme heat & heat illness signs, flood home protection & attic safety, landslide response, power outages/food/generator CO safety, thunderstorms/lightning, tsunami signs, volcanic ashfall, wildfires/forest fires, and post-disaster communication. |

> **Emergency routing & policy (`../../policy_safety.json`):** Kept outside `source-downloads/` so deterministic 911/emergency overrides, language signals, and scope patterns stay isolated from preparedness knowledge sources.

## Cited PDF audit archive (`ref_*.pdf`)

These copies preserve the original bytes downloaded from FEMA's Ready.gov on December 3, 2026. They support the specific guidance cited in `dict_core.json`, `dict_fema_preparedness.json`, and `../../policy_safety.json`; they are not Philippine alerts, local hazard assessments, or official endorsements of SANDIG.

| File | Original source and use |
| --- | --- |
| `ref_ready_supply_kit_checklist.pdf` | [Ready.gov supply kit checklist](https://www.ready.gov/sites/default/files/2024-05/ready_supply-kit-checklist.pdf), for general emergency supplies. |
| `ref_fema_hazard_info_sheets.pdf` | [FEMA Be Prepared for Any Hazard](https://www.ready.gov/sites/default/files/2025-02/fema_full-suite-hazard-info-sheets.pdf), covering earthquake, extreme heat, flood, landslide, power outage, thunderstorm, tsunami, volcano, and wildfire guidance. |
| `ref_fema_cert_hazard_annexes.pdf` | [FEMA Community Emergency Response Team Basic Training Participant Manual: Hazard Annexes](https://www.ready.gov/sites/default/files/2019.CERT_.HazardAnnexes.PM_.FINAL_.508c.pdf), retained as an attributed, unchanged agency-issued training reference. |

Follow [Ready.gov's publication guidance](https://www.ready.gov/publications) when reproducing its materials: preserve the originals and do not imply government endorsement. The dictionaries and `../../policy_safety.json` hold the corresponding `archive_path` (relative to `backend/data/source-downloads/`), `archive_sha256`, and original HTTPS URLs.

## Validation

From the repository root:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m sandig.rag_curated_answers
.\.venv\Scripts\python.exe -m pytest backend/tests/test_rag_curated_answers.py -q
```

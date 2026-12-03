# SANDIG knowledge sources

This tracked repository folder unifies all of SANDIG's knowledge sources inside `backend/data/source-downloads/`: the indexed PDFs and Excel workbook, supplementary national references, reviewed stored-answer dictionaries (`dict_*.json`) and their cited PDFs (`ref_*.pdf`), maps, and provenance records. Cloning or pulling the repository includes these inputs; a separate ZIP is not required. The canonical index manifest is `backend/data/source-downloads/manifest.json`. Follow the repository README and run setup, doctor, and start to prepare the local models and index.

The repository's `.gitattributes` preserves original source bytes across operating systems so recorded hashes remain stable. The two archived PAGASA HTML pages retain their captured whitespace; do not reformat them as application code.

## Directory layout & roles

| Location | Indexed by `manifest.json`? | Role & Contents |
| --- | --- | --- |
| Root (`*.pdf`, `*.pages.json`, `Barangay_Hazard_Risk_Assessment_Completed.xlsx`) | **Yes** (4 primary Baguio sources) | Three supplied Baguio City CDRRMC plans (`earthquake-contingency-2025-11.pdf`, `hydrometeorological-contingency-2025-11.pdf`, `ldrrm-plan-2023-2025.pdf`) with physical PDF-page text sidecars, plus the editable `Barangay_Hazard_Risk_Assessment_Completed.xlsx` workbook (only its `Barangays` sheet is indexed). Every root source file must be registered in `manifest.json`. |
| `supplementary/` | **Yes** (3 national reference sources) | Unchanged public PHIVOLCS family earthquake brochure (`phivolcs-family-earthquake-safety-2022.pdf`, printed December 2022) and project-prepared searchable archives of DOST-PAGASA's flood guidance (`pagasa-floods-reference.pdf`) and tropical cyclone wind-signal definitions (`pagasa-tcws-reference.pdf`), alongside their `.pages.json`, captured `.html`/`.main.txt`, `.sections.json`, and `.provenance.json` files. The PAGASA archives are academic reference copies, not agency-issued PDFs or current bulletins. |
| `dictionary/` | **No** (stored Q&A dictionaries + cited PDF archive) | Reviewed bilingual FAQ dictionaries covering all national references and all 4 Baguio CDRRMC sources (`dict_core.json`, `dict_baguio_preparedness.json`, `dict_baguio_ldrrm_plan.json`, `dict_baguio_earthquake_plan.json`, `dict_baguio_hydromet_plan.json`, `dict_baguio_barangay_hazards.json`, `dict_pagasa_guidance.json`, `dict_phivolcs_earthquake.json`, `dict_fema_preparedness.json`) loaded by `backend/sandig/rag_curated_answers.py`, alongside the unchanged FEMA/Ready.gov PDFs (`ref_*.pdf`) cited via `archive_path` + `archive_sha256` (verified in `backend/tests/test_rag_curated_answers.py`). See `dictionary/README.md` for schema, provenance, and validation. |
| `maps/` | **No** (visual reference) | Original uploaded raster map references (`*.webp`). Their names are retained to match workbook provenance. |
| `provenance/` | **No** (audit & QA records) | Structured hazard records — including the complete 129-barangay JSON data dictionary export (`barangay_hazards_129.json`) generated from `Barangay_Hazard_Risk_Assessment_Completed.xlsx` — plus reproducible sampling parameters and visual/data validation files supporting review without duplicating indexed evidence. |
| `manifest.json` | **Index authority** | Source identifiers, versions, provenance, SHA-256 checksums, and extraction locations for all seven indexed text/tabular sources. |

Two supplied PDFs retain their Confidential Copy markings, and their manifest metadata remains unchanged. This source folder is tracked; model weights, the generated index (`private/index/`), credentials, and local application state are not. Setup downloads the models and builds the local index, reporting the actual chunk count after indexing.

> **Sibling backend data files (`backend/data/`):** Deterministic 911/emergency overrides, language signals, and scope patterns stay in `backend/data/policy_safety.json`, and the official PSA Baguio barangay roster stays in `backend/data/roster_baguio_barangays.tsv`, isolated from the knowledge pack in `backend/data/source-downloads/`.

## Source interpretation

The contingency plans are dated November 2025 and the LDRRM plan covers 2023–2025. They are historical planning references. Scenario magnitudes, projected casualties, inventories and budgets are not current observations.

The workbook retains all 129 supplied barangay rows and distinguishes 153 provided worksheet cells, 47 documented localized exposure entries, 100 map estimates and 345 Not assessed primary hazard fields. All 645 primary cells have an explicit value/status. Eleven documented flood-exposure records are kept separately from physical-environmental vulnerability.

The image named `Flood Hazard map.webp` is actually titled Physical-Environmental Vulnerability Map. Its colors are not direct flood-susceptibility classifications. Rough estimates use only a sampled neighborhood around readable labels on a historical locator map; they are low confidence, not whole-barangay or parcel assessments. Uncolored forest-fire areas are unknown. No exact fault distances or safety clearances are inferred.

The original worksheet is preserved in `Original Upload`. `Hazard Evidence` records cell-level sources and uncertainty. `Sources and Method` contains the coverage summary and methods. The chatbot indexes only `Barangays` to avoid presenting the supporting tabs as independent evidence.

## Updates

Edit and save the completed workbook, then run `python3.12 scripts/sandig.py index` (Windows: `py -3.12 scripts/sandig.py index`) from the source repository root. Its current content is fingerprinted; old indexes become stale after changes. No static workbook checksum is required in the manifest. The supplied main sheet contains literal values; if you add formulas, recalculate and save cached results in Excel or LibreOffice first.

When replacing a PDF, verify its provenance/version, update its manifest checksum and either regenerate the matching page-text sidecar or remove `pages_file` so the PDF itself is extracted. Never pair a new PDF with an old sidecar. Rebuild the index and open several citations against the actual PDF before presenting.

## Presentation update

This pack integrates the team-processed `Barangay Hazard Levels.xlsx` into the runtime `Barangay_Hazard_Risk_Assessment_Completed.xlsx` workbook (`Barangays` and `Original Upload` tabs). All 129 Baguio City barangays now have processed map ratings for Physical-Environmental Vulnerability (129/129), Landslide (129/129), Sinkhole (129/129), and Seismic (129/129), plus 29 classified Forest Fire rows (100 uncolored areas remain explicitly marked `Not classified (uncolored on map)`, not zero risk). Each row is enriched with verified official context from the repository's own sources: PSA PSGC codes (`roster_baguio_barangays.tsv`), 2020 Census population (Earthquake Contingency Plan Nov 2025, Table 4 pp. 12–15; total 366,358), CDRA hydrometeorological exposure (Hydrometeorological Contingency Plan Nov 2025, Table 5 pp. 21–24), and density ranks / named evacuation and district health facilities (LDRRM Plan 2023–2025, Tables 1.1–1.2 and 1.12–1.14).

The PDF page-text sidecars (`*.pages.json`) are generated by `backend/sandig/rag_pdf.py`, which preserves reading order, reconstructs multi-column tables as Markdown pipe tables, converts typographic superscripts/subscripts to Unicode (`¹`, `²`, `m³`, `km²`, `CO₂`), and repairs mid-word PDF kerning splits.

After pulling or saving changed source files, rebuild the index (`scripts/sandig.py index`). Commit intended workbook/manifest/sidecar updates together for teammates. Start a new chat to see the current worksheet notes; existing chat messages are not rewritten. Source PDFs and map images are unchanged.

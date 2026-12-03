# SANDIG knowledge sources

This tracked repository folder supplies the actual documents, Excel workbook, maps, and provenance to the local application. Cloning or pulling the repository includes these inputs; a separate ZIP is not required. The manifest is `backend/source-downloads/manifest.json`. Follow the repository README and run setup, doctor, and start to prepare the local models and index.

The repository's `.gitattributes` preserves original source bytes across operating systems so recorded hashes remain stable. The two archived PAGASA HTML pages retain their captured whitespace; do not reformat them as application code.

## Contents

- Three supplied PDFs, with physical PDF-page text sidecars.
- `Barangay_Hazard_Risk_Assessment_Completed.xlsx`: the editable fourth source. The chatbot indexes its `Barangays` sheet directly.
- `supplementary/`: an unchanged original PHIVOLCS family earthquake guide (printed December 2022), plus project-prepared searchable archives of PAGASA's flood guidance and tropical cyclone wind-signal definitions. Original URLs, retrieval dates, literal text and provenance are retained. The PAGASA archives are explicitly academic reference copies, not agency-issued PDFs or current bulletins.
- `manifest.json`: source identifiers, versions, provenance and extraction locations.
- `dictionary/`: unchanged PDFs cited by the stored answers and emergency replies. See `dictionary/README.md` for provenance. These are not added to the document index.
- `maps/`: original uploaded raster references. Their names are retained to match workbook provenance.
- `provenance/`: structured hazard records, reproducible sampling parameters and visual/data checks. These support review; they are not indexed as extra independent sources.

Two PDFs retain their Confidential Copy markings, and their manifest metadata remains unchanged. This source folder is tracked; model weights, the generated index, credentials, and local application state are not. Setup downloads the models and builds an index under `private/index/`. There are seven registered text/tabular sources. Setup reports the actual chunk count after building the index.

## Source interpretation

The contingency plans are dated November 2025 and the LDRRM plan covers 2023–2025. They are historical planning references. Scenario magnitudes, projected casualties, inventories and budgets are not current observations.

The workbook retains all 129 supplied barangay rows and distinguishes 153 provided worksheet cells, 47 documented localized exposure entries, 100 map estimates and 345 Not assessed primary hazard fields. All 645 primary cells have an explicit value/status. Eleven documented flood-exposure records are kept separately from physical-environmental vulnerability.

The image named `Flood Hazard map.webp` is actually titled Physical-Environmental Vulnerability Map. Its colors are not direct flood-susceptibility classifications. Rough estimates use only a sampled neighborhood around readable labels on a historical locator map; they are low confidence, not whole-barangay or parcel assessments. Uncolored forest-fire areas are unknown. No exact fault distances or safety clearances are inferred.

The original worksheet is preserved in `Original Upload`. `Hazard Evidence` records cell-level sources and uncertainty. `Sources and Method` contains the coverage summary and methods. The chatbot indexes only `Barangays` to avoid presenting the supporting tabs as independent evidence.

## Updates

Edit and save the completed workbook, then run `python3.12 scripts/sandig.py index` (Windows: `py -3.12 scripts/sandig.py index`) from the source repository root. Its current content is fingerprinted; old indexes become stale after changes. No static workbook checksum is required in the manifest. The supplied main sheet contains literal values; if you add formulas, recalculate and save cached results in Excel or LibreOffice first.

When replacing a PDF, verify its provenance/version, update its manifest checksum and either regenerate the matching page-text sidecar or remove `pages_file` so the PDF itself is extracted. Never pair a new PDF with an old sidecar. Rebuild the index and open several citations against the actual PDF before presenting.

## Presentation update

This pack uses the updated upload Barangay Hazard Risk Assessment (1).xlsx. All 153 supplied primary hazard values are preserved, including 65 additions compared with the earlier raw upload. The standalone Presentation workbook and the runtime Completed workbook contain identical bytes; the runtime filename stays stable for the manifest. All 129 fault proximity fields remain Not assessed. Eleven supplied landslide values have scope notes for comparison with localized document exposure.

The original map sampling files retain the earlier candidate samples for review. The current workbook and current hazard_profiles.json identify which samples are actually used after updated supplied values take precedence. A sample point is not a polygon-wide or parcel-level finding.

After pulling or saving changed source files, rebuild the index. Commit intended workbook/manifest/sidecar updates together for teammates. Start a new chat to see the current worksheet notes; existing chat messages are not rewritten. Source PDFs and map images are unchanged by this presentation update.

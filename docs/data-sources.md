# Sources and evidence boundaries

## Current repository knowledge sources

The current presentation workflow defaults to **Document RAG**. It reads the tracked manifest at `backend/source-downloads/manifest.json`, extracts the supplied PDFs, the editable hazard workbook and the verified supplementary references listed below, and uses local Ollama embeddings with embedded Chroma. PostgreSQL is not required for this workflow. The original PostgreSQL source-approval catalog remains an optional, separate workflow.

The repository includes the source copies, page-text sidecars, maps, worksheet, manifest, and provenance under `backend/source-downloads/`. A fresh clone receives these inputs without a separate knowledge ZIP. Model weights and generated indexes remain local; run setup and check the knowledge-status endpoint after ingestion. Listing a source here does not prove that its current version has been indexed. Implementation: [local document store](../backend/sandig/local_rag.py), [architecture](architecture.md) and [API contract](api-contract.md).

| Manifest source ID | Source and version | Handling and interpretation |
| --- | --- | --- |
| `baguio-earthquake-plan` | Contingency Plan for Earthquake; November 2025 version | Supplied confidential copy. Historical planning evidence. Hypothetical scenarios, projected effects and resource inventories are not current incident reports or present availability. |
| `baguio-hydrometeorological-plan` | Contingency Plan for Hydrometeorological Hazards; November 2025 version | Supplied confidential copy. Historical planning evidence. Its named exposure table supports localized exposure, not a uniform classification of an entire barangay. |
| `baguio-ldrrm-plan` | Baguio Local Disaster Risk Reduction and Management Plan; 2023–2025 planning period | Bundled historical planning reference; its manifest does not mark it confidential. Planned works, budgets and facilities do not establish completion or current service availability. |
| `barangay-worksheet` | `Barangay_Hazard_Risk_Assessment_Completed.xlsx`; `classroom-review-2026-12-03` | Provisional worksheet. `source_type=worksheet`, `verification_status=unverified`, `reviewed=false`, `historical=true`, `confidential=true`. The importer reads the actual `Barangays` sheet. |

These four supplied entries use `publication_date=null`: the version labels and planning period do not justify inventing an exact publication date. The three supplied PDF entries carry `verification_status=local` and `reviewed=false`. Original Confidential Copy markings and manifest flags are preserved. **Repository inclusion and successful ingestion do not establish agency endorsement or independently verified advice.** The local manifest is not the legacy PostgreSQL approval gate.

### Public supplementary references acquired for this revision

The final corpus has **seven indexed sources: six PDFs and one XLSX**, producing **540 page/row-bounded chunks**. The PDFs contain 338 physical pages in total, including image-only pages that are not invented as text. The supplied six raster maps are separate viewing assets, not extra text documents or a geospatial database.

| Manifest source ID | Genuine source and edition | Local artifact and coverage |
| --- | --- | --- |
| `phivolcs-family-earthquake-guide` | **Earthquake Safety Guide for Family**, DOST-PHIVOLCS / Project #MAGHANDA; visibly printed December 2022 | Original unchanged two-page PDF, linked from [PHIVOLCS General Information Products](https://www.phivolcs.dost.gov.ph/general-information-products/). Covers household preparation, emergency supplies, family communication, drills and protective actions. Native PDF text is searchable; multi-column reading order needs care. |
| `pagasa-floods-reference` | **Floods**, DOST-PAGASA Learning Tools; publication date not stated | One-page project-prepared archive of selected literal [PAGASA flood guidance](https://www.pagasa.dost.gov.ph/learning-tools/floods). Five selected sections, 335 source-body words. Older warning protocols and selected ambiguous instructions are excluded and documented. |
| `pagasa-tcws-reference` | **Tropical Cyclone Wind Signal**, DOST-PAGASA Learning Tools; source states system effective March 23, 2022 | Three-page project-prepared archive of the [PAGASA TCWS definitions](https://www.pagasa.dost.gov.ph/learning-tools/tropical-cyclone-wind-signal), with overview and signals 1–5. Six source sections, 1,218 source-body words. The definitions are not a signal currently raised in any locality. |

All three were retrieved on **December 2, 2026**. The exact publication day is left null. A brochure's printed month, the TCWS system's effective date, and a webpage retrieval date are different facts. Original titles/publishers, HTTPS URLs, checksums, extraction checks and acquisition notes are retained under `backend/source-downloads/supplementary/` and `provenance/`.

The PHIVOLCS brochure remains visually and byte-for-byte unchanged. The two PAGASA PDFs prominently say **SANDIG public reference archive**, academic use, and **not an agency-issued PDF or current bulletin**. They contain selected original source wording, including source typos; they use no agency logos or third-party images. Their sidecars index only the literal source text, with exact physical PDF-page locators. Project headings and selection notes are excluded from RAG quotations. Every sidecar passage was checked against both the source text and its rendered PDF page.

No fabricated CDRRMO letters, seals, signatures, approval statements, incident reports or invented official findings were produced. A blocked DOST RED Book and a PHIVOLCS Drive file that disallowed downloading were excluded; their missing contents were not reconstructed. The newer publicly downloadable family guide is a separate resource linked by PHIVOLCS. Public online access does not make any of these references a current Baguio warning feed.

## PDF and workbook provenance

PDF citations retain one-based **physical PDF page numbers**. These can differ from printed page labels. The repository includes page-preserving text sidecars; the importer checks that their page numbers fall within the original PDF. That structural check does not certify extraction accuracy. Tables, repeated pages, scanned maps and ambiguous wording still require source inspection.

The workbook is a live editable source in the sense that ingestion reads the XLSX itself. It is not an automatic live-data feed. Its `Barangays` header is on row 1, with 129 records on rows 2–130. The first six columns contain the barangay and five primary hazard fields; the remaining columns carry flood exposure, fault proximity, per-hazard status/confidence, source locators and limitations. Citations use the actual worksheet row and barangay, with no invented PDF page. Formula cells need saved cached results; the importer does not evaluate formulas. The supplied main sheet uses literal values.

`Original Upload` preserves the updated supplied cell values. `Hazard Evidence` contains detailed provenance for every primary hazard cell. `Sources and Method` explains coverage and estimation rules. These supporting tabs are retained for human review; the runtime indexes `Barangays` once. The companion JSON is a data-review artifact, not the workbook ingestion source.

Changing the workbook, manifest, PDF or extracted text changes the source fingerprint. General vector retrieval then requires a rebuilt index; it does not silently serve an older worksheet as the new version. Structured named-row and class-filter lookups read the actual saved workbook directly, scanning all rows instead of treating nearest neighbors as a complete result. See [local_rag.py](../backend/sandig/local_rag.py) for path bounds, content hashing and index-state checks.

### Worksheet coverage at the December 3 presentation revision

There are **129 barangays × 5 primary hazard fields = 645 cells**. Every cell contains a value or `Not assessed`, with status, confidence, source, and scope recorded alongside it. Completion does not mean every field has an established hazard class. Counts are recorded in [the worksheet update audit](../backend/source-downloads/provenance/worksheet_update_audit.json).

| Primary hazard | Provided worksheet | Documented exposure | Map estimate | Not assessed |
| --- | ---: | ---: | ---: | ---: |
| Physical-environmental vulnerability | 36 | 0 | 26 | 67 |
| Forest fire | 9 | 0 | 8 | 112 |
| Landslide | 36 | 47 | 14 | 32 |
| Sinkhole | 36 | 0 | 26 | 67 |
| Seismic | 36 | 0 | 26 | 67 |
| **Total** | **153** | **47** | **100** | **345** |

The hydrometeorological plan's Table 5, PDF pages 21–24, identifies landslide exposure for 60 barangays and flood exposure for 11. Its page 24 footnote attributes the landslide figures to exposure to **very high landslide susceptibility**. With the updated supplied values preserved, 47 missing ratings receive document-derived exposure entries. These entries describe exposed populations or locations, not the whole area. Flood exposure is a separate field and is not included in the five-column total above.

All 153 supplied ratings remain unchanged in `Original Upload`, including 65 additions compared with the earlier raw upload. Their accompanying status is `Provided worksheet`; the source remains unverified in the manifest. Eleven supplied landslide ratings carry scope notes for comparison with documented localized very-high susceptibility exposure. Neither source is silently overwritten or promoted to an official barangay-wide classification. The workbook and its evidence tab are the row-level provenance for these counts.

### What the map estimates mean

The supplied rasters have hazard colors and barangay outlines but no usable full set of barangay labels. The estimate exercise uses **35 clearly readable names** from the historical Baguio map on page 4 of the [Baguio presentation hosted by UNESCAP](https://www.unescap.org/sites/default/files/Session%202.5_Philippines%20-%20Baguio%20WW%20Mgt%20fin.pdf#page=4). That locator map states 128 barangays, and its PDF creation metadata is dated 2015. It is a historical locator, not a current boundary certification; all 129 workbook rows are retained.

Each supplied hazard raster was approximately aligned using five conspicuous city-outline vertices. A small neighborhood around each selected historical map-label location was sampled. The workbook records an approximately 150 m sensitivity window, a minimum 45% classified-pixel coverage, and inclusion of classes occupying at least 10% of classified pixels. Registration residuals were approximately 8–12 pixels; total positional uncertainty is larger and unquantified. These rules describe a reproducible rough sample, not a validated GIS intersection or a representative population location.

The current workbook applies 100 map estimates across 26 rows. Samples for locations with supplied or document-derived values remain supporting evidence; the update adds no new sampling locations. Every assigned estimate is marked **Map estimate**, with low confidence and sampling limitations in the accompanying fields. The following restrictions also remain in the worksheet and generated-answer notices:

- `Flood Hazard map.webp` is titled **Physical-Environmental Vulnerability Map**. Its classes are not direct flood susceptibility, flood depth or a current flood warning.
- Uncolored forest-fire areas remain unclassified. Missing color or an absent table entry never means Low, safe or zero risk.
- The maps print PRS (1992) and WGS 84 together. This ambiguity, historical labels, raster resolution and undated hazard layers limit geographic precision.
- The local-fault map supplies context, but no exact fault distances, parcel clearance or structural-safety conclusions were calculated.
- Hazard, susceptibility, exposure, vulnerability and risk are not interchangeable numeric scores. No combined risk score is produced.

## Retrieval is not factual certification

Document RAG cites source ID, version, title and a PDF-page or worksheet-row locator. Historical and provisional metadata accompany retrieved passages. The answer model receives these passages as untrusted reference data and selects exact source quotations. Each quote and short search phrase must match indexed text after whitespace normalization. Worksheet quotes additionally stay within one original text cell on the cited row, and their search phrases are literal substrings of that cell; serialized column-label/value joins are not offered as verbatim quotations. Copy buttons and protected original-file links support Ctrl+F verification. **An exact quotation does not establish that the selection fully answers the question, that extraction was correct, or that its facts are current.** Quoted answers remain `partially_supported`. Current-warning and house/route-clearance questions cannot be answered from this historical pack. See [risks](risk-register.md) and [validation](validation.md) for the remaining assessment work.

## Other sources and providers

These references retain their separate roles. Their presence in the repository does not add them to the manifest's document corpus.

| Source or provider | Current role and boundary |
| --- | --- |
| [PSA Baguio barangay table](https://psa.gov.ph/classification/psgc/barangays/1430300000) | The bundled roster contains 129 place IDs/names from the source table explicitly dated July 31, 2025, reviewed for the earlier roster workflow on November 23, 2026. It provides labels, not boundaries, populations or hazard classes. Reconcile editions before changing the count. |
| [PAGASA](https://pagasa.dost.gov.ph/tropical-cyclone/severe-weather-bulletin), [PHIVOLCS](https://earthquake.phivolcs.dost.gov.ph/), Baguio CDRRMO | References for current official information. No current official warning feed or shelter-availability service is established by the historical document pack. |
| [Open-Meteo](https://open-meteo.com/), [USGS GeoJSON](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php) | Supplementary providers in the separate Local AI workflow. Weather can be enabled by configuration; USGS is opt-in. Their outputs are not official Philippine warnings and do not validate worksheet classes. |
| [Brave Search](https://brave.com/search/api/), Wikipedia | Optional related-link search, off by default. RAG sends only an eligible original user question when enabled; retrieved private passages are not sent. A user's question can itself contain sensitive information. Related links do not become local-document answer evidence. |
| [Baguio CDRRMO preparedness](https://www.cdrrmo.baguio.gov.ph/advisory/hazards), [PAGASA floods](https://www.pagasa.dost.gov.ph/learning-tools/floods), [PAGASA wind signals](https://pagasa.dost.gov.ph/learning-tools/tropical-cyclone-wind-signal) | Attributed evergreen sources for the retained curated dictionary. That legacy API mode and narrowly matched Local AI outage guidance are separate from Document RAG. See [curated answers](guides/10-curated-answers.md). |
| [HazardHunterPH](https://hazardhunter.georisk.gov.ph/), DENR-MGB, local government GIS offices | Candidate sources for future approved, versioned geospatial layers. Preserve assessment date, scale, CRS, extent, legend and permitted use. No parcel-level GIS adapter is claimed in this revision. |
| OCD/NDRRMC plans, UNDRR/Sendai, IFRC, WHO, OSM/Nominatim, GDACS, ReliefWeb | Candidate supplementary material or future services. Each addition needs its own source/version, purpose, local applicability and permission review; none is implied by the current manifest. |

Before extending or sharing the corpus, record source owner, edition, dates, geographic scope, extraction checks, permitted use and review responsibility. A local worksheet edit does not upgrade review status. Follow the [ingestion guide](guides/02-document-ingestion.md) for the current local workflow, and distinguish any optional legacy catalog procedure it describes.

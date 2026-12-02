# 04 - Optional location and deferred GIS intake

The default retrieval-only chat never requests GPS for a question or forwards its coordinates. The optional local Location tools are independent; prompt-triggered GPS and live estimates below apply only in **Local AI** mode.

## Purpose and prerequisites

Mention a Baguio barangay in your question, use the opt-in **Location tools** panel, or optionally grant one-time browser geolocation when a prompt asks for local context (such as *"weather near me"*). **Neither feature assesses local hazards or infers your barangay.** Follow [getting started](01-getting-started.md#verify-the-browser-bridge) and open the Laravel website. Browser geolocation requires a secure context (`localhost` / `127.0.0.1` on the laptop or trusted HTTPS on mobile).

## Try and verify the current workflow

1. **No-location default:** Open Chat and submit a general preparedness question (without location keywords). Expect a normal response, no geolocation prompt, and no `tile.openstreetmap.org` requests in DevTools.
2. **Unverified local hazard claim:** Ask `Is my house in Irisan safe from landslides?`. The pinned PSA roster (`backend/sandig/baguio_barangays.tsv`) flags local place mentions so SANDIG injects a mandatory safety limitation, skips web search, returns `hazard_assessment` + `insufficient_evidence`, states it cannot determine local parcel safety, and points to PHIVOLCS / Baguio City DRRMO.
3. **On-demand permission-gated GPS (optional):**
   - Ask a location-dependent weather prompt (e.g., `What is the weather near me?`). The browser prompts for geolocation permission once.
   - **If you deny permission:** Chat still completes normally — no `location` field is sent, and Open-Meteo falls back to Baguio City's fixed reference point (`16.4023, 120.5960`).
   - **If you grant permission:** Coordinates are sent for that single request only, **rounded to 2 decimal places (~1.1 km)** before querying Open-Meteo (`api.open-meteo.com`), and rounded to 4 decimal places in the local Ollama prompt context for that single turn. Coordinates are **never** sent to web search (Brave/Wikipedia) and **never** saved in Laravel session history or PostgreSQL.
4. **Local-only Location tools & opt-in OpenStreetMap reference map:**
   - Open **Location** → **Check my device location (local only)**. That button reads coordinates only inside the browser and clears them with **Clear device location**.
   - Click **Load Baguio City reference map (OpenStreetMap)** to opt into third-party tiles (`tile.openstreetmap.org`, fixed Baguio City extent, never pans/zooms to precise GPS, no hazard layers or barangay boundaries). **Hide map** removes it.
5. **Automated check:** From the repo root, run `.\.venv\Scripts\python.exe -m pytest backend/tests/test_llmrag_api.py backend/tests/test_external.py -q` and `php artisan test` in `main/`.

## Common errors and troubleshooting

- **Permission denied, inaccurate fix, or timeout:** Chat remains fully usable without location; mention your barangay or a landmark in text instead.
- **Reference tile error:** The map shows a status banner if `tile.openstreetmap.org` is unreachable without affecting chat. Do not bulk-download or prefetch OSM tiles.

## Phase 6 intake handoff (deferred — not implemented)

No Baguio City hazard JPGs have been georeferenced, classified, or imported into SANDIG, and no PostGIS or raster dependencies exist. Keep originals and QGIS exports outside this repository.

### Intake checklist (for future Phase 6 only)

- [ ] Provide written reuse permission, publisher, edition/assessment dates, original legends, and class definitions for all five city map products (**Forest Fire**, **Landslide**, **Physical Environmental Vulnerability**, **Seismic**, **Sinkhole**). Keep **hazard**, **exposure**, **vulnerability**, and **risk** strictly distinct.
- [ ] Georeference externally in QGIS; record CRS, transform, control points, residuals, and NoData handling. Do not infer or classify hazards from raw RGB JPG pixels.
- [ ] Supply validated GeoTIFFs / classified rasters or boundaries with reviewed PSGC code crosswalks (not name-only joins), leaving unclassified/boundary cases explicit.
- [ ] Agree on an additive typed geographic evidence contract before adding spatial adapters or UI hazard layers.

Official references: [PSA Baguio roster](https://psa.gov.ph/classification/psgc/barangays/1430300000), [OSMF tile policy](https://operations.osmfoundation.org/policies/tiles/), [Leaflet reference](https://leafletjs.com/reference.html), and [QGIS georeferencer documentation](https://docs.qgis.org/latest/en/docs/user_manual/working_with_raster/georeferencer.html).

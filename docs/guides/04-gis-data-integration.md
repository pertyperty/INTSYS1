# 04 - Location tools, historical barangay evidence, and GIS limits

Document RAG can retrieve historical barangay descriptions and qualified worksheet records, but it does not use GPS or session history as evidence. Prompt-triggered GPS and live weather estimates apply to **Local AI**. The optional Location tools and reference map are separate browser features.

## What the current app can establish

| Input | Supported use | Limit |
| --- | --- | --- |
| Local planning PDF | Answer a historical/document-specific question with a page citation | Cannot establish a current warning, open shelter, or safe property/route |
| `Barangays` worksheet | Retrieve the recorded row, notes, sources, and provisional qualifiers | Approximate map-location estimates and incomplete cells are not official barangay classifications |
| Barangay roster | Recognize a named place | A name list is not a geographic boundary layer |
| Optional device location | Local browser reference or permission-gated Local AI weather context | Does not identify an official barangay boundary or calculate hazard exposure |
| OpenStreetMap reference map | Orientation after the user loads third-party tiles | Contains no implemented official hazard overlay or parcel-safety assessment |

A localized exposure statement does not classify every part of a barangay. A legend, an uncolored map area, or a representative location alone cannot establish absence of hazard. The source qualifiers must remain visible in the answer and citation.

## Check the browser behavior

Start the app with [getting started](01-getting-started.md#verify-the-browser-bridge). In Document RAG, submit a general source question and confirm no prompt-triggered GPS request. Ask a historical barangay question and check the actual page or worksheet row. Ask whether a house is safe now and confirm the current-safety limitation.

For the optional weather flow, select **Local AI** and ask a location-dependent weather question. Denying permission must leave chat usable; the configured weather adapter can use its Baguio reference point when no location is supplied. Granted weather coordinates are rounded before the Open-Meteo request. GPS fields are not stored as conversation fields or sent to web search, but coordinates typed in a question or repeated by a model can remain in saved text.

The separate **Location tools** control can read a device position for the browser display. Loading the reference map contacts the tile provider. Geolocation requires browser permission and an eligible secure context; localhost is suitable for the local demonstration. The standard launcher binds only to loopback and does not set up remote phone access.

## GIS integration remains separate work

The current importer reads PDF text and spreadsheet cells. It does not georeference hazard images, classify raster colors, perform polygon intersections, or convert source maps into a validated GIS service. The old Phase 6 intake plan is a future integration boundary, not a completed spatial-analysis feature.

A future GIS adapter would require reviewed source permissions, editions and dates, CRS and georeferencing quality, official legends/classes, NoData handling, validated boundaries/PSGC joins, and explicit distinctions among hazard, exposure, vulnerability, and risk. Keep uncertain/boundary cases unresolved until that evidence exists.

Current references: [architecture](../architecture.md), [private-source ingestion](02-document-ingestion.md), [final presentation](../final-presentation.md), and [validation](../validation.md). Earlier phase assertions are retained in the [historical implementation log](../implementation-status.md).

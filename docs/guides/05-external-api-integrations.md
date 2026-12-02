# 05 - Optional web search and supplementary providers

Document RAG answers from the local indexed sources. **Web search is independently Off by default in both browser modes.** Local AI additionally retains the optional weather and earthquake-provider features. These controls are separate from the document pipeline and from the opt-in reference map.

## Web search

For an eligible question with search enabled, the backend sends up to 200 characters of the trimmed question to Brave Search when `SANDIG_BRAVE_SEARCH_KEY` is configured, or to the Wikipedia fallback otherwise. It does not send retrieved private passages, history fields, or GPS fields to the search provider. Text the user types or pastes into the question is part of that query, so the switch is not a safeguard for pasted confidential text.

In Document RAG, retrieved local references remain the evidence for generation; external results are supplementary links and do not upgrade the evidence status. Enabling search does not guarantee a provider call: deterministic routing, insufficient local evidence, and eligibility rules can end the request before a lookup. In Local AI, permitted search snippets may provide supplementary context, without becoming verified evidence.

The browser displays an external-search notice when a provider was contacted. Turning the composer switch Off disables Brave/Wikipedia lookups for subsequent questions; it does not disable separately configured live feeds or map tiles.

## Local AI live providers

| Provider | Configuration | Interpretation |
| --- | --- | --- |
| Open-Meteo | `SANDIG_ENABLE_WEATHER=true` in the example environment | Weather estimates for an eligible Local AI request, using rounded permission-granted coordinates or a Baguio reference point; not a PAGASA warning |
| USGS | `SANDIG_ENABLE_USGS=false` by default | Optional earthquake reports on explicit request when enabled; not a Philippine official warning feed |
| Brave Search | Optional `SANDIG_BRAVE_SEARCH_KEY` | External search results, not verified source claims |
| Wikipedia search | Fallback without a Brave key | Supplementary links/snippets, not official emergency guidance |
| OpenStreetMap tiles | User loads the browser reference map | Separate map requests, not hazard layers or a safety assessment |

PAGASA, PHIVOLCS, and Baguio CDRRMO remain official-information pointers. There is no integrated live official Philippine warning service that can certify current conditions. Document RAG refuses requests for current safety clearance or live warnings based on historical files.

## Configure and verify

Keep provider credentials in the ignored root environment file, then restart the app using `scripts/sandig.py start`. Never place a provider key in browser assets or a tracked example file. Use the pre-send privacy disclosure to explain which controls cause external requests.

Test search Off and On independently of each answer mode. Verify that emergencies and restricted current-safety questions do not trigger search, that external links retain their labels, and that provider outages do not become fabricated evidence. Use synthetic questions and coordinates when collecting test logs. See [testing](06-testing-and-evaluation.md) and [validation](../validation.md) for current coverage; a mocked provider test does not establish live paid-key access or provider availability.

Project references: [README](../../README.md), [architecture](../architecture.md), [final presentation](../final-presentation.md), and [location limits](04-gis-data-integration.md). Provider documentation: [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search), [Wikipedia API](https://www.mediawiki.org/wiki/API:Search), [Open-Meteo](https://open-meteo.com/en/docs), and [USGS feeds](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php).

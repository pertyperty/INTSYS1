# 05 - External API integrations

The default **RAG — retrieval only** mode uses the local [answer dictionary](10-curated-answers.md). The model, search, feeds, and GPS forwarding described below apply only after choosing **Local AI — LLM generation** and saving the setting.

## Purpose and prerequisites

SANDIG uses optional outbound providers to supplement local RAG documents without claiming official government endorsement. Start FastAPI and Laravel using [Getting started](01-getting-started.md). Keep API keys in the ignored root `.env` only — never in Laravel, browser assets, or Git.

## Web search (Off by default, opt-in)

- **Default behavior:** In the browser composer, **Web search** defaults to **Off** in either mode (`allow_web_search: false`, `auto_web_search: false`). A pre-use **Before you send / Privacy & external services** disclosure appears below the composer before the first message.
- **What is sent:** For eligible non-emergency, non-greeting, non-blocked, non-unverified-local/warning questions, FastAPI sends up to **200 characters of trimmed query text** to:
  1. **Brave Search API** (`api.search.brave.com`) when `SANDIG_BRAVE_SEARCH_KEY` is configured in root `.env`, or
  2. **Wikipedia Search API** (`en.wikipedia.org` / `tl.wikipedia.org`) as a free zero-key fallback when `SANDIG_BRAVE_SEARCH_KEY` is blank.
- **Privacy limits:** Browser GPS coordinates and prior chat history (`history`) are **never** sent to Brave or Wikipedia.
- **Turning Web search Off:** Toggle **Web search** to **Off** in the composer before sending. The setting is remembered in your browser session, prevents all Brave/Wikipedia calls (`web_search_used: false`), and instructs the local LLM not to claim online searches or invent URLs.
- **Evidence boundary:** RAG mode only adds related links; it discards snippets and keeps the stored reply unchanged. Web search links never upgrade `evidence_status` (absent-corpus replies stay `insufficient_evidence`) and render under **Related links (not evidence for this answer)** with an amber external-search notice.
- **Untested live key caveat:** Authenticated live Brave Search has not been verified with a paid key in this review pass (automated tests mock HTTP responses). Review [Brave pricing](https://api-dashboard.search.brave.com/documentation/pricing) and [privacy notice](https://api-dashboard.search.brave.com/documentation/resources/privacy-notice) before using a real key.

## Live weather estimates (Open-Meteo — separate from Web search toggle)

1. Enabled by default (`SANDIG_ENABLE_WEATHER=true` in root `.env`; set `false` and restart FastAPI to disable).
2. Asking a weather question (e.g., `How is the weather in Baguio?`, `What is the weather near me?`, `May bagyo ba dito ngayon?`) fetches a model-based estimate from **Open-Meteo** (`api.open-meteo.com`, cached 60s per rounded coordinate pair).
3. If the user grants optional browser GPS permission on a location prompt, coordinates are **rounded to 2 decimal places (~1.1 km)** before calling Open-Meteo. If GPS is denied or absent, Open-Meteo uses Baguio City's fixed reference point (`16.4023, 120.5960`).
4. Results are labeled `Supplementary live feed` with a `Checked:` timestamp and never substitute for official **PAGASA** warnings. Asking `Latest typhoon warning in Baguio` skips web search, states that SANDIG has no live PAGASA feed, and directs the user to PAGASA.

## Optional USGS earthquake reports (separate from Web search toggle)

1. Disabled by default (`SANDIG_ENABLE_USGS=false`). Set `SANDIG_ENABLE_USGS=true` in root `.env` and restart FastAPI to enable.
2. Sending `Recent USGS earthquake reports` fetches the past-24h M2.5+ summary feed filtered to `116–128° E, 4–22° N` (a broad bounding box, not Philippine jurisdiction) with a 60s cache and strict freshness validation.
3. Labeled `Supplementary live feed`; never replaces official **PHIVOLCS** bulletins.

## Provider summary

| Provider | Status and limits |
| --- | --- |
| [PAGASA](https://www.pagasa.dost.gov.ph/) & [PHIVOLCS](https://earthquake.phivolcs.dost.gov.ph/) | Static official portal pointers only. No machine-readable official warning API is integrated (deferred). |
| [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search) | Optional authenticated API (`SANDIG_BRAVE_SEARCH_KEY`). Sends up to 200 chars of trimmed eligible query text; returns up to 4 HTTPS links + plain-text snippets as unverified supplementary context. |
| [Wikipedia API](https://www.mediawiki.org/wiki/API:Search) | Free zero-key fallback (`en.wikipedia.org` / `tl.wikipedia.org`) when `SANDIG_BRAVE_SEARCH_KEY` is blank. Sends up to 200 chars of trimmed eligible query text; returns up to 3 HTTPS links + stripped text snippets. |
| [Open-Meteo Forecast API](https://open-meteo.com/en/docs) | Enabled by default (`SANDIG_ENABLE_WEATHER=true`). Model-based estimates only; uses 2-decimal rounded GPS if granted, else fixed Baguio point; separate from Web search toggle. |
| [USGS GeoJSON Feed](https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php) | Disabled by default (`SANDIG_ENABLE_USGS=false`). Supplementary regional M2.5+ reports only; separate from Web search toggle. |

All outbound calls use fixed HTTPS hosts, refuse redirects, enforce strict byte/time budgets, and never follow/scrape result URLs.

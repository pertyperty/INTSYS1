"""Deterministic views of the operator's supplied maps and editable worksheet.

These views quote recorded worksheet values; they do not classify coordinates,
infer a whole-barangay rating, or ask a model to manufacture a complete list.
Only fixed map IDs and manifest source IDs can resolve downloadable assets.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from sandig.llm_rag_locations import (
    load_baguio_geometries,
    load_evacuation_areas,
    locate_baguio_barangay,
    nearest_evacuation_areas,
)
from sandig.rag_local import (
    DocumentSpec, LocalRagError, LocalRagStore, PageText, extract_worksheet,
    relative_private_file, source_query,
)

_LOCATION_REF = re.compile(
    r'\b(?:here|around here|my location|current location|my area|this area|where i am|where am i|'
    r'what barangay am i in|which barangay am i in|my barangay|this barangay|around me|near me|'
    r'dito|nandito|lugar ko|lokasyon ko|kasalukuyang lokasyon|kinaroroonan ko|sa lugar na ito|anong barangay)\b'
)

_EVAC_PLACE = re.compile(
    r'\b(?:evacuation\s+(?:areas?|cent(?:er|re)s?|sites?|shelters?|facilities|facility|locations?|places?|zones?)|'
    r'evac\s+(?:areas?|cent(?:er|re)s?|sites?)|'
    r'(?:nearest|closest|pinakamalapit)\s+(?:evacuation|shelter|likasan)|'
    r'likasan)\b'
)
_EVAC_NEAREST_CUE = re.compile(r'\b(?:nearest|closest|near me|around me|around here|here|my location|current location|pinakamalapit|malapit|dito|nandito)\b')

_SELF_LOCATION_STATEMENT = re.compile(
    r'\b(?:i am|i m|im|we are|we re|currently|presently)\s+(?:located\s+)?(?:in|at|near)\b|'
    r'\b(?:i|we)\s+(?:live|stay|reside)\s+(?:in|at|near)\b|'
    r'\b(?:my|our)\s+(?:location|barangay|address|area)\s+is\b|'
    r'\b(?:located|living|staying)\s+(?:in|at)\b|'
    r'\b(?:nasa|taga)\b'
)


MAX_RESULTS = 129
MAX_VALUE_CHARS = 1000
MAX_NOTE_CHARS = 1500
MAX_PASSAGE_CHARS = 8000


@dataclass(frozen=True)
class Hazard:
    id: str
    column: str
    aliases: tuple[str, ...]
    detail_labels: tuple[str, ...]
    primary: bool = True


HAZARDS = (
    Hazard('physical-environmental', 'Physical-Environmental Vulnerability Hazard',
           ('physical environmental', 'physical vulnerability', 'environmental vulnerability',
            'vulnerability'), ('physical environmental',)),
    Hazard('forest-fire', 'Forest Fire Hazard',
           ('forest fire', 'wildfire', 'wild fire', 'fire'), ('forest fire',)),
    Hazard('landslide', 'Landslide Hazard', ('landslide', 'landslides', 'pagguho'), ('landslide',)),
    Hazard('sinkhole', 'Sinkhole Hazard', ('sinkhole', 'sinkholes'), ('sinkhole',)),
    Hazard('seismic', 'Seismic Hazard',
           ('seismic', 'earthquake', 'earthquakes', 'ground shaking', 'lindol'), ('seismic',)),
    Hazard('flood', 'Documented flood exposure', ('flood', 'flooding', 'baha'), ('flood',), False),
    Hazard('fault-lines', 'Fault proximity', ('fault', 'faults', 'fault line', 'fault lines'),
           ('fault',), False),
)


MAPS = {
    'landslide': {
        'file': 'landslide map.webp', 'title': 'Baguio landslide map',
        'alt': 'Supplied Baguio landslide map, including its legend and boundary outlines.',
        'note': 'Static supplied map. Classes and boundaries require local validation; the image does not establish a property or route safety rating.',
    },
    'seismic': {
        'file': 'seismic hazard map.webp', 'title': 'Baguio seismic hazard map',
        'alt': 'Supplied Baguio seismic hazard map with its original legend.',
        'note': 'Static supplied seismic reference. It does not predict an earthquake or establish building safety.',
    },
    'sinkhole': {
        'file': 'sinkhole hazard map.webp', 'title': 'Baguio sinkhole hazard map',
        'alt': 'Supplied Baguio sinkhole hazard map with its original legend.',
        'note': 'Static supplied map. A color at a map location is not a site investigation or a parcel clearance.',
    },
    'forest-fire': {
        'file': 'forest fire hazard map.webp', 'title': 'Baguio forest fire hazard map',
        'alt': 'Supplied Baguio forest fire hazard map with colored and uncolored areas.',
        'note': 'Uncolored areas are unclassified in the supplied image; they do not mean zero fire risk. This is not a current fire alert.',
    },
    'physical-environmental': {
        'file': 'Flood Hazard map.webp', 'title': 'Baguio physical-environmental vulnerability map',
        'alt': 'Supplied physical-environmental vulnerability map, originally uploaded under a flood-map filename.',
        'note': 'The uploaded filename says Flood Hazard, but the legend describes physical-environmental vulnerability. Do not interpret this image as a direct flood susceptibility map.',
    },
    'fault-lines': {
        'file': 'local fault lines.webp', 'title': 'Baguio local fault lines map',
        'alt': 'Supplied Baguio map showing local fault traces and its original legend.',
        'note': 'Fault trace reference only. Exact distances, property boundaries, and site safety cannot be established from this image.',
    },
}

WORKSHEET_NOTE = (
    'Classroom worksheet. Supplied ratings and rough map samples need validation; '
    'localized exposure or a sample does not rate an entire barangay. '
    'Not assessed or Needs validation never means safe or Low.'
)


def _normal(value: str) -> str:
    value = unicodedata.normalize('NFKD', value).casefold()
    value = ''.join(char for char in value if not unicodedata.combining(char))
    return ' '.join(re.findall(r'[a-z0-9]+', value))


def _contains(text: str, phrase: str) -> bool:
    return f' {_normal(phrase)} ' in f' {text} '


_HEADERS = {_normal(hazard.column): hazard.column for hazard in HAZARDS}
_HEADERS.update({
    'barangay': 'Barangay',
    'psgc code': 'psgc',
    '2020 population psa eq cp': 'population',
    'documented hydromet exposure table 5': 'hydromet_exposure',
    'density reference facilities ldrrm plan': 'facilities',
    'per hazard status confidence': 'status',
    'source page locators': 'sources',
    'scope and validation notes': 'scope',
    'scope validation notes': 'scope',
})


def _fields(page: PageText) -> dict[str, str]:
    """Parse the known worksheet headers without splitting nested note labels."""
    start = re.search(r'\bBarangay\s*:', page.text, re.IGNORECASE)
    if start is None:
        raise LocalRagError('manifest_invalid', 'A worksheet record has no Barangay field.')
    fields: dict[str, str] = {}
    active = None
    for line in page.text[start.start():].splitlines():
        label, separator, value = line.partition(':')
        key = _HEADERS.get(_normal(label)) if separator else None
        if key is not None:
            active = key
            fields[key] = value.strip()
        elif active is not None and line.strip():
            fields[active] += '\n' + line.strip()
    return fields


def _detail(value: str, labels: tuple[str, ...]) -> str:
    for line in value.splitlines():
        label, separator, detail = line.partition(':')
        if separator and _normal(label) in labels:
            return detail.strip()
    return ''


_CLASS = re.compile(r'\b(?:very\s+(?:low|high)|low|moderate|medium|high)\b', re.IGNORECASE)


def _classes(text: str) -> list[str]:
    return ['moderate' if _normal(match.group()) == 'medium' else _normal(match.group())
            for match in _CLASS.finditer(text)]


def _single_class(value: str) -> str | None:
    # Qualifiers such as "low confidence" are not risk classes. Mixed ranges
    # cannot establish the single Low/High/etc. class requested by a filter.
    label = re.split(r'[([]', value, maxsplit=1)[0].strip()
    match = _CLASS.match(label)
    if not match or re.match(r'\s*(?:confidence|certainty)\b', label[match.end():], re.IGNORECASE):
        return None
    classes = _classes(label)
    return classes[0] if len(classes) == 1 else None


_RISK_ORDER = {
    'very low': 0,
    'low': 1,
    'moderate': 2,
    'high': 3,
    'very high': 4,
}


def _range_classes(value: str) -> tuple[str, str] | None:
    label = re.split(r'[([]', value, maxsplit=1)[0].strip()
    if re.search(r'\b(?:confidence|certainty)\b', label, re.IGNORECASE):
        return None
    classes = _classes(label)
    return (classes[0], classes[1]) if len(classes) == 2 else None


def _cell_matches_class(value: str, requested: str) -> tuple[bool, bool]:
    """Return (matched, is_range). Continuous ranges (e.g. 'Moderate to Very High') include intermediate classes."""
    single = _single_class(value)
    if single is not None:
        return single == requested, False
    label = re.split(r'[([]', value, maxsplit=1)[0].strip()
    if re.search(r'\b(?:confidence|certainty)\b', label, re.IGNORECASE):
        return False, False
    pair = _range_classes(value)
    if pair is None:
        return False, False
    lo, hi = pair
    if requested in pair:
        return True, True
    if (
        re.search(r'\bto\b|[-–]', label, re.IGNORECASE)
        and lo in _RISK_ORDER
        and hi in _RISK_ORDER
        and requested in _RISK_ORDER
    ):
        lo_i, hi_i = sorted((_RISK_ORDER[lo], _RISK_ORDER[hi]))
        return lo_i <= _RISK_ORDER[requested] <= hi_i, True
    return False, False


def _preparedness_focus(fields: dict[str, str]) -> list[str]:
    """Return concise hazard-specific preparedness reminders based on recorded ratings."""
    tips: list[str] = []
    landslide = fields.get('Landslide Hazard', '').lower()
    seismic = fields.get('Seismic Hazard', '').lower()
    sinkhole = fields.get('Sinkhole Hazard', '').lower()
    forest_fire = fields.get('Forest Fire Hazard', '').lower()
    hydromet = fields.get('Documented Hydromet Exposure (Table 5)', '').lower()

    if 'high' in landslide:
        tips.append('**Landslide readiness:** Monitor nearby slopes for new cracks, leaning poles/trees, or unusual runoff during heavy rain, and plan early evacuation routes before nightfall.')
    if 'high' in seismic:
        tips.append('**Earthquake readiness:** Practice *Drop, Cover, and Hold On*, anchor heavy furniture/appliances, and identify safe spots and family reunion areas.')
    if 'high' in sinkhole or 'moderate' in sinkhole:
        tips.append('**Sinkhole awareness:** Watch for sudden ground depressions, foundation cracks, or unusual drainage changes and report them to Baguio CDRRMO.')
    if forest_fire and 'not classified' not in forest_fire and 'not assessed' not in forest_fire and 'needs validation' not in forest_fire:
        tips.append('**Forest fire readiness:** Keep dry brush and leaves cleared around structures, pack N95 masks for smoke, and know multiple exit routes.')
    if 'flood' in hydromet:
        tips.append('**Flood readiness:** Store essentials above expected flood levels and never walk or drive through moving floodwater.')
    return tips


def _aliases(name: str) -> set[str]:
    base = re.sub(r'\([^)]*\)', '', name).strip()
    aliases = {_normal(name), _normal(base)}
    aliases.update(_normal(part) for part in re.findall(r'\(([^)]+)\)', name))
    # Support reversed directional modifiers: "Rock Quarry Lower" <-> "Lower Rock Quarry",
    # "Quezon Hill Upper" <-> "Upper Quezon Hill", "Aurora Hill, North Central" <-> "North Central Aurora Hill"
    if ',' in base:
        prefix, _, suffix = base.partition(',')
        if suffix.strip():
            aliases.add(_normal(f'{suffix.strip()} {prefix.strip()}'))
    else:
        rev = re.match(r'^(.+?)\s+(lower|upper|east|west|north|south|middle|proper|central)$', base, re.IGNORECASE)
        if rev:
            aliases.add(_normal(f'{rev.group(2)} {rev.group(1)}'))
    norm_base = _normal(base)
    if norm_base == 'aurora hill proper':
        aliases.add('aurora hill')
    elif norm_base == 'session road area':
        aliases.add('session road')
    elif norm_base == 'legarda burnham kisad':
        aliases.update({'burnham', 'burnham park', 'legarda', 'kisad'})
    elif norm_base == 'mines view park':
        aliases.add('mines view')
    return {alias for alias in aliases if len(alias) >= 3}


class LocalKnowledgeViews:
    def __init__(self, store: LocalRagStore):
        self.store = store

    def _prefers_document_rag(self, question: str, *, map_request: bool) -> bool:
        """Do not replace an explicit document question with a worksheet profile.

        Even an ambiguous "the plan" refers to documentary evidence. Strong
        source names come from the manifest, not a list of specific plan IDs.
        Explicit image viewing can still use the fixed supplied-map viewer.
        """
        text = _normal(question)
        worksheet = bool(re.search(r'\b(?:worksheet|spreadsheet|workbook|excel|xlsx|sheet)\b', text))
        if re.search(r'\b(?:pdfs?|plans?|reports?|manuals?|handbooks?|guides?|cp)\b', text):
            return True
        if not worksheet and re.search(
            r'\b(?:documents?|sources?|references?|according to|based on|as stated in|ayon sa|batay sa)\b', text,
        ):
            return True
        if map_request:
            # A fixed map can be opened even when an unrelated workbook or the
            # manifest is unreadable. No model or index is needed for the image.
            return False
        try:
            manifest = self.store.manifest()
        except LocalRagError as error:
            if error.code == 'manifest_missing':
                return False
            raise
        selected, _, _ = source_query(question, manifest.documents)
        query_words = set(text.split())
        for spec in manifest.documents:
            if spec.source_id not in selected or spec.source_type == 'worksheet':
                continue
            aliases = (spec.title, spec.source_id, Path(spec.file).name)
            if any(len(_normal(alias).split()) >= 2 and _contains(text, alias) for alias in aliases):
                return True
            # The source ID can carry an acronym absent from the expanded title.
            # Do not treat a bare filename stem as explicit intent: a file such
            # as "ridge.pdf" may share a word with a named worksheet place.
            abbreviations = set(_normal(spec.source_id).split()) - set(_normal(spec.title).split())
            if any(word in query_words and word.isalpha() and 3 <= len(word) <= 8 for word in abbreviations):
                return True
        return False

    def map_asset(self, map_id: str) -> tuple[Path, str, str]:
        record = MAPS.get(map_id)
        if record is None:
            raise LocalRagError('not_found', 'The requested map is unavailable.')
        try:
            path = relative_private_file(self.store.manifest_path.parent, 'maps/' + record['file'])
        except LocalRagError:
            raise LocalRagError('not_found', 'The requested map is unavailable.') from None
        return path, 'image/webp', path.name

    def document_asset(self, source_id: str) -> tuple[Path, str, str]:
        try:
            spec = next((item for item in self.store.manifest().documents if item.source_id == source_id), None)
            if spec is None or Path(spec.file).suffix.lower() not in {'.pdf', '.xlsx'}:
                raise LocalRagError('not_found', 'The requested document is unavailable.')
            path = relative_private_file(self.store.manifest_path.parent, spec.file)
            if '\r' in path.name or '\n' in path.name:
                raise LocalRagError('not_found', 'The requested document is unavailable.')
        except LocalRagError:
            raise LocalRagError('not_found', 'The requested document is unavailable.') from None
        mime = ('application/pdf' if path.suffix.lower() == '.pdf' else
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        return path, mime, path.name

    def _worksheet(self) -> tuple[DocumentSpec, list[dict]] | None:
        try:
            manifest = self.store.manifest()
        except LocalRagError as error:
            if error.code == 'manifest_missing':
                return None
            raise
        candidates = [item for item in manifest.documents if Path(item.file).suffix.lower() == '.xlsx']
        spec = next((item for item in candidates if item.source_id == 'barangay-worksheet'), None)
        if spec is None:
            if not candidates:
                return None
            if len(candidates) != 1:
                raise LocalRagError('manifest_invalid', 'Use source ID barangay-worksheet to select the barangay workbook.')
            spec = candidates[0]
        path = relative_private_file(self.store.manifest_path.parent, spec.file)
        sheet = spec.sheet_name or 'Barangays'
        pages = extract_worksheet(path, sheet)
        if len(pages) > MAX_RESULTS:
            raise LocalRagError('manifest_invalid', 'The worksheet exceeds the 129-row structured-view limit; no partial list was returned.')
        records = []
        for page in pages:
            fields = _fields(page)
            name = fields['Barangay']
            if not name or len(name) > 120 or len(page.text) > MAX_PASSAGE_CHARS:
                raise LocalRagError('manifest_invalid', 'A worksheet record exceeds the structured-view text limit.')
            if any(len(fields.get(hazard.column, '')) > MAX_VALUE_CHARS for hazard in HAZARDS):
                raise LocalRagError('manifest_invalid', 'A hazard cell exceeds the display limit; shorten the cell without removing its qualifications.')
            prefix = sheet + ' row '
            locator = page.section or ''
            try:
                row = int(locator.removeprefix(prefix).split(' — ', 1)[0]) if locator.startswith(prefix) else 0
            except ValueError:
                row = 0
            if row < 1:
                raise LocalRagError('manifest_invalid', 'A worksheet record has no valid row locator.')
            records.append({'name': name, 'row': row, 'fields': fields, 'page': page})
        return spec, records

    @staticmethod
    def _citation(spec: DocumentSpec, record: dict) -> dict:
        return {
            'kind': 'indexed_document', 'source_id': spec.source_id, 'version': spec.version,
            'title': spec.title, 'publisher': spec.publisher, 'url': None, 'page': None,
            'section': record['page'].section, 'publication_date': (
                spec.publication_date.isoformat() if spec.publication_date else None),
            'observed_at': None, 'passage': record['page'].text,
            'historical': spec.historical, 'confidential': spec.confidential,
            'source_type': 'worksheet', 'verification_status': 'unverified',
            'source_note': spec.description or WORKSHEET_NOTE,
        }

    @staticmethod
    def _item(spec: DocumentSpec, record: dict, hazard: Hazard, citation: int) -> dict:
        fields = record['fields']
        value = fields.get(hazard.column, '')
        notes = [WORKSHEET_NOTE]
        if not value:
            value = 'Needs validation'
            notes.append('The worksheet cell is blank or its hazard column is absent.')
        status = _detail(fields.get('status', ''), hazard.detail_labels)
        source = _detail(fields.get('sources', ''), hazard.detail_labels)
        if status:
            notes.append('Status/confidence: ' + status)
        if source:
            notes.append('Source locator: ' + source)
        scope = fields.get('scope', '')
        if scope:
            notes.append('Worksheet scope: ' + scope)
        note = ' '.join(notes)
        if len(note) > MAX_NOTE_CHARS:
            suffix = ' … Further notes remain in the cited worksheet row.'
            note = note[:MAX_NOTE_CHARS - len(suffix)].rstrip() + suffix
        return {'barangay': record['name'], 'row': record['row'], 'hazard': hazard.column,
                'value': value, 'note': note, 'source_id': spec.source_id, 'citation': citation}

    @staticmethod
    def _reply(answer: str, *, results: list[dict] | None = None,
               citations: list[dict] | None = None, maps: list[dict] | None = None,
               response_type: str | None = None, evidence_status: str | None = None) -> dict:
        results, citations, maps = results or [], citations or [], maps or []
        return {'answer': answer, 'language': 'en',
                'response_type': response_type or ('hazard_assessment' if results else 'general_information'),
                'evidence_status': evidence_status or ('partially_supported' if results or maps or citations else 'insufficient_evidence'),
                'citations': citations, 'web_search_used': False, 'checked_at': None, 'model': None,
                'maps': maps, 'worksheet_results': results}

    def _evacuation_citation(self) -> dict:
        try:
            docs = self.store.manifest().documents
        except LocalRagError:
            docs = []
        ldrrm = next((d for d in docs if d.source_id == 'baguio-ldrrm-plan'), None)
        if ldrrm is not None:
            return {
                'kind': 'indexed_document',
                'source_id': ldrrm.source_id,
                'version': ldrrm.version,
                'title': ldrrm.title,
                'publisher': ldrrm.publisher,
                'url': None,
                'page': 31,
                'section': 'Section 4 & Table 1.14 — Evacuation Centers (as of December 2022)',
                'publication_date': ldrrm.publication_date,
                'observed_at': None,
                'passage': (
                    'The city has two (2) major evacuation centers located at Lower Rock Quarry and Aurora Hill Barangay. '
                    'The CSWDO also identified 65 schools and facilities as temporary evacuation areas, plus all barangay covered courts.'
                ),
                'historical': ldrrm.historical,
                'confidential': ldrrm.confidential,
                'source_type': 'document',
                'verification_status': ldrrm.verification_status,
                'source_note': ldrrm.description,
            }
        return {
            'kind': 'curated_guidance',
            'title': 'Baguio Local Disaster Risk Reduction and Management Plan 2023-2025',
            'publisher': 'City Government of Baguio / CDRRMC & CSWDO',
            'url': 'https://www.cdrrmo.baguio.gov.ph/',
            'page': 31,
            'section': 'Section 4 & Table 1.14 — Evacuation Centers (as of December 2022)',
        }

    @staticmethod
    def _format_distance(meters: float, same_barangay: bool) -> str:
        if same_barangay:
            return 'In barangay'
        if meters < 1000:
            return f'~{int(round(meters / 10.0) * 10):,} m'
        return f'~{meters / 1000:.2f} km'

    @staticmethod
    def _geo_aliases(name: str) -> set[str]:
        aliases = _aliases(name)
        if ',' in name:
            prefix, _, suffix = name.partition(',')
            if suffix.strip():
                aliases.add(_normal(f'{suffix.strip()} {prefix.strip()}'))
        if name == 'Aurora Hill Proper':
            aliases.add('aurora hill')
        elif name == 'Session Road Area':
            aliases.add('session road')
        elif name == 'Legarda-Burnham-Kisad':
            aliases.update({'burnham', 'burnham park', 'legarda', 'kisad'})
        elif name == 'Kabayanihan':
            aliases.add('session road')
        return {a for a in aliases if len(a) >= 3}

    def _evacuation_reply(self, text: str, location, maps: list[dict]) -> dict | None:
        centers = load_evacuation_areas()
        if not centers:
            return None
        citation = self._evacuation_citation()
        geometries = load_baguio_geometries()

        # Check if user named a specific Baguio barangay (e.g. "nearest evacuation area in Irisan")
        matched_geos = [g for g in geometries if any(_contains(text, alias) for alias in self._geo_aliases(g['name']))]
        matched_geos = [
            g for g in matched_geos
            if not any(
                other is not g and _contains(_normal(other['name']), _normal(g['name'])) and len(other['name']) > len(g['name'])
                for other in matched_geos
            )
        ]

        if matched_geos:
            target = matched_geos[0]
            lat, lon = target['centroid']
            nearest, major = nearest_evacuation_areas(lat, lon, limit=6, preferred_psgc=target['psgc'])
            rows = [
                f'| **{c["name"]}** | {c["barangay"]} | {"Major Dedicated" if c["tier"] == "major" else "CSWDO Temporary"} | {self._format_distance(c["distance_meters"], c["same_barangay"])} |'
                for c in nearest
            ]
            table = '\n'.join([
                '| Evacuation Area | Barangay | Type | Approx. Distance |',
                '| --- | --- | --- | --- |',
                *rows,
            ])
            parts = [
                f'### Nearest Evacuation Areas in / near **{target["name"]}**',
                table,
                f'- **Local Barangay Site:** **{target["name"]} Barangay Covered Court** (all barangay covered courts are designated local evacuation sites, LDRRM Plan p. 31).',
            ]
            if major and all(c['id'] != major['id'] for c in nearest):
                parts.append(
                    f'- **Nearest Major Dedicated Center:** **{major["name"]}** ({major["barangay"]}, {self._format_distance(major["distance_meters"], major["same_barangay"])}).'
                )
            parts.append(
                '*Official Baguio LDRRM Plan 2023–2025 (Table 1.14, p. 31) inventory; distances are straight-line estimates from barangay centers. Confirm currently activated shelters with Baguio CDRRMO / CSWDO during an emergency.*'
            )
            return self._reply('\n\n'.join(parts), citations=[citation], maps=maps, response_type='preparedness', evidence_status='partially_supported')

        wants_nearest = bool(_EVAC_NEAREST_CUE.search(text))
        if wants_nearest:
            if location is None:
                return self._reply(
                    'Location sharing is currently off, so SANDIG cannot measure which evacuation area is closest to you.\n\n'
                    '- Click the **Location** toggle below the chat box to turn it on and ask again, or\n'
                    '- Tell SANDIG your Baguio barangay (for example, *"Where is the nearest evacuation area in Irisan?"* or *"I am located in Camp 7"*).\n\n'
                    '### Major Dedicated Evacuation Centers in Baguio City\n'
                    '- **Lower Rock Quarry Evacuation Center** (Rock Quarry, Lower)\n'
                    '- **Aurora Hill Evacuation Center** (Aurora Hill Proper)\n'
                    '- Plus **65 CSWDO Temporary Evacuation Centers** and **all 129 Barangay Covered Courts** (LDRRM Plan Table 1.14, p. 31).',
                    citations=[citation],
                    maps=maps,
                    response_type='preparedness',
                    evidence_status='partially_supported',
                )
            loc_match = locate_baguio_barangay(
                float(location.latitude),
                float(location.longitude),
                float(location.accuracy) if location.accuracy is not None else None,
            )
            if not loc_match.inside_baguio or not loc_match.name:
                km = loc_match.distance_meters / 1000.0
                return self._reply(
                    f'Your current device location appears to be **outside Baguio City** (~{km:,.1f} km from Baguio City center). '
                    'SANDIG’s 67-site evacuation area directory covers **Baguio City** only.\n\n'
                    'You can still ask for any Baguio barangay by name (for example, *"Where is the nearest evacuation area in Camp 7?"*).',
                    maps=maps,
                    response_type='general_information',
                    evidence_status='insufficient_evidence',
                )
            nearest, major = nearest_evacuation_areas(
                float(location.latitude),
                float(location.longitude),
                limit=6,
                preferred_psgc=loc_match.psgc,
            )
            acc_note = (
                f' · GPS ±{int(round(loc_match.accuracy_meters)):,} m'
                if loc_match.accuracy_meters is not None and loc_match.accuracy_meters > 0
                else ''
            )
            rows = [
                f'| **{c["name"]}** | {c["barangay"]} | {"Major Dedicated" if c["tier"] == "major" else "CSWDO Temporary"} | {self._format_distance(c["distance_meters"], c["same_barangay"])} |'
                for c in nearest
            ]
            table = '\n'.join([
                '| Evacuation Area | Barangay | Type | Approx. Distance |',
                '| --- | --- | --- | --- |',
                *rows,
            ])
            parts = [
                f'### Nearest Evacuation Areas to Your Location (**{loc_match.name}**{acc_note})',
                table,
                f'- **Local Barangay Site:** **{loc_match.name} Barangay Covered Court** (all barangay covered courts are designated local evacuation sites, LDRRM Plan p. 31).',
            ]
            if major and all(c['id'] != major['id'] for c in nearest):
                parts.append(
                    f'- **Nearest Major Dedicated Center:** **{major["name"]}** ({major["barangay"]}, {self._format_distance(major["distance_meters"], major["same_barangay"])}).'
                )
            parts.append(
                '*Official Baguio LDRRM Plan 2023–2025 (Table 1.14, p. 31) inventory; distances are straight-line estimates. Confirm currently activated shelters with Baguio CDRRMO / CSWDO during an emergency.*'
            )
            return self._reply('\n\n'.join(parts), citations=[citation], maps=maps, response_type='preparedness', evidence_status='partially_supported')

        # General directory request: "Can you provide evacuation areas?" / "List all evacuation centers in Baguio"
        majors = [c for c in centers if c['tier'] == 'major']
        temps = [c for c in centers if c['tier'] == 'temporary']
        major_list = '\n'.join(f'- **{c["name"]}** ({c["barangay"]})' for c in majors)
        temp_rows = [
            f'| {idx} | **{c["name"]}** | {c["barangay"]} |'
            for idx, c in enumerate(temps, 1)
        ]
        temp_table = '\n'.join([
            '| # | CSWDO Temporary Evacuation Center | Barangay |',
            '| --- | --- | --- |',
            *temp_rows,
        ])
        parts = [
            '### Baguio City Designated Evacuation Areas (LDRRM Plan Table 1.14)',
            f'#### 2 Major Dedicated Evacuation Centers\n{major_list}',
            f'#### 65 CSWDO Temporary Evacuation Centers\n{temp_table}',
            '#### Additional Designated Local & Alternate Sites\n'
            '- **All 129 Barangay Covered Courts** (designated local evacuation sites, LDRRM Plan p. 31).\n'
            '- **CSWDO Alternate Facilities** (Hydromet Contingency Plan Table 12, p. 51): 110 Day Care Centers, 10 Senior Citizens Centers, Kayang Youth Home & Family Resource Center, Youth Auditorium, and CSWDO Conference Hall (Upper Session Road).',
            '*Tip: Turn **Location** on and ask **"Where is the nearest evacuation area?"**, or ask **"Where is the nearest evacuation area in [Barangay]"** for distance-ranked sites. Always confirm active shelters with Baguio CDRRMO / CSWDO.*',
        ]
        return self._reply('\n\n'.join(parts), citations=[citation], maps=maps, response_type='preparedness', evidence_status='partially_supported')

    def query(self, question: str, location=None) -> dict | None:
        text = _normal(question)
        hazards = [hazard for hazard in HAZARDS if any(_contains(text, alias) for alias in hazard.aliases)]
        map_word = bool(re.search(r'\b(?:map|maps|mapa)\b', text))
        show_word = bool(re.search(r'\b(?:show|display|open|view|see|send|load|image|images|picture|pictures|ipakita|pakita)\b', text))
        map_request = ((map_word and (show_word or len(text.split()) <= 10))
                       or (show_word and bool(hazards) and bool(re.search(r'\b(?:image|images|picture|pictures)\b', text))))
        document_request = self._prefers_document_rag(question, map_request=map_request)
        if document_request and not map_request:
            return None
        maps = []
        missing_maps = 0
        if map_request:
            wanted = {('physical-environmental' if hazard.id == 'flood' else hazard.id) for hazard in hazards}
            wanted = wanted or set(MAPS)
            for map_id, details in MAPS.items():
                if map_id not in wanted:
                    continue
                try:
                    self.map_asset(map_id)
                except LocalRagError:
                    missing_maps += 1
                    continue
                maps.append({'id': map_id, **{key: details[key] for key in ('title', 'alt', 'note')}})

        if (
            _EVAC_PLACE.search(text)
            and not re.search(r'\b(?:family evacuation plan|evacuation plan|how (?:do|to) evacuate|when to evacuate)\b', text)
            and not re.search(r'\b(?:hospitals?|health cent(?:er|re)s?|fire stations?|eoc|rivers?|faults?|scenarios?|response clusters?)\b', text)
        ):
            evac_reply = self._evacuation_reply(text, location, maps)
            if evac_reply is not None:
                return evac_reply

        # Do not infer an operator such as "at least" or "not Low" as an
        # equality filter. Those questions continue to the ordinary RAG path.
        class_question = re.sub(r'\b(?:very\s+)?(?:low|moderate|medium|high)\s+confidence\b', '', text)
        classes = _classes(class_question)
        collective = bool(re.search(r'\b(?:all|list|which|where|what|barangay|barangays|brgy|areas|places|locations|lugar|lahat|alin|ano|saan)\b', text))
        equality = not bool(re.search(r'\b(?:not|except|excluding|without|above|below|least|unknown|between)\b', text))
        spatial = bool(re.search(r'\b(?:near|nearest|within|meters?|metres?|kilometers?|kilometres?|km|coordinates?|latitude|longitude|gps|parcel|lot|property|house)\b', text))
        explicit_range = len(classes) == 2 and bool(re.search(
            r'\b(?:very\s+(?:low|high)|low|moderate|medium|high)\s+(?:to|and)\s+(?:very\s+(?:low|high)|low|moderate|medium|high)\b',
            class_question,
        ))
        or_classes = len(classes) >= 2 and bool(re.search(
            r'\b(?:very\s+(?:low|high)|low|moderate|medium|high)\s+(?:or|o)\s+(?:very\s+(?:low|high)|low|moderate|medium|high)\b',
            class_question,
        ))
        area_or_hazard_cue = bool(re.search(r'\b(?:risk|risks|hazard|hazards|barangay|barangays|brgy|area|areas|places|locations|lugar|panganib|worksheet)\b', text))
        location_ref = bool(_LOCATION_REF.search(text))
        location_query_cue = bool(re.search(
            r'\b(?:risk|risks|category|categories|level|levels|rating|ratings|hazard|hazards|profile|assessment|'
            r'barangay|brgy|where am i|where i am|location|lokasyon|lugar|panganib|anong barangay)\b',
            text,
        )) or bool(hazards) or map_request
        current_location_request = location_ref and location_query_cue and not re.search(
            r'\b(?:weather|temperature|rain|storm|typhoon|forecast|panahon|ulan|bagyo)\b',
            text,
        )
        filter_request = collective and len(hazards) == 1 and (len(classes) == 1 or explicit_range or or_classes) and equality and not spatial
        multi_hazard_filter_request = (
            collective and len(hazards) == 0 and len(classes) == 1 and area_or_hazard_cue and equality and not spatial
        )
        self_location_statement = bool(_SELF_LOCATION_STATEMENT.search(text)) and not re.search(
            r'\b(?:weather|temperature|rain|storm|typhoon|forecast|panahon|ulan|bagyo)\b',
            text,
        )
        profile_request = bool(re.search(
            r'\b(?:risk|risks|category|hazard|hazards|profile|worksheet|assessment|panganib|'
            r'info|information|details|about|tell|summary|population|barangay|brgy|compare|impormasyon|tungkol)\b',
            text,
        )) or bool(hazards) or self_location_statement
        # Displaying a fixed image does not require opening an unrelated XLSX.
        wants_profile_with_map = bool(re.search(r'\b(?:risk|risks|category|profile|worksheet|assessment|panganib)\b', text))
        worksheet = self._worksheet() if not document_request and (
            current_location_request or self_location_statement or filter_request or multi_hazard_filter_request
            or (profile_request and (not map_request or wants_profile_with_map))
        ) else None
        if worksheet:
            spec, records = worksheet
            named = [record for record in records if any(_contains(text, alias) for alias in _aliases(record['name']))]
            # A name also found inside a longer matched name should not add an
            # unrelated row (e.g. a hypothetical "Camp" and "Camp Seven").
            named = [record for record in named if not any(
                other is not record and _contains(_normal(other['name']), _normal(record['name']))
                and len(other['name']) > len(record['name']) for other in named)]
            if self_location_statement and named:
                target_rec = named[0]
                selected_hazards = hazards or [hazard for hazard in HAZARDS if hazard.primary]
                citations = [self._citation(spec, target_rec)]
                results = [self._item(spec, target_rec, hazard, 1) for hazard in selected_hazards]
                flds = target_rec['fields']
                risk_table = [
                    '| Hazard Category | Provisional Rating |',
                    '| --- | --- |',
                    *[f'| {h.column} | **{flds.get(h.column, "Not assessed")}** |' for h in selected_hazards],
                ]
                answer_lines = [
                    f'### {target_rec["name"]} — Hazard Profile & Nearest Evacuation Areas',
                    '\n'.join(risk_table),
                ]
                meta_bullets = []
                if flds.get('psgc'):
                    meta_bullets.append(f'- **PSGC Code:** `{flds["psgc"]}`')
                if flds.get('population'):
                    pop_raw = flds['population']
                    pop_fmt = f'{int(pop_raw):,}' if pop_raw.isdigit() else pop_raw
                    meta_bullets.append(f'- **2020 Population:** {pop_fmt}')
                if flds.get('hydromet_exposure'):
                    meta_bullets.append(f'- **Hydromet Exposure (Table 5):** {flds["hydromet_exposure"]}')
                if flds.get('Fault proximity') and not flds['Fault proximity'].lower().startswith(('not assessed', 'needs validation')):
                    meta_bullets.append(f'- **Fault Reference:** {flds["Fault proximity"]}')
                if flds.get('facilities'):
                    meta_bullets.append(f'- **Density & Facilities:** {flds["facilities"]}')
                if meta_bullets:
                    answer_lines.append('### Planning Context\n' + '\n'.join(meta_bullets))

                # Also attach nearest official evacuation centers for this barangay!
                geo = next(
                    (g for g in load_baguio_geometries() if flds.get('psgc') and g['psgc'] == flds['psgc']),
                    None,
                )
                if geo is not None and load_evacuation_areas():
                    lat, lon = geo['centroid']
                    nearest, major = nearest_evacuation_areas(lat, lon, limit=5, preferred_psgc=geo['psgc'])
                    if nearest:
                        evac_rows = [
                            f'| **{c["name"]}** | {c["barangay"]} | {"Major Dedicated" if c["tier"] == "major" else "CSWDO Temporary"} | {self._format_distance(c["distance_meters"], c["same_barangay"])} |'
                            for c in nearest
                        ]
                        evac_table = '\n'.join([
                            '| Evacuation Area | Barangay | Type | Approx. Distance |',
                            '| --- | --- | --- | --- |',
                            *evac_rows,
                        ])
                        evac_notes = [
                            f'- **Local Barangay Site:** **{target_rec["name"]} Barangay Covered Court** (LDRRM Plan p. 31).',
                        ]
                        if major and all(c['id'] != major['id'] for c in nearest):
                            evac_notes.append(
                                f'- **Nearest Major Dedicated Center:** **{major["name"]}** ({major["barangay"]}, {self._format_distance(major["distance_meters"], major["same_barangay"])}).'
                            )
                        answer_lines.append(
                            f'### Nearest Evacuation Areas in / near {target_rec["name"]}\n\n'
                            + evac_table + '\n\n' + '\n'.join(evac_notes)
                        )
                        citations.append(self._evacuation_citation())

                answer_lines.append(
                    '*Provisional planning ratings and LDRRM Plan Table 1.14 inventory; confirm active shelters with Baguio CDRRMO / CSWDO during an emergency.*'
                )
                return self._reply('\n\n'.join(answer_lines), results=results, citations=citations, maps=maps)
            if self_location_statement and not named and not hazards and not current_location_request:
                return self._reply(
                    'SANDIG’s 129-barangay hazard profiles and 67-site evacuation area directory currently cover **Baguio City** only.\n\n'
                    '- If you are in Baguio City, name your barangay (for example, *"I am located in Irisan"*, *"I am located in Camp 7"*, or *"I am located in Aurora Hill"*); or\n'
                    '- Click the **Location** toggle below the chat box to detect your Baguio barangay automatically.',
                    maps=maps,
                    response_type='general_information',
                    evidence_status='insufficient_evidence',
                )
            if current_location_request and not named:
                if location is None:
                    return self._reply(
                        'Location sharing is currently off (or browser permission was not granted), so SANDIG cannot detect which Baguio City barangay you are in.\n\n'
                        '- Click the **Location** toggle below the chat box to turn it on and ask again; or\n'
                        '- Name your Baguio City barangay directly (for example, *"I am located in Irisan"* or *"Risk category in Camp 7"*).',
                        maps=maps,
                    )
                loc_match = locate_baguio_barangay(
                    float(location.latitude),
                    float(location.longitude),
                    float(location.accuracy) if location.accuracy is not None else None,
                )
                if not loc_match.inside_baguio or not loc_match.name:
                    km = loc_match.distance_meters / 1000.0
                    return self._reply(
                        f'Your current device location appears to be **outside Baguio City** (~{km:,.1f} km from Baguio City center). '
                        'SANDIG’s 129-barangay hazard risk dataset only covers **Baguio City**.\n\n'
                        'You can still ask about any Baguio City barangay by name (for example, *"Tell me about Irisan"* or *"What are the low risk hazard areas in Baguio?"*).',
                        maps=maps,
                    )
                matched_record = next(
                    (r for r in records if loc_match.psgc and r['fields'].get('psgc') == loc_match.psgc),
                    None,
                ) or next(
                    (r for r in records if _normal(r['name']) == _normal(loc_match.name)
                     or any(_normal(a) == _normal(loc_match.name) for a in _aliases(r['name']))),
                    None,
                )
                if matched_record is not None:
                    selected_hazards = hazards or [hazard for hazard in HAZARDS if hazard.primary]
                    citations = [self._citation(spec, matched_record)]
                    results = [self._item(spec, matched_record, hazard, 1) for hazard in selected_hazards]
                    flds = matched_record['fields']
                    acc_note = (
                        f' (GPS accuracy ±{int(round(loc_match.accuracy_meters)):,} m)'
                        if loc_match.accuracy_meters is not None and loc_match.accuracy_meters > 0
                        else ''
                    )
                    method_note = (
                        'Matched via PSA/NAMRIA Baguio City barangay boundary polygon'
                        if loc_match.matched_by == 'polygon'
                        else f'Nearest Baguio City barangay (~{int(round(loc_match.distance_meters)):,} m from boundary center)'
                    )
                    risk_table = [
                        '| Hazard Category | Provisional Rating |',
                        '| --- | --- |',
                        *[f'| {h.column} | **{flds.get(h.column, "Not assessed")}** |' for h in selected_hazards],
                    ]
                    answer_lines = [
                        f'### Current Location Hazard Profile: **{matched_record["name"]}**',
                        f'{method_note}{acc_note}. Provisional barangay ratings from the current Baguio City workbook:',
                        '\n'.join(risk_table),
                    ]
                    if loc_match.nearby_barangays:
                        answer_lines.append(
                            f'**Nearby barangays within GPS sensitivity radius:** {", ".join(loc_match.nearby_barangays)}. '
                            'If you are near a barangay border or GPS accuracy is wide, check adjacent barangays too.'
                        )
                    meta_bullets = []
                    if flds.get('psgc'):
                        meta_bullets.append(f'- **PSGC Code:** `{flds["psgc"]}` (PSA Baguio City Roster)')
                    if flds.get('population'):
                        pop_raw = flds['population']
                        pop_fmt = f'{int(pop_raw):,}' if pop_raw.isdigit() else pop_raw
                        meta_bullets.append(f'- **2020 Population:** {pop_fmt} (Earthquake Contingency Plan, Table 4)')
                    if flds.get('hydromet_exposure'):
                        meta_bullets.append(f'- **Documented Hydromet Exposure (Table 5):** {flds["hydromet_exposure"]}')
                    if flds.get('Fault proximity') and not flds['Fault proximity'].lower().startswith(('not assessed', 'needs validation')):
                        meta_bullets.append(f'- **Fault Reference:** {flds["Fault proximity"]}')
                    if flds.get('facilities'):
                        meta_bullets.append(f'- **Density & Reference Facilities (LDRRM Plan):** {flds["facilities"]}')
                    if meta_bullets:
                        answer_lines.append('### Barangay Profile & Planning Context\n' + '\n'.join(meta_bullets))
                    tips = _preparedness_focus(flds)
                    if tips and not hazards:
                        answer_lines.append('### Key Preparedness Focus\n' + '\n'.join(f'- {tip}' for tip in tips))
                    answer_lines.append(
                        '*Note: These are provisional historical barangay-level planning ratings, not a live alert or parcel-level engineering safety clearance.*'
                    )
                    return self._reply('\n\n'.join(answer_lines), results=results, citations=citations, maps=maps)
            if multi_hazard_filter_request and not named:
                requested = classes[0]
                primary_hazards = [h for h in HAZARDS if h.primary]
                summary_rows = []
                matched_by_barangay: dict[int, list[tuple[Hazard, str, bool]]] = {}
                for h in primary_hazards:
                    exact_recs = []
                    range_recs = []
                    for r in records:
                        val = r['fields'].get(h.column, '')
                        ok, is_range = _cell_matches_class(val, requested)
                        if not ok:
                            continue
                        if is_range:
                            range_recs.append(r)
                        else:
                            exact_recs.append(r)
                    extra_note = ''
                    if requested == 'low' and h.id == 'landslide':
                        very_low = sum(1 for r in records if _single_class(r['fields'].get(h.column, '')) == 'very low')
                        if very_low:
                            extra_note = f'Plus {very_low} Very Low'
                    elif h.id == 'forest-fire':
                        unclassified = sum(1 for r in records if 'not classified' in r['fields'].get(h.column, '').lower())
                        if unclassified:
                            extra_note = f'{unclassified} uncolored/unclassified'
                    elif h.id == 'seismic' and requested in {'very low', 'low', 'moderate'}:
                        extra_note = 'All 129 are High–Very High'
                    elif h.id == 'physical-environmental' and requested in {'very low', 'low'}:
                        extra_note = 'All 129 are Moderate–High'
                    total_h = len(exact_recs) + len(range_recs)
                    summary_rows.append((h.column.replace(' Hazard', ''), len(exact_recs), len(range_recs), total_h, extra_note or '—'))
                    for rec in exact_recs:
                        matched_by_barangay.setdefault(rec['row'], []).append((h, rec['fields'].get(h.column, ''), False))
                    for rec in range_recs:
                        matched_by_barangay.setdefault(rec['row'], []).append((h, rec['fields'].get(h.column, ''), True))

                record_by_row = {r['row']: r for r in records}
                ordered_rows = sorted(matched_by_barangay)
                citations = [self._citation(spec, record_by_row[row_num]) for row_num in ordered_rows]
                results = []
                for idx, row_num in enumerate(ordered_rows, 1):
                    rec = record_by_row[row_num]
                    hits = matched_by_barangay[row_num]
                    hazard_names = ', '.join(h.column.replace(' Hazard', '') for h, _, _ in hits)
                    val_summary = ' | '.join(f'{h.column.replace(" Hazard", "")}: {val}' for h, val, _ in hits)
                    results.append({
                        'barangay': rec['name'], 'row': rec['row'],
                        'hazard': hazard_names, 'value': val_summary,
                        'note': WORKSHEET_NOTE, 'source_id': spec.source_id, 'citation': idx,
                    })

                req_title = requested.title()
                table_lines = [
                    f'| Hazard Category | Exact “{req_title}” | In Range Including “{req_title}” | Total | Notes |',
                    '| --- | --- | --- | --- | --- |',
                    *[f'| {col} | **{ex}** | {rg} | **{tot}** | {note} |' for col, ex, rg, tot, note in summary_rows],
                ]
                answer_parts = [
                    f'**{len(ordered_rows)} of {len(records)} Baguio City barangays** include **{req_title}** risk in at least one hazard category (including mixed ranges that span *{req_title}*):',
                    '\n'.join(table_lines),
                ]
                if requested == 'low':
                    both_low = [
                        r['name'] for r in records
                        if _single_class(r['fields'].get('Landslide Hazard', '')) in {'low', 'very low'}
                        and _single_class(r['fields'].get('Sinkhole Hazard', '')) == 'low'
                    ]
                    if both_low:
                        answer_parts.append(
                            f'### Barangays with Low / Very Low in Both Landslide & Sinkhole ({len(both_low)})\n'
                            + ', '.join(both_low)
                            + '.'
                        )
                elif ordered_rows:
                    listed_names = [record_by_row[r]['name'] for r in ordered_rows[:35]]
                    suffix = f' *(and {len(ordered_rows) - 35} more in the Worksheet results dropdown below)*' if len(ordered_rows) > 35 else ''
                    answer_parts.append(f'### Matching Barangays ({len(ordered_rows)})\n' + ', '.join(listed_names) + '.' + suffix)

                answer_parts.append(
                    '*Provisional planning labels (all 129 barangays carry High–Very High seismic ratings); not a property-level safety clearance.*'
                )
                return self._reply('\n\n'.join(answer_parts), results=results, citations=citations, maps=maps)
            if filter_request and not named:
                hazard = hazards[0]
                if explicit_range:
                    requested_pair = (classes[0], classes[1])
                    selected = [record for record in records if _range_classes(record['fields'].get(hazard.column, '')) == requested_pair]
                    label_str = f'{classes[0].title()} to {classes[1].title()}'
                    citations = [self._citation(spec, record) for record in selected]
                    results = [self._item(spec, record, hazard, index) for index, record in enumerate(selected, 1)]
                    names_list = ', '.join(r['name'] for r in selected)
                    answer = (
                        f'**{len(selected)} of {len(records)}** recorded barangays have the mixed range **“{label_str}”** in **{hazard.column}**.'
                        + (f'\n\n**Matching barangays:** {names_list}.' if names_list else '')
                        + '\n\n*Provisional worksheet labels; not an official safety clearance.*'
                    )
                elif or_classes:
                    wanted_set = set(classes)
                    selected = [
                        record for record in records
                        if any(_cell_matches_class(record['fields'].get(hazard.column, ''), cls)[0] for cls in wanted_set)
                    ]
                    label_str = ' or '.join(c.title() for c in classes)
                    citations = [self._citation(spec, record) for record in selected]
                    results = [self._item(spec, record, hazard, index) for index, record in enumerate(selected, 1)]
                    names_preview = ', '.join(r['name'] for r in selected[:35])
                    more_suffix = f' *(plus {len(selected) - 35} more in the Worksheet results dropdown below)*' if len(selected) > 35 else ''
                    answer = (
                        f'**{len(selected)} of {len(records)}** recorded barangays include **“{label_str}”** (exact or within a mixed range) in **{hazard.column}**.'
                        + (f'\n\n**Matching barangays:** {names_preview}.{more_suffix}' if names_preview else '')
                        + '\n\n*Provisional worksheet labels; not an official safety clearance.*'
                    )
                else:
                    requested = classes[0]
                    exact_selected = []
                    range_selected = []
                    for record in records:
                        ok, is_range = _cell_matches_class(record['fields'].get(hazard.column, ''), requested)
                        if not ok:
                            continue
                        if is_range:
                            range_selected.append(record)
                        else:
                            exact_selected.append(record)
                    selected = [*exact_selected, *range_selected]
                    citations = [self._citation(spec, record) for record in selected]
                    results = [self._item(spec, record, hazard, index) for index, record in enumerate(selected, 1)]

                    parts = [
                        f'**{len(selected)} of {len(records)}** recorded barangays include **“{requested.title()}”** in **{hazard.column}**'
                        + (
                            f' ({len(exact_selected)} exact, {len(range_selected)} within a mixed range).'
                            if range_selected
                            else '.'
                        )
                    ]
                    if exact_selected:
                        ex_preview = ', '.join(r['name'] for r in exact_selected[:35])
                        ex_more = f' *(+{len(exact_selected) - 35} more in Worksheet results below)*' if len(exact_selected) > 35 else ''
                        parts.append(f'**Exact {requested.title()} ({len(exact_selected)}):** {ex_preview}.{ex_more}')
                    if range_selected:
                        rg_preview = ', '.join(
                            f"{r['name']} ({re.split(r'[([]', r['fields'].get(hazard.column, ''), maxsplit=1)[0].strip()})"
                            for r in range_selected[:25]
                        )
                        rg_more = f' *(+{len(range_selected) - 25} more in Worksheet results below)*' if len(range_selected) > 25 else ''
                        parts.append(f'**Mixed ranges including {requested.title()} ({len(range_selected)}):** {rg_preview}.{rg_more}')
                    parts.append('*Provisional worksheet labels (Not assessed and Needs validation excluded); not an official safety clearance.*')
                    answer = '\n\n'.join(parts)
                if not selected:
                    answer += ' No matching rows were found; this does not establish that no such locations exist.'
                if maps:
                    answer += ' The supplied map is shown separately and has not been used to classify parcels.'
                elif map_request:
                    answer += ' The requested map image is unavailable; the worksheet results remain available.'
                return self._reply(answer, results=results, citations=citations, maps=maps)
            if named and profile_request:
                selected_hazards = hazards or [hazard for hazard in HAZARDS if hazard.primary]
                if len(named) * len(selected_hazards) > MAX_RESULTS:
                    return self._reply('This request would exceed the 129-result view limit. Ask about one hazard or fewer named barangays; no partial profile was returned.', maps=maps)
                citations = [self._citation(spec, record) for record in named]
                results = [self._item(spec, record, hazard, index)
                           for index, record in enumerate(named, 1) for hazard in selected_hazards]
                names_str = ', '.join(record['name'] for record in named)
                answer_lines: list[str] = []
                if len(named) == 1:
                    flds = named[0]['fields']
                    risk_table = [
                        '| Hazard Category | Provisional Rating |',
                        '| --- | --- |',
                        *[f'| {h.column} | **{flds.get(h.column, "Not assessed")}** |' for h in selected_hazards],
                    ]
                    answer_lines.append(f'### {names_str} — Hazard Profile')
                    answer_lines.append('\n'.join(risk_table))
                    meta_bullets = []
                    if flds.get('psgc'):
                        meta_bullets.append(f'- **PSGC Code:** `{flds["psgc"]}`')
                    if flds.get('population'):
                        pop_raw = flds['population']
                        pop_fmt = f'{int(pop_raw):,}' if pop_raw.isdigit() else pop_raw
                        meta_bullets.append(f'- **2020 Population:** {pop_fmt}')
                    if flds.get('hydromet_exposure'):
                        meta_bullets.append(f'- **Hydromet Exposure (Table 5):** {flds["hydromet_exposure"]}')
                    if flds.get('Fault proximity') and not flds['Fault proximity'].lower().startswith(('not assessed', 'needs validation')):
                        meta_bullets.append(f'- **Fault Reference:** {flds["Fault proximity"]}')
                    if flds.get('facilities'):
                        meta_bullets.append(f'- **Density & Facilities:** {flds["facilities"]}')
                    if meta_bullets:
                        answer_lines.append('### Planning Context\n' + '\n'.join(meta_bullets))
                    tips = _preparedness_focus(flds)
                    if tips and not hazards:
                        answer_lines.append('### Key Preparedness Focus\n' + '\n'.join(f'- {tip}' for tip in tips))
                else:
                    cols = [h.column.replace(' Hazard', '') for h in selected_hazards]
                    header = '| Barangay | ' + ' | '.join(cols) + ' |'
                    sep = '| --- | ' + ' | '.join('---' for _ in cols) + ' |'
                    data_rows = [
                        '| **' + rec['name'] + '** | ' + ' | '.join(rec['fields'].get(h.column, 'Not assessed') for h in selected_hazards) + ' |'
                        for rec in named
                    ]
                    answer_lines.append(f'### Hazard Comparison: {names_str}')
                    answer_lines.append('\n'.join([header, sep, *data_rows]))
                if any(hazard.id == 'physical-environmental' for hazard in selected_hazards):
                    answer_lines.append('*Note: Physical-environmental vulnerability is not direct flood susceptibility. Provisional planning reference; not a parcel-level safety clearance.*')
                else:
                    answer_lines.append('*Provisional planning reference; not a parcel-level safety clearance.*')
                if map_request and not maps:
                    answer_lines.append('The requested map image is unavailable; the worksheet results remain available.')
                answer = '\n\n'.join(answer_lines)
                return self._reply(answer, results=results, citations=citations, maps=maps)
        if map_request:
            answer = ('Here ' + ('is the supplied map.' if len(maps) == 1 else 'are the supplied maps.')
                      + ' Read each original legend and its qualification below. These static references do not establish current conditions or property safety.') if maps else 'The requested supplied map images are not available in the local knowledge folder.'
            if missing_maps and maps:
                answer += f' {missing_maps} requested map image(s) are unavailable.'
            if any(item['id'] == 'physical-environmental' for item in maps):
                answer += ' The file uploaded as a flood map shows physical-environmental vulnerability, not direct flood susceptibility.'
            return self._reply(answer, maps=maps)
        return None

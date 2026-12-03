import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from sandig.llm_rag_safety import CURRENT, DATA_DIR, LOCAL_CONTEXT, PROFANITY, UNRELATED, Intent, emergency_text, words

SOURCE_DOWNLOADS_DIR = DATA_DIR / 'source-downloads'
DICTIONARY_DIR = SOURCE_DOWNLOADS_DIR / 'dictionary'
_PERSONAL_OR_CLEARANCE = re.compile(
    r'\b(?:my (?:house|home|area|road|location)|near me|safe|unsafe|ligtas|open|bukas|'
    r'passable|road closures?|safe routes?|dito|bahay ko|lugar namin)\b'
)

_BAGUIO_CONTEXT = re.compile(
    r'\b(?:baguio|ldrrm|cdrrmo|cdrrmc|contingency|barangays?|brgy|worksheet|workbook|cdra|pepeng|digdig|tuba|tebbo|bghmc)\b'
)

# High-precision topic triggers for single and multi-topic (cluster) retrieval
# from the reviewed Baguio City JSON dictionaries.
_BAGUIO_CLUSTER_RULES: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    ('baguio-ldrrm-vision-thematic-areas', re.compile(r'\b(?:thematic areas?|ldrrm(?: plan)? vision|key result areas?|kras?)\b'), False),
    ('baguio-population-top-barangays', re.compile(r'\b(?:most populated|top 10 populated|population of baguio|populasyon ng baguio|pinakamaraming populasyon)\b'), False),
    ('baguio-density-land-area', re.compile(r'\b(?:densest|most densely|population density|land area|pinakamasikip)\b'), True),
    ('baguio-rivers-drainage', re.compile(r'\b(?:major rivers?|river basins?|drainage|catchments?|balili|bued|galiano|ambalanga|pangunahing ilog)\b'), True),
    ('baguio-hospitals-list', re.compile(r'\b(?:hospitals?|hospital beds?|ospital|bghmc)\b'), True),
    ('baguio-district-health-centers', re.compile(r'\b(?:district health cent(?:er|re)s?|health cent(?:er|re)s?)\b'), True),
    ('baguio-evacuation-centers-inventory', re.compile(r'\b(?:evacuation cent(?:er|re)s?|evacuation facilit(?:y|ies)|major evacuation)\b'), True),
    ('baguio-eoc-command-center', re.compile(r'\b(?:emergency operations? cent(?:er|re)|eoc|command cent(?:er|re)|cdrrmo (?:contact|directory|hotline|number))\b'), True),
    ('baguio-fire-rescue-directory', re.compile(r'\b(?:fire stations?|fire sub ?stations?|fire hotlines?|fire (?:and )?rescue directory|bumbero)\b'), True),
    ('baguio-climate-landslide-exposure', re.compile(r'\b(?:how many typhoons|typhoons? (?:per|each) year|78%|landslide surface|climate profile)\b'), True),
    ('baguio-earthquake-plan-goal', re.compile(r'\b(?:earthquake (?:contingency )?plan (?:goal|objectives?|summary)|summarize.*earthquake.*plan)\b'), False),
    ('baguio-earthquake-faults', re.compile(r'\b(?:fault lines?|earthquake faults?|digdig|tuba|tebbo|pugo fault)\b'), True),
    ('baguio-earthquake-scenarios', re.compile(r'\b(?:earthquake scenarios?|worst ?case earthquake|1990 earthquake)\b'), True),
    ('baguio-earthquake-response-clusters', re.compile(r'\b(?:earthquake.*response clusters?|response clusters?.*earthquake|8 earthquake clusters?)\b'), True),
    ('baguio-hydromet-plan-goal', re.compile(r'\b(?:hydromet(?:eorological)? (?:contingency )?plan (?:goal|objectives?|summary))\b'), False),
    ('baguio-hydromet-scenarios', re.compile(r'\b(?:typhoon scenarios?|hydromet scenarios?|worst ?case (?:typhoon|super typhoon)|pepeng)\b'), True),
    ('baguio-hydromet-cdra-exposure', re.compile(r'\b(?:table 5|cdra|exposed population|exposed individuals)\b'), True),
    ('baguio-hydromet-response-clusters', re.compile(r'\b(?:(?:hydromet|typhoon|flood).*response clusters?|response clusters?.*(?:hydromet|typhoon|flood)|8 hydromet clusters?)\b'), True),
    ('baguio-flood-exposure-barangays', re.compile(r'\b(?:flood(?:ing)? expos(?:ure|ed)|flood[- ]prone barangays?|barangays?.*(?:flood exposure|binabaha))\b'), True),
    ('baguio-fault-proximity-barangays', re.compile(r'\b(?:fault proximity|near fault|fault reference|barangays?.*fault)\b'), True),
    ('baguio-forest-fire-classified-barangays', re.compile(r'\b(?:forest fire.*barangays?|barangays?.*forest fire|classified.*forest fire)\b'), True),
    ('baguio-sinkhole-high-risk-summary', re.compile(r'\b(?:sinkhole.*(?:overview|summary|ratings?|distribution)|high.*sinkhole)\b'), True),
    ('baguio-seismic-summary', re.compile(r'\b(?:seismic.*(?:overview|summary|ratings?|distribution)|low seismic)\b'), True),
    ('baguio-landslide-high-low-summary', re.compile(r'\b(?:landslide.*(?:overview|summary|ratings?|distribution))\b'), True),
    ('baguio-phys-env-high-vulnerability', re.compile(r'\b(?:physical[- ]environmental vulnerability.*(?:overview|summary|ratings?|high))\b'), True),
    ('baguio-barangay-worksheet-overview', re.compile(r'\b(?:(?:overview|summary|summarize).*(?:129 barangay|barangay.*worksheet|hazard worksheet)|what hazards are in the.*worksheet)\b'), False),
    ('baguio-worksheet-label-definitions', re.compile(r'\b(?:not classified|uncolored on map|mixed range|worksheet labels? mean)\b'), False),
)


class BilingualAnswer(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    en: str = Field(min_length=1)
    fil: str = Field(min_length=1)


class CuratedSource(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    kind: str = 'curated_guidance'
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    url: HttpUrl
    section: str | None = None
    page: int | None = Field(default=None, ge=1)
    publication_date: date | None = None
    archive_path: str | None = Field(default=None, pattern=r'^dictionary/[a-z0-9_-]+\.pdf$')
    archive_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')

    def public_citation(self) -> dict:
        return self.model_dump(mode='json', exclude={'archive_path', 'archive_sha256'})

    @field_validator('url')
    @classmethod
    def https_only(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != 'https' or value.username or value.password:
            raise ValueError('Source must use HTTPS without credentials')
        return value

    @field_validator('kind')
    @classmethod
    def curated_only(cls, value: str) -> str:
        if value != 'curated_guidance':
            raise ValueError('Curated answer sources must use curated_guidance, not live or indexed evidence')
        return value


class FallbackReply(BaseModel):
    model_config = ConfigDict(extra='forbid')

    answers: BilingualAnswer


class CuratedAnswerEntry(FallbackReply):
    id: str = Field(pattern=r'^[a-z][a-z0-9-]*$')
    prompts: list[str] = Field(min_length=1)
    pattern: str | None = None
    citations: list[CuratedSource] = Field(min_length=1)


class CuratedAnswersFile(BaseModel):
    model_config = ConfigDict(extra='forbid')

    entries: list[CuratedAnswerEntry] = Field(min_length=1)
    fallbacks: dict[str, FallbackReply] = Field(default_factory=dict)


@dataclass(frozen=True)
class CuratedAnswerStore:
    entries: dict[str, CuratedAnswerEntry]
    aliases: dict[str, CuratedAnswerEntry]
    patterns: list[tuple[re.Pattern[str], CuratedAnswerEntry]]
    fallbacks: dict[str, FallbackReply]

    def match(self, message: str) -> CuratedAnswerEntry | None:
        text = normalize_query(message)
        if text in self.aliases:
            return self.aliases[text]

        matches = [entry for pattern, entry in self.patterns if pattern.fullmatch(text)]
        if matches:
            return matches[0] if len(matches) == 1 else None

        if not 12 <= len(text) <= 160:
            return None
        candidates = {}
        for alias, entry in self.aliases.items():
            score = near_alias(text, alias)
            if score:
                candidates[entry.id] = max(score, candidates.get(entry.id, 0))
        best = max(candidates.values(), default=0)
        winners = [self.entries[key] for key, score in candidates.items() if score == best]
        return winners[0] if len(winners) == 1 else None


def near_alias(text: str, alias: str) -> int:
    if text.replace(' ', '') == alias.replace(' ', '') and re.findall(r'\d+', text) == re.findall(r'\d+', alias):
        return 2
    tokens, expected = text.split(), alias.split()
    if len(tokens) != len(expected):
        return 0
    differences = [(actual, target) for actual, target in zip(tokens, expected) if actual != target]
    if len(differences) != 1:
        return 0
    actual, target = differences[0]
    if min(len(actual), len(target)) < 4 or not (actual.isalpha() and target.isalpha()):
        return 0
    edits = [opcode for opcode in SequenceMatcher(None, actual, target).get_opcodes() if opcode[0] != 'equal']
    return int(len(edits) == 1 and max(edits[0][2] - edits[0][1], edits[0][4] - edits[0][3]) == 1)


def normalize_query(message: str) -> str:
    return words(unicodedata.normalize('NFKC', message).casefold())


@lru_cache(maxsize=1)
def load_curated_answers() -> CuratedAnswerStore:
    for hazard in ('default', 'active_quake', 'trapped_after_quake', 'structure_fire', 'structure_flood'):
        for language in ('en', 'fil'):
            answer, sources = emergency_text(language, hazard)
            if not isinstance(answer, str) or not answer.strip() or not sources:
                raise ValueError(f'Incomplete emergency record: {hazard}/{language}')
            for source in sources:
                CuratedSource.model_validate(source)
    return load_dictionary(DICTIONARY_DIR)


def load_dictionary(directory: Path) -> CuratedAnswerStore:
    entries = {}
    aliases = {}
    patterns = []
    fallbacks = {}
    for path in sorted(directory.rglob('*.json')):
        try:
            data = CuratedAnswersFile.model_validate_json(path.read_text(encoding='utf-8'))
            for name, reply in data.fallbacks.items():
                if name in fallbacks:
                    raise ValueError(f'Duplicate curated fallback: {name}')
                fallbacks[name] = reply
            register_entries(data, entries, aliases, patterns)
        except (OSError, ValueError, re.error) as error:
            raise ValueError(f'{path}: {error}') from error
    if set(fallbacks) != {'greeting', 'thanks', 'check_in', 'out_of_scope', 'unverified', 'missing', 'profanity'}:
        raise ValueError(f'{directory}: Dictionary must contain exactly the required fallback records')
    return CuratedAnswerStore(entries, aliases, patterns, fallbacks)


def register_entries(
    data: CuratedAnswersFile,
    entries: dict[str, CuratedAnswerEntry],
    aliases: dict[str, CuratedAnswerEntry],
    patterns: list[tuple[re.Pattern[str], CuratedAnswerEntry]],
) -> None:
    for entry in data.entries:
        if entry.id in entries:
            raise ValueError(f'Duplicate curated answer ID: {entry.id}')
        entries[entry.id] = entry
        for prompt in entry.prompts:
            alias = normalize_query(prompt)
            if not alias or alias in aliases:
                raise ValueError(f'Empty or duplicate curated answer prompt in {entry.id}: {prompt!r}')
            aliases[alias] = entry
        if entry.pattern is not None:
            if not entry.pattern.strip():
                raise ValueError(f'Empty curated answer pattern in {entry.id}')
            patterns.append((re.compile(entry.pattern), entry))


def match_curated_answer(
    message: str,
    intent: Intent,
    local_places: re.Pattern[str] | None = None,
) -> tuple[str, FallbackReply]:
    store = load_curated_answers()
    route = intent.route
    if route in {'greeting', 'thanks', 'check_in'}:
        return route, store.fallbacks[route]
    if route == 'out_of_scope' and UNRELATED.search(normalize_query(message)):
        return route, store.fallbacks[route]
    text = normalize_query(message)
    restricted = route == 'weather_now' or (route == 'unverified' and (
        _PERSONAL_OR_CLEARANCE.search(text)
        or LOCAL_CONTEXT.search(text)
        or (local_places and local_places.search(text))
        or CURRENT.search(text)
    ))
    if not restricted:
        entry = store.match(message)
        if entry is None and PROFANITY.search(text):
            entry = store.match(PROFANITY.sub(' ', text))
        if entry:
            return 'preparedness', entry
    key = {'unverified': 'unverified', 'weather_now': 'unverified', 'out_of_scope': 'out_of_scope'}.get(route, 'missing')
    return key, store.fallbacks[key]


def match_curated_cluster(
    message: str,
    intent: Intent,
    local_places: re.Pattern[str] | None = None,
    *,
    max_entries: int = 3,
) -> list[CuratedAnswerEntry]:
    """Return 1 to max_entries reviewed JSON dictionary entries for single or multi-topic queries."""
    store = load_curated_answers()
    route = intent.route
    if route in {'greeting', 'thanks', 'check_in'}:
        return []
    text = normalize_query(message)
    if route == 'out_of_scope' and UNRELATED.search(text):
        return []
    restricted = route == 'weather_now' or (route == 'unverified' and (
        _PERSONAL_OR_CLEARANCE.search(text)
        or LOCAL_CONTEXT.search(text)
        or (local_places and local_places.search(text))
        or CURRENT.search(text)
    ))
    if restricted:
        return []

    matched: list[CuratedAnswerEntry] = []
    seen: set[str] = set()
    exact = store.match(message)
    if exact is None and PROFANITY.search(text):
        exact = store.match(PROFANITY.sub(' ', text))
    if exact is not None:
        matched.append(exact)
        seen.add(exact.id)

    # Also match single-topic paraphrases or multi-topic clusters from the Baguio JSON dictionaries.
    has_baguio = bool(_BAGUIO_CONTEXT.search(text))
    # Never hijack explicit document-quote queries like "what does the flood plan say"
    if not re.search(r'\b(?:what does the .* say|quote|verbatim|exact text|page \d+)\b', text):
        cluster_hits: list[CuratedAnswerEntry] = []
        for entry_id, pattern, needs_baguio in _BAGUIO_CLUSTER_RULES:
            if entry_id in seen or entry_id not in store.entries:
                continue
            if needs_baguio and not has_baguio:
                continue
            if pattern.search(text):
                cluster_hits.append(store.entries[entry_id])
                seen.add(entry_id)
                if len(matched) + len(cluster_hits) >= max_entries:
                    break
        # If an exact prompt already matched a single entry, only append extra cluster entries
        # when the user explicitly combined multiple topics (e.g. "and", "plus", ",").
        if not matched or re.search(r'\b(?:and|plus|with|at|both|all)\b|,|&', message, re.I):
            matched.extend(cluster_hits)
    return matched[:max_entries]


def match_offline_preparedness_guidance(message: str, hazard: str, language: str) -> tuple[str, dict] | None:
    entry = load_curated_answers().match(message)
    if entry is None or entry.id != hazard or len(entry.citations) != 1:
        return None
    return getattr(entry.answers, language), entry.citations[0].public_citation()


if __name__ == '__main__':
    store = load_curated_answers()
    print(f'Validated {len(store.entries)} entries, {len(store.aliases)} prompts and {len(store.fallbacks)} fallbacks.')

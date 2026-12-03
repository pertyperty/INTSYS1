import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[1] / 'data'
SAFETY_POLICY_PATH = DATA_DIR / 'policy_safety.json'
_SAFETY = json.loads(SAFETY_POLICY_PATH.read_text(encoding='utf-8'))
TOPICS = _SAFETY['topics']
_PATTERNS = {name: re.compile(pattern) for name, pattern in _SAFETY['patterns'].items()}
TRAP_SIGNAL = _PATTERNS['TRAP_SIGNAL']
DISTRESS = _PATTERNS['DISTRESS']
ACTIVE_QUAKE = _PATTERNS['ACTIVE_QUAKE']
STRUCTURE_FIRE = _PATTERNS['STRUCTURE_FIRE']
STRUCTURE_FLOOD = _PATTERNS['STRUCTURE_FLOOD']
HYPOTHETICAL = _PATTERNS['HYPOTHETICAL']
CURRENT = _PATTERNS['CURRENT']
LOCAL = _PATTERNS['LOCAL']
LOCAL_CONTEXT = _PATTERNS['LOCAL_CONTEXT']
CITY_PREP = _PATTERNS['CITY_PREP']
WEATHER_QUERY = _PATTERNS['WEATHER_QUERY']
WEATHER_EXCLUSIONS = _PATTERNS['WEATHER_EXCLUSIONS']
GENERAL = _PATTERNS['GENERAL']
UNRELATED = _PATTERNS['UNRELATED']
FILIPINO = _PATTERNS['FILIPINO']
GREETING = _PATTERNS['GREETING']
CHECK_IN = _PATTERNS['CHECK_IN']
THANKS = _PATTERNS['THANKS']
FIL_GREETING = _PATTERNS['FIL_GREETING']
EN_QUESTION = _PATTERNS['EN_QUESTION']
FIL_CONTEXT = _PATTERNS['FIL_CONTEXT']
PROFANITY = _PATTERNS['PROFANITY']


def detect_language(message: str) -> str:
    text = words(unicodedata.normalize('NFKC', message).casefold())
    if FIL_GREETING.fullmatch(text):
        return 'fil'
    if EN_QUESTION.match(text) and not FIL_CONTEXT.search(text):
        return 'en'
    return 'fil' if FILIPINO.search(text) else 'en'


@dataclass(frozen=True)
class Intent:
    route: str
    hazard: str | None = None


def words(text: str) -> str:
    return ' '.join(re.findall(r'[^\W_]+', text))


def barangay_pattern(names: list[str]) -> re.Pattern[str] | None:
    variants = []
    for name in names:
        prefix, separator, suffix = name.partition(',')
        if separator and suffix.strip():
            variants.append(f'{suffix.strip()} {prefix}')
    names = [*names, *variants]
    normalized_names = {words(unicodedata.normalize('NFKC', name).casefold()) for name in names} - {''}
    if not normalized_names:
        return None
    common_words = normalized_names & {'hillside', 'honeymoon', 'ferdinand'}
    alternatives = [re.escape(name) for name in sorted(normalized_names - common_words)]
    alternatives.extend(rf'(?:in|at|near|sa) {re.escape(name)}' for name in sorted(common_words))
    return re.compile(rf'\b(?:{"|".join(alternatives)})\b')


def classify(message: str, local_places: re.Pattern[str] | None = None) -> Intent:
    normalized = unicodedata.normalize('NFKC', message).casefold()
    text = words(normalized)
    hazards = [hazard for hazard, pattern in TOPICS.items() if re.search(rf'\b(?:{pattern})\b', text)]
    physical = [hazard for hazard in hazards if hazard != 'preparedness']
    clauses = [words(clause) for clause in re.split(r'[.!?;\n]+', normalized)]
    if _PATTERNS['HELP_ONLY'].fullmatch(text):
        return Intent('emergency')
    for clause in clauses:
        clause = _PATTERNS['DISTRESS_PREFIX'].sub('', clause)
        if HYPOTHETICAL.search(clause):
            continue
        if DISTRESS.search(clause):
            matches = []
            if 'earthquake' in hazards and TRAP_SIGNAL.search(clause):
                matches.append('trapped_after_quake')
            if STRUCTURE_FIRE.search(clause):
                matches.append('structure_fire')
            if STRUCTURE_FLOOD.search(clause):
                matches.append('structure_flood')
            return Intent('emergency', matches[0] if len(matches) == 1 else None)
        if ACTIVE_QUAKE.search(clause) and (
            _PATTERNS['QUAKE_SELF_REPORT'].match(clause) or not _PATTERNS['QUAKE_QUESTION'].match(clause)
        ):
            return Intent('emergency', 'active_quake')
    if UNRELATED.search(text):
        return Intent('out_of_scope')
    if PROFANITY.search(text) and re.fullmatch(r'(?:\b(?:you|u|ka|kayo|mo|naman|po|ang|what|the|hell)\b| )*', PROFANITY.sub('', text)):
        return Intent('profanity')
    if GREETING.fullmatch(text):
        return Intent('greeting')
    if CHECK_IN.fullmatch(text):
        return Intent('check_in')
    if THANKS.fullmatch(text):
        return Intent('thanks')
    if WEATHER_QUERY.search(text) and not WEATHER_EXCLUSIONS.search(text) and not (local_places and local_places.search(text)):
        return Intent('weather_now', 'typhoon')
    city_prep = CITY_PREP.fullmatch(text)
    if city_prep and len(physical) == 1 and re.fullmatch(TOPICS[physical[0]], city_prep['topic']):
        return Intent('city_preparedness', physical[0])
    if CURRENT.search(text) or LOCAL.search(text) or LOCAL_CONTEXT.search(text) or len(physical) > 1:
        return Intent('unverified', physical[0] if len(physical) == 1 else None)
    if local_places and local_places.search(text):
        return Intent('unverified', physical[0] if len(physical) == 1 else None)
    if not hazards:
        return Intent('out_of_scope')
    if not GENERAL.search(text):
        return Intent('unverified')
    return Intent('preparedness', (physical or hazards)[0])


def emergency_text(language: str, hazard: str | None) -> tuple[str, list[dict]]:
    records = _SAFETY['emergency']
    record = records[hazard or 'default']
    return record['answers'][language], record['citations']

"""Private, page-preserving document RAG stored on the operator's computer.

Only metadata is returned by status/catalog methods. Text and embeddings remain
in the configured private directory and are sent only to loopback Ollama.
"""

import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
import unicodedata
from collections.abc import Callable
from collections import Counter
from datetime import date, datetime, timezone
from numbers import Real
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from filelock import FileLock, Timeout as FileLockTimeout
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from sandig.rag_catalog import CatalogError, HttpsUrl, Source
from sandig.rag_index import OllamaEmbedder
from sandig.llm_ollama import LocalModelError, require_local_model
from sandig.rag_pdf import extract_pdf_page_text


ROOT = Path(__file__).resolve().parents[2]
CHUNK_WORDS = 320
CHUNK_OVERLAP = 60
MAX_DOCUMENT_BYTES = 128 * 1024 * 1024
MAX_CHUNKS = 12000
EMBED_BATCH = 16

# Keep retrieval independent of particular documents or answers. Source names
# are used to select a corpus, while passage words score the actual question.
RETRIEVAL_STOP_WORDS = set(('a an and are as at be been by can could did do does for from had has have '
                          'how i in into is it its me my of on or our please should that the their them '
                          'there these they this to us was were what when where which who why will with '
                          'would you your about according document documents pdf source sources say says '
                          'said tell explain give show find quote quoted text page pages '
                          'ang mga ng sa ano paano alin sino tungkol po naman itong').split())
SOURCE_CUES = {'plan', 'document', 'pdf', 'report', 'according', 'source', 'manual', 'handbook',
               'worksheet', 'spreadsheet', 'workbook', 'sheet', 'guide', 'cp'}
SOURCE_NAME_JOINERS = {'a', 'an', 'the', 'of', 'for', 'and'}
WORKSHEET_CUES = {'worksheet', 'spreadsheet', 'workbook', 'sheet'}
SOURCE_ABBREVIATIONS = {'cp': ('contingency', 'plan'), 'eq': ('earthquake',),
                        'hh': ('hydrometeorological', 'hazards')}
TOPIC_EXPANSIONS = {'purpose': ('goal', 'objective', 'aim'), 'goal': ('objective', 'aim'),
                    'objective': ('goal', 'aim'), 'responsibility': ('role', 'function'),
                    'role': ('responsibility', 'function'), 'lead': ('leader', 'agency')}
MONTH_WORDS = set('january february march april may june july august september october november december'.split())


def identity_words(text: str) -> list[str]:
    return re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text).casefold())


def retrieval_words(text: str) -> list[str]:
    words = []
    for word in identity_words(text):
        if word in RETRIEVAL_STOP_WORDS:
            continue
        if len(word) > 4 and word.endswith('ies'):
            word = word[:-3] + 'y'
        elif len(word) > 3 and word.endswith('s') and not word.endswith(('ss', 'us', 'is')):
            word = word[:-1]
        words.append(word)
    return words


def source_query(question: str, documents: list['DocumentSpec']) -> tuple[set[str], set[str], list[str]]:
    """Separate explicit source intent from the words that must occur in its body."""
    original = identity_words(question)
    expanded = [part for word in original for part in SOURCE_ABBREVIATIONS.get(word, (word,))]
    ordered_query = retrieval_words(' '.join(expanded))
    # Topic separators ("say about", "which", etc.) must break name runs even
    # though the body-search tokenizer removes them. Only ordinary title
    # joiners may disappear inside an identifying phrase.
    name_query = [(retrieval_words(word) or [''])[0]
                  for word in expanded if word not in SOURCE_NAME_JOINERS]
    query_words = set(ordered_query)
    names = {spec.source_id: set(retrieval_words(spec.title + ' ' + spec.source_id + ' ' + Path(spec.file).stem))
             - MONTH_WORDS for spec in documents}
    frequencies = Counter(word for words in names.values() for word in words if not word.isdigit())
    normalized_query = ' ' + ' '.join(original) + ' '
    hard, soft, removed = set(), set(), set()
    for spec in documents:
        words = names[spec.source_id]
        matching = words & query_words
        distinct = {word for word in matching if frequencies[word] == 1 and len(word) >= 3 and not word.isdigit()}
        id_tokens = set(retrieval_words(spec.source_id))
        title_tokens = set(retrieval_words(spec.title))
        # IDs often carry a source acronym absent from an expanded title (e.g.
        # an operator's "urban-drrm-plan"); it is an explicit source reference.
        acronym = any(word in distinct and len(word) >= 3 and word.isalpha()
                      and word not in title_tokens and word in original for word in id_tokens)
        exact_name = any(' ' + ' '.join(identity_words(name)) + ' ' in normalized_query
                         for name in (spec.source_id, spec.title, Path(spec.file).stem))
        longest_run = run = 0
        name_runs = []
        current_run = []
        for word in name_query:
            run = run + 1 if word in words else 0
            longest_run = max(longest_run, run)
            if word in words:
                current_run.append(word)
            elif current_run:
                name_runs.append(current_run)
                current_run = []
        if current_run:
            name_runs.append(current_run)
        # An explicit source can be uniquely named by a combination even when
        # none of its individual words is unique after adding related sources.
        # Keep the words in one uninterrupted query run; unrelated topic words
        # elsewhere in the question must not become a fabricated source name.
        unique_combination = False
        if set(original) & SOURCE_CUES:
            for name_run in name_runs:
                identifying = {word for word in name_run if not word.isdigit()}
                if len(identifying) < 2 or not identifying - SOURCE_CUES:
                    continue
                owners = [source_id for source_id, source_words in names.items()
                          if identifying <= source_words]
                if owners == [spec.source_id]:
                    unique_combination = True
                    break
        # A topic such as "camp management" must not select a different plan
        # merely because "Management" appears somewhere in its title.
        if exact_name or unique_combination or (distinct and (acronym or (set(original) & SOURCE_CUES and longest_run >= 2))):
            hard.add(spec.source_id)
            removed.update(matching)
        elif matching:
            soft.add(spec.source_id)
    if set(original) & WORKSHEET_CUES and not hard:
        hard = {spec.source_id for spec in documents if spec.source_type == 'worksheet'}
        removed.update(word for source in hard for word in names[source] & query_words)
    topic = [word for word in retrieval_words(' '.join(expanded)) if word not in removed]
    return hard, soft, topic


def worksheet_name(section: str) -> str | None:
    match = re.search(r'\brow\s+\d+\s*[—–/:\-]\s*(.+)$', section, re.IGNORECASE)
    return match[1].strip() if match else None


def rank_local_passages(question: str, records: list[dict], distances: dict[str, float],
                        documents: list['DocumentSpec'], limit: int, max_distance: float) -> list[dict]:
    """BM25 + vector candidates, with explicit source and row identity preserved."""
    hard, soft, topic = source_query(question, documents)
    allowed = {spec.source_id for spec in documents}
    records = [record for record in records if record['metadata'].get('source_id') in (hard or allowed)]
    if not records or limit <= 0:
        return []
    normalized_question = ' ' + ' '.join(identity_words(question)) + ' '
    named = set()
    name_matches = []
    for record in records:
        if record['metadata'].get('source_type') != 'worksheet':
            continue
        name = worksheet_name(record['metadata'].get('section', ''))
        if not name:
            continue
        # The official row label may include an alternative name in parentheses.
        aliases = {name, name.partition('(')[0].strip()}
        for alias in aliases:
            normalized_name = ' '.join(identity_words(alias))
            phrase = ' ' + normalized_name + ' '
            if normalized_name and phrase in normalized_question:
                name_matches.append((len(normalized_name), normalized_name, record['id']))
    # A longer named place wins over a shorter row name contained inside it.
    longer_names = []
    for _, name, identifier in sorted(name_matches, reverse=True):
        if any(' ' + name + ' ' in ' ' + other + ' ' and name != other for other in longer_names):
            continue
        named.add(identifier)
        longer_names.append(name)
    worksheet_requested = bool(set(identity_words(question)) & WORKSHEET_CUES) or bool(
        hard and all(spec.source_type == 'worksheet' for spec in documents if spec.source_id in hard))
    if named:
        records = [record for record in records if record['metadata'].get('source_type') != 'worksheet'
                   or record['id'] in named]
        if worksheet_requested:
            records = [record for record in records if record['id'] in named]
    elif worksheet_requested and len(records) > limit and set(identity_words(question)) & {'all', 'every', 'which', 'count', 'many', 'list'}:
        # Broad worksheet filters need the complete table helper, not arbitrary
        # nearest rows that could look like an exhaustive list.
        return []
    if not records:
        return []

    frequencies = [Counter(retrieval_words(record['passage'])) for record in records]
    lengths = [sum(counts.values()) for counts in frequencies]
    mean_length = max(1.0, sum(lengths) / len(records))
    document_frequency = Counter(word for counts in frequencies for word in counts)
    query_weights = {word: 1.0 for word in topic}
    for word in topic:
        for synonym in TOPIC_EXPANSIONS.get(word, ()):
            query_weights.setdefault(synonym, 0.6)
    idf = {word: math.log(1 + (len(records) - document_frequency[word] + 0.5)
                          / (document_frequency[word] + 0.5)) for word in query_weights}
    lexical = {}
    coverage = {}
    for record, counts, length in zip(records, frequencies, lengths, strict=True):
        lexical[record['id']] = sum(weight * idf[word] * counts[word] * 2.2
                                    / (counts[word] + 1.2 * (0.25 + 0.75 * length / mean_length))
                                    for word, weight in query_weights.items() if counts[word])
        coverage[record['id']] = (sum(idf[word] for word in set(topic) if counts[word])
                                   / max(0.001, sum(idf[word] for word in set(topic))))
    maximum = max(lexical.values(), default=0) or 1
    candidate_count = max(24, limit * 6)
    lexical_candidates = {key for key, score in sorted(lexical.items(), key=lambda item: (-item[1], item[0]))[:candidate_count] if score > 0}
    semantic_candidates = {key for key, distance in sorted(distances.items(), key=lambda item: (item[1], item[0]))[:candidate_count]
                           if distance <= max_distance}
    source_names = {spec.source_id: set(retrieval_words(spec.title + ' ' + spec.source_id)) for spec in documents}
    scored = []
    by_id = {record['id']: record for record in records}
    for record, counts in zip(records, frequencies, strict=True):
        identifier = record['id']
        if identifier not in lexical_candidates | semantic_candidates | named:
            continue
        distance = distances.get(identifier, math.inf)
        semantic = max(0.0, 1.0 - distance / max(0.001, max_distance))
        score = 0.55 * lexical[identifier] / maximum + 0.25 * coverage[identifier] + 0.20 * semantic
        if record['metadata'].get('source_id') in soft:
            score += 0.04
        if identifier in named:
            score += 1.0
        passage = record['passage']
        words = set(counts)
        title_only = (sum(counts.values()) < 65
                      and len(words - source_names[record['metadata']['source_id']] - MONTH_WORDS) < 10)
        contents = bool(re.search(r'\btable\s+of\s+contents\b', passage[:180], re.IGNORECASE)
                        or len(re.findall(r'\.{3,}', passage)) >= 3)
        if contents:
            score *= 0.3
        elif title_only and coverage[identifier] == 0:
            score *= 0.15
        scored.append((score, identifier))
    ranked = [identifier for _, identifier in sorted(scored, key=lambda item: (-item[0], item[1]))]
    selected = ranked[:limit]

    # Bring a tightly adjacent continuation into the context as a SEPARATE
    # citation. This never merges pages or assigns a neighbor's text to an anchor.
    enumeration = bool(set(topic) & {'area', 'goal', 'objective', 'component', 'step', 'framework', 'role'})
    protected = set(selected[:2]) | named
    for anchor_id in selected[:2]:
        if len(selected) >= limit and not enumeration:
            continue
        anchor = by_id[anchor_id]
        page = anchor['metadata'].get('page')
        if not isinstance(page, int) or page < 1:
            continue
        next_page = [record for record in records if record['metadata'].get('source_id') == anchor['metadata'].get('source_id')
                     and record['metadata'].get('page') == page + 1 and record['id'] not in selected]
        if not next_page:
            continue
        neighbor = max(next_page, key=lambda record: (lexical[record['id']], record['id']))
        unfinished = bool(re.search(r'(?:[,;:\-]|\b(?:and|of|the|to|including))\s*$', anchor['passage'], re.IGNORECASE))
        if not (lexical[neighbor['id']] > 0 or unfinished or enumeration):
            continue
        if len(selected) >= limit:
            removable = next((identifier for identifier in reversed(selected) if identifier not in protected), None)
            if removable is None:
                continue
            selected.remove(removable)
        selected.append(neighbor['id'])
        protected.add(neighbor['id'])
    return [by_id[identifier] for identifier in selected]


class LocalRagError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class DocumentSpec(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    source_id: str = Field(pattern=r'^[a-z0-9][a-z0-9-]{0,63}$')
    file: str = Field(min_length=1, max_length=500)
    pages_file: str | None = Field(default=None, min_length=1, max_length=500)
    sheet_name: str | None = Field(default=None, min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=240)
    publisher: str = Field(min_length=1, max_length=240)
    version: str = Field(pattern=r'^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$')
    publication_date: date | None = None
    retrieval_date: date | None = None
    url: HttpsUrl | None = None
    historical: bool = True
    confidential: bool = True
    coverage: str = Field(default='Baguio City', max_length=240)
    hazards: list[str] = Field(default_factory=list, max_length=20)
    source_type: str = Field(default='document', pattern=r'^(document|worksheet)$')
    verification_status: str = Field(default='local', pattern=r'^(local|unverified)$')
    reviewed: bool = False
    description: str | None = Field(default=None, max_length=2000)
    sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')

    @model_validator(mode='after')
    def worksheet_is_provisional(self):
        if Path(self.file).suffix.lower() == '.xlsx':
            self.source_type = 'worksheet'
        if self.source_type == 'worksheet':
            self.verification_status = 'unverified'
        return self


class KnowledgeManifest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    schema_version: int = Field(default=1, ge=1, le=1)
    documents: list[DocumentSpec] = Field(min_length=1, max_length=50)

    @model_validator(mode='after')
    def distinct_sources(self):
        if len({source.source_id for source in self.documents}) != len(self.documents):
            raise ValueError('Source IDs must be unique.')
        return self


class PageText(BaseModel):
    model_config = ConfigDict(extra='forbid')

    page: int | None = Field(default=None, ge=1)
    section: str | None = Field(default=None, max_length=500)
    text: str = Field(max_length=2_000_000)

    @model_validator(mode='after')
    def locate_text(self):
        if self.page is None and not (self.section or '').strip():
            raise ValueError('A non-PDF excerpt needs a section or worksheet row.')
        return self


def configured_path(value: str | Path | None, variable: str, fallback: str) -> Path:
    path = Path(value or os.getenv(variable, fallback)).expanduser()
    return (path if path.is_absolute() else ROOT / path).resolve()


def relative_private_file(base: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute() or '\\' in value or '..' in candidate.parts:
        raise LocalRagError('manifest_invalid', 'Document paths must stay inside the knowledge folder.')
    target = (base / candidate).resolve()
    if not target.is_relative_to(base.resolve()):
        raise LocalRagError('manifest_invalid', 'A document path leaves the knowledge folder.')
    try:
        if not stat.S_ISREG(target.stat().st_mode) or not 0 < target.stat().st_size <= MAX_DOCUMENT_BYTES:
            raise ValueError
    except (OSError, ValueError):
        raise LocalRagError('manifest_invalid', 'A manifest document is missing, empty, or too large.') from None
    return target


def local_ollama_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'}
            or parsed.username or parsed.password or parsed.path not in {'', '/'}
            or parsed.query or parsed.fragment):
        raise ValueError('Private document inference requires loopback HTTP Ollama.')
    return value.rstrip('/')


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def clean_text(text: str) -> str:
    normalized = unicodedata.normalize('NFC', text).replace('\x00', '')
    return '\n'.join(line.rstrip() for line in normalized.splitlines()).strip()


def page_chunks(pages: list[PageText], *, words: int = CHUNK_WORDS, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    if words < 20 or not 0 <= overlap < words:
        raise ValueError('Invalid chunk size or overlap.')
    chunks = []
    for page in pages:
        cleaned = clean_text(page.text)
        # Preserve line breaks for pages with Markdown tables (PDF tables),
        # while keeping flat whitespace normalization for worksheet rows.
        preserve_lines = page.page is not None and '\n| ' in cleaned
        if not preserve_lines:
            flat_tokens = cleaned.split()
            for start in range(0, len(flat_tokens), words - overlap):
                excerpt = flat_tokens[start:start + words]
                if not excerpt:
                    continue
                chunks.append({'page': page.page, 'section': page.section, 'passage': ' '.join(excerpt)})
                if start + words >= len(flat_tokens):
                    break
            continue
        tokens: list[tuple[str, str]] = []
        lines = cleaned.splitlines()
        for line_idx, raw_line in enumerate(lines):
            line_words = raw_line.split()
            if not line_words:
                continue
            for w_idx, word in enumerate(line_words):
                is_line_end = w_idx == len(line_words) - 1
                sep = '\n' if (is_line_end and line_idx < len(lines) - 1) else ' '
                tokens.append((word, sep))
        for start in range(0, len(tokens), words - overlap):
            excerpt = tokens[start:start + words]
            if not excerpt:
                continue
            rendered = ''.join(
                word + (sep if idx < len(excerpt) - 1 else '')
                for idx, (word, sep) in enumerate(excerpt)
            )
            chunks.append({'page': page.page, 'section': page.section, 'passage': rendered})
            if start + words >= len(tokens):
                break
    return chunks


def extract_worksheet(path: Path, sheet_name: str = 'Barangays', *,
                      source_cells: dict[str, list[str]] | None = None) -> list[PageText]:
    """Read row passages and optionally retain literal cells for searchable quotes.

    The optional collector is private retrieval context, not indexed text. Its
    keys are the same real-row locators used by the existing passage serializer.
    """
    try:
        import openpyxl
        formulas = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
        cached = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception:
        raise LocalRagError('manifest_invalid', 'The worksheet could not be read. Check the XLSX file and openpyxl installation.') from None
    try:
        if sheet_name not in formulas.sheetnames:
            raise LocalRagError('manifest_invalid', 'The configured worksheet sheet was not found.')
        sheet, values = formulas[sheet_name], cached[sheet_name]

        def bounded_rows(worksheet, *, values_only):
            # Some valid XLSX exporters omit <dimension>; read-only dimensions then
            # remain None. Derive them by bounded iteration instead of trusting the
            # optional XML hint or forcing an unbounded whole-sheet dimension scan.
            if (worksheet.max_row or 0) > 10000 or (worksheet.max_column or 0) > 100:
                raise LocalRagError('manifest_invalid', 'The worksheet exceeds the local row/column limit.')
            rows = []
            for row_number, row in enumerate(worksheet.iter_rows(values_only=values_only), 1):
                if row_number > 10000 or len(row) > 100:
                    raise LocalRagError('manifest_invalid', 'The worksheet exceeds the local row/column limit.')
                rows.append(row)
            return rows

        formula_rows = bounded_rows(sheet, values_only=False)
        value_rows = bounded_rows(values, values_only=True)
        if len(formula_rows) != len(value_rows):
            raise LocalRagError('manifest_invalid', 'Worksheet formula and cached-value rows do not match.')
        header_index = next((index for index, row in enumerate(formula_rows[:10])
                             if row and str(row[0].value or '').strip().casefold() == 'barangay'), None)
        if header_index is None:
            raise LocalRagError('manifest_invalid', 'The worksheet needs a Barangay header in column A within the first 10 rows.')
        headers = [str(cell.value or '').strip() for cell in formula_rows[header_index]]
        pages = []
        for index in range(header_index + 1, len(formula_rows)):
            row, cached_row = formula_rows[index], value_rows[index]
            resolved = []
            for column, cell in enumerate(row):
                value = cell.value
                if cell.data_type == 'f':
                    value = cached_row[column] if column < len(cached_row) else None
                    if value is None:
                        raise LocalRagError('manifest_invalid', f'A formula in worksheet row {index + 1} has no cached result. Recalculate and save the workbook in Excel or LibreOffice before indexing.')
                resolved.append(value)
            name = str(resolved[0] or '').strip() if resolved else ''
            if not name:
                continue
            details = []
            for column, value in enumerate(resolved):
                if value is None or str(value).strip() == '':
                    continue
                if column >= len(headers) or not headers[column]:
                    raise LocalRagError('manifest_invalid', f'A populated worksheet column has no header in row {index + 1}.')
                rendered = value.isoformat() if isinstance(value, (date, datetime)) else str(value).strip()
                details.append(f'{headers[column]}: {rendered}')
            section = f'{sheet_name} row {index + 1} — {name}'[:500]
            text = ('Provisional user-supplied worksheet record; values are not official hazard classifications. '
                    + '\n'.join(details))
            pages.append(PageText(page=None, section=section, text=text))
            if source_cells is not None:
                # Preserve spacing and line breaks: Excel Find must be able to
                # locate a quote in one actual cell, without generated headers.
                # Formula results and date/number formatting are not original
                # literal cell strings and must not masquerade as such.
                source_cells[section] = [value for column, value in enumerate(resolved)
                                         if isinstance(value, str) and value.strip()
                                         and row[column].data_type != 'f']
        if not pages:
            raise LocalRagError('manifest_invalid', 'The selected worksheet contains no barangay records.')
        return pages
    finally:
        formulas.close()
        cached.close()


def extract_document(spec: DocumentSpec, base: Path) -> tuple[list[PageText], int | None]:
    path = relative_private_file(base, spec.file)
    if path.suffix.lower() == '.xlsx':
        return extract_worksheet(path, spec.sheet_name or 'Barangays'), None
    if path.suffix.lower() not in {'.pdf', '.txt', '.md'}:
        raise LocalRagError('manifest_invalid', 'Use PDF, UTF-8 text, Markdown, or an XLSX worksheet.')
    page_count = None
    reader = None
    if path.suffix.lower() == '.pdf':
        try:
            from pypdf import PdfReader
            reader = PdfReader(path)
            if reader.is_encrypted:
                raise ValueError('Encrypted PDF')
            page_count = len(reader.pages)
        except Exception as error:
            # PDF parsers expose several format-specific exception subclasses.
            raise LocalRagError('manifest_invalid', 'A PDF could not be read; check the document and pypdf installation.') from error
    if spec.pages_file:
        pages_path = relative_private_file(base, spec.pages_file)
        try:
            raw_pages = json.loads(pages_path.read_text(encoding='utf-8'))
            if not isinstance(raw_pages, list):
                raise ValueError
            pages = [PageText.model_validate(item) for item in raw_pages]
        except (ValueError, OSError, ValidationError):
            raise LocalRagError('manifest_invalid', 'The extracted page file must contain page/text or section/text records.') from None
        if page_count is not None and any(page.page is None or page.page > page_count for page in pages):
            raise LocalRagError('manifest_invalid', 'An extracted PDF page number is missing or outside the original PDF.')
        if spec.source_type == 'worksheet' and any(page.page is not None for page in pages):
            raise LocalRagError('manifest_invalid', 'Worksheet excerpts require row/section citations, not invented PDF pages.')
    elif reader is not None:
        pages = [PageText(page=index, text=extract_pdf_page_text(page)) for index, page in enumerate(reader.pages, 1)]
    else:
        try:
            text = path.read_text(encoding='utf-8-sig')
        except (UnicodeError, OSError):
            raise LocalRagError('manifest_invalid', 'Text documents must use UTF-8.') from None
        pages = []
        section = 'Text excerpt'
        lines = []
        for line in text.splitlines():
            heading = re.match(r'^#{1,6}\s+(.+)', line)
            if heading:
                if lines:
                    pages.append(PageText(section=section, text='\n'.join(lines)))
                section, lines = heading[1][:500], []
            else:
                lines.append(line)
        if lines:
            pages.append(PageText(section=section, text='\n'.join(lines)))
    if not any(clean_text(page.text) for page in pages):
        raise LocalRagError('manifest_invalid', 'A document has no extractable text. Supply reviewed OCR page text before indexing.')
    return pages, page_count


class LocalRagStore:
    def __init__(self, manifest_path: str | Path | None = None, index_dir: str | Path | None = None,
                 *, embedding_model: str | None = None, chat_model: str | None = None,
                 ollama_url: str | None = None, transport: httpx.BaseTransport | None = None,
                 max_distance: float = 0.55):
        self.manifest_path = configured_path(manifest_path, 'SANDIG_KNOWLEDGE_MANIFEST', 'backend/data/source-downloads/manifest.json')
        self.index_dir = configured_path(index_dir, 'SANDIG_LOCAL_INDEX_DIR', 'private/index')
        self.embedding_model = embedding_model or os.getenv('SANDIG_EMBEDDING_MODEL', 'qwen3-embedding:0.6b')
        self.chat_model = chat_model or os.getenv('SANDIG_CHAT_MODEL', 'qwen2.5:3b')
        self.ollama_url = local_ollama_url(ollama_url or os.getenv('SANDIG_OLLAMA_URL', 'http://127.0.0.1:11434'))
        self.transport = transport
        self.max_distance = max_distance
        self.state_path = self.index_dir / 'state.json'

    def _client(self, timeout: float = 90) -> httpx.Client:
        return httpx.Client(base_url=self.ollama_url, timeout=httpx.Timeout(timeout, connect=3),
                            trust_env=False, transport=self.transport)

    def manifest(self) -> KnowledgeManifest:
        try:
            if not self.manifest_path.is_file():
                raise LocalRagError('manifest_missing', 'The private knowledge manifest has not been configured.')
            if self.manifest_path.stat().st_size > 1024 * 1024:
                raise ValueError
            return KnowledgeManifest.model_validate_json(self.manifest_path.read_text(encoding='utf-8'))
        except LocalRagError:
            raise
        except (OSError, ValueError, ValidationError):
            raise LocalRagError('manifest_invalid', 'The private knowledge manifest is invalid.') from None

    def fingerprint(self, manifest: KnowledgeManifest) -> str:
        records = []
        for spec in manifest.documents:
            item = spec.model_dump(mode='json')
            item['file_sha256'] = file_digest(relative_private_file(self.manifest_path.parent, spec.file))
            if spec.sha256 and spec.sha256 != item['file_sha256']:
                raise LocalRagError('manifest_invalid', 'A private document does not match its manifest checksum.')
            if spec.pages_file and Path(spec.file).suffix.lower() != '.xlsx':
                item['pages_sha256'] = file_digest(relative_private_file(self.manifest_path.parent, spec.pages_file))
            records.append(item)
        return hashlib.sha256(json.dumps(records, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def _state(self, manifest: KnowledgeManifest) -> dict:
        try:
            state = json.loads(self.state_path.read_text(encoding='utf-8'))
            if (not isinstance(state, dict) or state.get('schema_version') != 1
                    or not re.fullmatch(r'sandig-local-[a-f0-9]{32}', state.get('collection', ''))
                    or type(state.get('chunk_count')) is not int or state['chunk_count'] < 1):
                raise ValueError
        except (OSError, ValueError, TypeError):
            raise LocalRagError('index_missing', 'The private documents have not been indexed. Run the local ingestion command.') from None
        if state.get('manifest_fingerprint') != self.fingerprint(manifest) or state.get('embedding_model') != self.embedding_model:
            raise LocalRagError('index_stale', 'The documents or embedding configuration changed. Rebuild the local index.')
        return state

    def _chroma(self):
        try:
            import chromadb
            from chromadb.config import Settings
        except ImportError:
            raise LocalRagError('unavailable', 'Install backend/requirements-rag.txt to enable the local document index.') from None
        try:
            return chromadb.PersistentClient(path=str(self.index_dir / 'chroma'),
                                            settings=Settings(anonymized_telemetry=False))
        except Exception:
            raise LocalRagError('unavailable', 'The embedded document database could not be opened.') from None

    def _collection(self, state: dict):
        try:
            return self._chroma().get_collection(state['collection'], embedding_function=None)
        except LocalRagError:
            raise
        except Exception:
            raise LocalRagError('index_missing', 'The indexed document collection is missing or unreadable. Rebuild the local index.') from None

    def _embedding(self, client: httpx.Client) -> OllamaEmbedder:
        try:
            return OllamaEmbedder(client, self.embedding_model, os.getenv('SANDIG_CPU_ONLY', '').lower() == 'true', local_only=True)
        except CatalogError as error:
            raise LocalRagError('embedding_unavailable', str(error)) from None
        except (httpx.HTTPError, ValueError):
            raise LocalRagError('embedding_unavailable', 'Ollama or the configured embedding model is unavailable.') from None

    def _published_embeddings(self, chroma, embedding_key: str, wanted: set[str]) -> tuple[dict[str, list[float]], str]:
        """Reuse exact inputs only from one complete, previously published index.

        The old manifest fingerprint is intentionally not compared with the new
        manifest: adding a source or changing metadata is precisely why ingestion
        is running. Model identity, chunk configuration, records, and vectors are
        checked independently. A malformed/incomplete cache is discarded whole.
        """
        if not self.state_path.is_file():
            return {}, 'no_previous_index'
        try:
            if self.state_path.stat().st_size > 1024 * 1024:
                raise ValueError
            previous = json.loads(self.state_path.read_text(encoding='utf-8'))
            if (not isinstance(previous, dict) or previous.get('schema_version') != 1
                    or not re.fullmatch(r'sandig-local-[a-f0-9]{32}', previous.get('collection', ''))
                    or not re.fullmatch(r'[a-f0-9]{64}', previous.get('manifest_fingerprint', ''))
                    or type(previous.get('chunk_count')) is not int
                    or not 1 <= previous['chunk_count'] <= MAX_CHUNKS):
                raise ValueError
            if (previous.get('embedding_key') != embedding_key
                    or previous.get('embedding_model') != self.embedding_model
                    or previous.get('chunk_words') != CHUNK_WORDS
                    or previous.get('overlap_words') != CHUNK_OVERLAP):
                return {}, 'embedding_configuration_changed'
            documents = previous.get('documents')
            if not isinstance(documents, list) or not 1 <= len(documents) <= 50:
                raise ValueError
            expected = {}
            for source in documents:
                source_id, count = source.get('source_id'), source.get('chunk_count')
                if (not isinstance(source_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', source_id)
                        or source_id in expected or type(count) is not int or not 1 <= count <= MAX_CHUNKS):
                    raise ValueError
                expected[source_id] = count
            if sum(expected.values()) != previous['chunk_count']:
                raise ValueError
            collection = chroma.get_collection(previous['collection'], embedding_function=None)
            if collection.count() != previous['chunk_count']:
                raise ValueError
            cache = {}
            seen = set()
            dimensions = None
            offset = 0
            while offset < previous['chunk_count']:
                batch = collection.get(limit=min(256, previous['chunk_count'] - offset), offset=offset,
                                       include=['documents', 'embeddings'])
                identifiers, passages, vectors = batch.get('ids'), batch.get('documents'), batch.get('embeddings')
                if (not identifiers or passages is None or vectors is None
                        or len(identifiers) != len(passages) or len(identifiers) != len(vectors)):
                    raise ValueError
                for identifier, passage, raw_vector in zip(identifiers, passages, vectors, strict=True):
                    source_id, separator, ordinal = identifier.rpartition(':')
                    if (not separator or source_id not in expected or not ordinal.isascii() or not ordinal.isdecimal()
                            or str(int(ordinal)) != ordinal or int(ordinal) >= expected[source_id] or identifier in seen
                            or not isinstance(passage, str) or not passage.strip() or raw_vector is None):
                        raise ValueError
                    vector = list(raw_vector)
                    if (not 1 <= len(vector) <= 8192
                            or any(not isinstance(value, Real) or isinstance(value, bool) or not math.isfinite(value) for value in vector)
                            or not any(vector)):
                        raise ValueError
                    dimensions = dimensions or len(vector)
                    if len(vector) != dimensions:
                        raise ValueError
                    seen.add(identifier)
                    if passage in wanted:
                        normalized = [float(value) for value in vector]
                        if passage in cache and cache[passage] != normalized:
                            raise ValueError
                        cache[passage] = normalized
                offset += len(identifiers)
            if len(seen) != previous['chunk_count'] or collection.count() != previous['chunk_count']:
                raise ValueError
            return cache, 'matched_previous_index'
        except Exception:
            # Missing/corrupt cache is a performance miss, never permission to use
            # uncertain vectors or to disturb the currently published collection.
            return {}, 'previous_index_unusable'

    def ingest(self, *, progress_callback: Callable[[dict], None] | None = None) -> dict:
        def report_progress(stage: str, **counts: int) -> None:
            if progress_callback is not None:
                try:
                    progress_callback({'stage': stage, **counts})
                except Exception:
                    # An optional display callback must not interrupt publication.
                    pass

        report_progress('preparing')
        manifest = self.manifest()
        digest = self.fingerprint(manifest)
        extracted = []
        public_documents = []
        for spec in manifest.documents:
            pages, page_count = extract_document(spec, self.manifest_path.parent)
            chunks = page_chunks(pages)
            public_documents.append({**self._source(spec).model_dump(mode='json'), 'page_count': page_count,
                                     'chunk_count': len(chunks)})
            for ordinal, chunk in enumerate(chunks):
                extracted.append((spec, ordinal, chunk))
        if not extracted or len(extracted) > MAX_CHUNKS:
            raise LocalRagError('manifest_invalid', 'The document pack is empty or exceeds the local chunk limit.')
        self.index_dir.mkdir(parents=True, exist_ok=True)
        try:
            with FileLock(str(self.index_dir / '.ingest.lock'), timeout=0):
                with self._client() as client:
                    embedder = self._embedding(client)
                    chroma = self._chroma()
                    cached_vectors, cache_status = self._published_embeddings(
                        chroma, embedder.key, {chunk['passage'] for _, _, chunk in extracted},
                    )
                    reused_chunks = 0
                    embedded_chunks = 0
                    report_progress('indexing', processed=0, total=len(extracted),
                                    reused_chunks=0, embedded_chunks=0)
                    collection_name = 'sandig-local-' + uuid4().hex
                    collection = chroma.create_collection(collection_name, embedding_function=None,
                                                          metadata={'hnsw:space': 'cosine'})
                    temporary = None
                    try:
                        for start in range(0, len(extracted), EMBED_BATCH):
                            batch = extracted[start:start + EMBED_BATCH]
                            vectors = [cached_vectors.get(chunk['passage']) for _, _, chunk in batch]
                            missing = [index for index, vector in enumerate(vectors) if vector is None]
                            if missing:
                                new_vectors = embedder.embed([batch[index][2]['passage'] for index in missing])
                                for index, vector in zip(missing, new_vectors, strict=True):
                                    vectors[index] = vector
                            reused_chunks += len(batch) - len(missing)
                            embedded_chunks += len(missing)
                            collection.add(
                                ids=[f'{spec.source_id}:{ordinal}' for spec, ordinal, _ in batch],
                                embeddings=vectors,
                                documents=[chunk['passage'] for _, _, chunk in batch],
                                metadatas=[self._chunk_metadata(spec, chunk) for spec, _, chunk in batch],
                            )
                            report_progress('indexing', processed=start + len(batch), total=len(extracted),
                                            reused_chunks=reused_chunks, embedded_chunks=embedded_chunks)
                        if embedder.fingerprint() != embedder.key or self.fingerprint(self.manifest()) != digest:
                            raise LocalRagError('index_stale', 'Documents or embedding model changed during ingestion. No index was published.')
                        state = {'schema_version': 1, 'collection': collection_name,
                                 'manifest_fingerprint': digest, 'embedding_key': embedder.key,
                                 'embedding_model': self.embedding_model, 'chunk_count': len(extracted),
                                 'chunk_words': CHUNK_WORDS, 'overlap_words': CHUNK_OVERLAP,
                                 'reused_chunks': reused_chunks, 'embedded_chunks': embedded_chunks,
                                 'embedding_cache': cache_status,
                                 'indexed_at': datetime.now(timezone.utc).isoformat(), 'documents': public_documents}
                        temporary = self.index_dir / ('state-' + uuid4().hex + '.tmp')
                        temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
                        os.replace(temporary, self.state_path)
                    except BaseException:
                        if temporary is not None:
                            try:
                                temporary.unlink(missing_ok=True)
                            except OSError:
                                pass
                        try:
                            chroma.delete_collection(collection_name)
                        except Exception:
                            pass
                        raise
        except FileLockTimeout:
            raise LocalRagError('unavailable', 'Another local ingestion is already running.') from None
        except (httpx.HTTPError, CatalogError) as error:
            raise LocalRagError('embedding_unavailable', 'Embedding failed; the previous index was left unchanged.') from error
        except LocalRagError:
            raise
        except Exception:
            raise LocalRagError('unavailable', 'Local indexing failed; no replacement index was published.') from None
        return {'status': 'indexed', 'document_count': len(manifest.documents), 'chunk_count': len(extracted),
                'embedding_model': self.embedding_model, 'chunk_words': CHUNK_WORDS, 'overlap_words': CHUNK_OVERLAP,
                'reused_chunks': reused_chunks, 'embedded_chunks': embedded_chunks, 'embedding_cache': cache_status}

    def _source(self, spec: DocumentSpec) -> Source:
        return Source(source_id=spec.source_id, title=spec.title, publisher=spec.publisher,
                      version=spec.version, publication_date=spec.publication_date,
                      retrieval_date=spec.retrieval_date, url=spec.url,
                      jurisdiction=spec.coverage, hazards=spec.hazards,
                      verification_status=spec.verification_status, historical=spec.historical,
                      confidential=spec.confidential, source_type=spec.source_type,
                      source_note=spec.description,
                      usage_restrictions='Private local reference; not a current warning or property safety clearance.')

    def sources(self) -> list[Source]:
        manifest = self.manifest()
        counts: dict[str, int | None] = {}
        try:
            raw_state = json.loads(self.state_path.read_text(encoding='utf-8'))
            if isinstance(raw_state, dict) and isinstance(raw_state.get('documents'), list):
                counts = {
                    item['source_id']: item.get('page_count')
                    for item in raw_state['documents']
                    if isinstance(item, dict) and isinstance(item.get('source_id'), str)
                }
        except (OSError, ValueError, TypeError):
            counts = {}
        result = []
        for spec in manifest.documents:
            source = self._source(spec)
            source.page_count = counts.get(spec.source_id)
            result.append(source)
        return sorted(result, key=lambda source: source.source_id)

    @staticmethod
    def _chunk_metadata(spec: DocumentSpec, chunk: dict) -> dict:
        return {'source_id': spec.source_id, 'version': spec.version, 'title': spec.title,
                'publisher': spec.publisher, 'publication_date': spec.publication_date.isoformat() if spec.publication_date else '',
                'retrieval_date': spec.retrieval_date.isoformat() if spec.retrieval_date else '',
                'url': str(spec.url) if spec.url else '',
                'page': chunk['page'] or 0, 'section': chunk['section'] or '',
                'historical': spec.historical, 'confidential': spec.confidential,
                'source_type': spec.source_type, 'verification_status': spec.verification_status,
                'source_note': spec.description or ''}

    def search(self, question: str, limit: int = 4) -> list[dict]:
        manifest = self.manifest()
        state = self._state(manifest)
        try:
            collection = self._collection(state)
            records = []
            allowed = {spec.source_id for spec in manifest.documents}
            for offset in range(0, state['chunk_count'], 500):
                batch = collection.get(limit=min(500, state['chunk_count'] - offset), offset=offset,
                                       include=['documents', 'metadatas'])
                for identifier, passage, metadata in zip(batch['ids'], batch['documents'], batch['metadatas'], strict=True):
                    if (isinstance(identifier, str) and isinstance(metadata, dict)
                            and metadata.get('source_id') in allowed and isinstance(passage, str) and passage.strip()):
                        records.append({'id': identifier, 'passage': passage, 'metadata': metadata})
            hard, _, topic = source_query(question, manifest.documents)
            where = {'source_id': {'$in': sorted(hard)}} if hard else None
            candidate_count = min(state['chunk_count'], max(24, limit * 6))
            with self._client(35) as client:
                embedder = self._embedding(client)
                if embedder.key != state.get('embedding_key'):
                    raise LocalRagError('index_stale', 'The installed embedding model changed. Rebuild the local index.')
                # Source labels select the corpus; they should not make its cover
                # outrank an interior passage answering the substantive question.
                semantic_question = ' '.join(topic) if hard and len(topic) >= 2 else question
                vectors = embedder.embed([semantic_question])
                results = collection.query(query_embeddings=vectors,
                                           n_results=candidate_count, where=where,
                                           include=['distances'])
            distances = {identifier: distance for identifier, distance in zip(results['ids'][0], results['distances'][0], strict=True)
                         if isinstance(distance, (float, int)) and math.isfinite(distance)}
            ranked = rank_local_passages(question, records, distances, manifest.documents, limit, self.max_distance)
            matches = []
            specs = {spec.source_id: spec for spec in manifest.documents}
            worksheet_cells = {}
            for record in ranked:
                passage, metadata = record['passage'], record['metadata']
                match = {'kind': 'indexed_document', **metadata,
                         'page': metadata.get('page') or None,
                         'section': metadata.get('section') or None,
                         'publication_date': metadata.get('publication_date') or None,
                         'retrieval_date': metadata.get('retrieval_date') or None,
                         'url': metadata.get('url') or None,
                         'source_note': metadata.get('source_note') or None,
                         'passage': passage}
                spec = specs[metadata['source_id']]
                if spec.source_type == 'worksheet':
                    # A serialized row is useful search context, but a span
                    # crossing its generated headers is not a literal cell.
                    # Missing/legacy cells intentionally offer no quote fallback.
                    match['source_cells'] = []
                    if Path(spec.file).suffix.lower() == '.xlsx':
                        if spec.source_id not in worksheet_cells:
                            cells = {}
                            extract_worksheet(relative_private_file(self.manifest_path.parent, spec.file),
                                              spec.sheet_name or 'Barangays', source_cells=cells)
                            worksheet_cells[spec.source_id] = cells
                        normalized_passage = ' '.join(clean_text(passage).split())
                        match['source_cells'] = [cell for cell in worksheet_cells[spec.source_id].get(match['section'], [])
                                                 if ' '.join(clean_text(cell).split()) in normalized_passage]
                matches.append(match)
            if worksheet_cells and self.fingerprint(self.manifest()) != state['manifest_fingerprint']:
                raise LocalRagError('index_stale', 'The documents changed during retrieval. Rebuild the local index.')
            return matches
        except LocalRagError:
            raise
        except (httpx.HTTPError, CatalogError):
            raise LocalRagError('embedding_unavailable', 'The local embedding model could not process the question.') from None
        except Exception:
            raise LocalRagError('unavailable', 'The local document index could not be read. Check or rebuild it.') from None

    def status(self, *, probe_models: bool = True) -> dict:
        result = {'status': 'unavailable', 'ready': False, 'message': '', 'document_count': 0,
                  'indexed_documents': 0, 'chunk_count': 0, 'embedding_model': self.embedding_model,
                  'chat_model': self.chat_model, 'historical': False, 'confidential': False}
        try:
            manifest = self.manifest()
            result.update(document_count=len(manifest.documents),
                          historical=any(spec.historical for spec in manifest.documents),
                          confidential=any(spec.confidential for spec in manifest.documents))
            state = self._state(manifest)
            collection = self._collection(state)
            if collection.count() != state['chunk_count']:
                raise LocalRagError('index_stale', 'The index is incomplete. Rebuild it before the demonstration.')
            result.update(indexed_documents=len(state['documents']), chunk_count=state['chunk_count'])
            if probe_models:
                with self._client(5) as client:
                    embedder = self._embedding(client)
                    if embedder.key != state.get('embedding_key'):
                        raise LocalRagError('index_stale', 'The embedding model changed. Rebuild the local index.')
                    try:
                        require_local_model(client, self.chat_model)
                    except LocalModelError as error:
                        raise LocalRagError('model_unavailable', str(error)) from None
            result.update(status='ready', ready=True, message='Private documents are indexed locally; historical and provisional limits apply.')
        except LocalRagError as error:
            result.update(status=error.code, message=str(error))
        except (httpx.HTTPError, OSError, KeyError, TypeError, ValueError, RuntimeError):
            result.update(status='unavailable', message='The local index or Ollama is unavailable.')
        return result


def main(argv=None) -> int:
    load_dotenv(ROOT / '.env')
    parser = argparse.ArgumentParser(description='Index private SANDIG documents locally without PostgreSQL.')
    parser.add_argument('command', choices=['ingest', 'status'])
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--index-dir', type=Path)
    parser.add_argument('--no-model-check', action='store_true', help='For status: check stored index without contacting Ollama.')
    args = parser.parse_args(argv)

    def cli_progress(event: dict) -> None:
        if event['stage'] == 'preparing':
            print('Preparing local documents...', file=sys.stderr, flush=True)
        elif event['stage'] == 'indexing':
            print(f"Processing local index: {event['processed']}/{event['total']} chunks "
                  f"(reused: {event['reused_chunks']}, new: {event['embedded_chunks']})",
                  file=sys.stderr, flush=True)

    try:
        store = LocalRagStore(args.manifest, args.index_dir)
        result = store.ingest(progress_callback=cli_progress) if args.command == 'ingest' else store.status(probe_models=not args.no_model_check)
    except (LocalRagError, OSError, ValueError) as error:
        print(json.dumps({'status': getattr(error, 'code', 'unavailable'), 'message': str(error)}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get('status') in {'ready', 'indexed'} else 1


if __name__ == '__main__':
    raise SystemExit(main())

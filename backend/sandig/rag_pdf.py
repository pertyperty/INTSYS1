"""Layout-, table-, and typography-aware PDF text extraction for SANDIG Document RAG.

Combines pypdf's glyph-width layout extraction (`extraction_mode="layout"`) with
a coordinate/font-size `visitor_text` pass so that:
- superscripts and subscripts (footnote numbers like `population¹`, `EGIS⁴`,
  units like `m³`/`km²`, chemical formulas like `CO₂`, and ordinals like `19th`)
  are preserved accurately without breaking lines or gluing raw digits to words,
- multi-column tables are reconstructed into clean Markdown pipe tables,
- justified-prose spacing and Word-to-PDF mid-word kerning splits (`eart hquake`,
  `measu res`, `t he`) are cleaned up while keeping prose readable.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass


_SUPERSCRIPT_MAP = str.maketrans({
    '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
    '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹',
    '+': '⁺', '-': '⁻', '−': '⁻', '=': '⁼', '(': '⁽', ')': '⁾',
    'a': 'ᵃ', 'b': 'ᵇ', 'c': 'ᶜ', 'd': 'ᵈ', 'e': 'ᵉ', 'f': 'ᶠ',
    'g': 'ᵍ', 'h': 'ʰ', 'i': 'ⁱ', 'j': 'ʲ', 'k': 'ᵏ', 'l': 'ˡ',
    'm': 'ᵐ', 'n': 'ⁿ', 'o': 'ᵒ', 'p': 'ᵖ', 'r': 'ʳ', 's': 'ˢ',
    't': 'ᵗ', 'u': 'ᵘ', 'v': 'ᵛ', 'w': 'ʷ', 'x': 'ˣ', 'y': 'ʸ', 'z': 'ᶻ',
})

_SUBSCRIPT_MAP = str.maketrans({
    '0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄',
    '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉',
    '+': '₊', '-': '₋', '−': '₋', '=': '₌', '(': '₍', ')': '₎',
    'a': 'ₐ', 'e': 'ₑ', 'h': 'ₕ', 'i': 'ᵢ', 'j': 'ⱼ', 'k': 'ₖ',
    'l': 'ₗ', 'm': 'ₘ', 'n': 'ₙ', 'o': 'ₒ', 'p': 'ₚ', 'r': 'ᵣ',
    's': 'ₛ', 't': 'ₜ', 'u': 'ᵤ', 'v': 'ᵥ', 'x': 'ₓ',
})

_ORDINAL_SUFFIX = re.compile(r'^(?:st|nd|rd|th)$', re.IGNORECASE)
_COMMON_SHORT_WORDS = frozenset({
    'a', 'an', 'as', 'at', 'be', 'by', 'do', 'for', 'from', 'go', 'he', 'if', 'in',
    'is', 'it', 'me', 'my', 'no', 'of', 'on', 'or', 'so', 'to', 'up', 'us', 'we',
    'the', 'and', 'are', 'but', 'can', 'had', 'has', 'her', 'his', 'its', 'may',
    'not', 'now', 'one', 'our', 'out', 'per', 'see', 'she', 'was', 'who', 'you',
    'all', 'any', 'sa', 'ng', 'na', 'ay', 'ang', 'mga', 'po', 'ni', 'si',
})


@dataclass(frozen=True)
class _ScriptAnchor:
    left_word: str
    script_text: str
    kind: str  # 'sup' | 'sub'


def _format_script(text: str, kind: str, left_word: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ''
    if kind == 'sup' and _ORDINAL_SUFFIX.fullmatch(stripped) and left_word.isdigit():
        return stripped.lower()
    mapping = _SUPERSCRIPT_MAP if kind == 'sup' else _SUBSCRIPT_MAP
    allowed_punct = set('.,;:* ')
    if all(ord(ch) in mapping or ch in allowed_punct for ch in stripped):
        return stripped.translate(mapping)
    return f'^({stripped})' if kind == 'sup' else f'_({stripped})'


def _detect_script_anchors(page) -> list[_ScriptAnchor]:
    """Identify superscript/subscript runs and their immediate preceding token via PDF geometry."""
    spans: list[tuple[float, float, float, str]] = []

    def visitor(text: str, cm: list[float], tm: list[float], _font_dict, font_size: float) -> None:
        if not text or not text.strip():
            return
        x = cm[0] * tm[4] + cm[2] * tm[5] + cm[4]
        y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
        tm_scale = math.hypot(tm[0], tm[1]) or 1.0
        cm_scale = math.hypot(cm[0], cm[1]) or 1.0
        eff_size = max(abs(float(font_size or 10.0)) * tm_scale * cm_scale, 4.0)
        spans.append((float(x), float(y), eff_size, unicodedata.normalize('NFC', text).replace('\x00', '')))

    try:
        page.extract_text(visitor_text=visitor)
    except TypeError:
        return []

    if not spans:
        return []

    # Group spans into visual lines anchoring on larger (body) spans first so
    # raised superscripts never form a detached line above their body baseline.
    by_size_desc = sorted(spans, key=lambda item: (-round(item[2], 1), -item[1], item[0]))
    lines: list[dict] = []
    for x, y, size, text in by_size_desc:
        placed = False
        best_line = None
        best_dy = math.inf
        for line in lines:
            tol = max(2.4, 0.55 * max(size, line['base_size']))
            dy = abs(y - line['base_y'])
            if dy <= tol and dy < best_dy:
                best_dy = dy
                best_line = line
        if best_line is not None:
            best_line['spans'].append((x, y, size, text))
            placed = True
        if not placed:
            lines.append({'base_y': y, 'base_size': size, 'spans': [(x, y, size, text)]})

    anchors: list[_ScriptAnchor] = []
    for line in lines:
        ordered = sorted(line['spans'], key=lambda item: item[0])
        base_y = line['base_y']
        base_size = line['base_size']
        for idx, (x, y, size, text) in enumerate(ordered):
            if idx == 0 or size > base_size * 0.85:
                continue
            dy = y - base_y
            kind = None
            if dy >= max(1.4, 0.16 * base_size):
                kind = 'sup'
            elif dy <= -max(1.2, 0.14 * base_size):
                kind = 'sub'
            if kind is None:
                continue
            token = text.strip()
            if not token or len(token) > 12:
                continue
            prev_text = ordered[idx - 1][3].rstrip()
            match = re.search(r'([A-Za-z0-9]+)$', prev_text)
            if match:
                anchors.append(_ScriptAnchor(left_word=match.group(1), script_text=token, kind=kind))
    return anchors


def _apply_script_anchors(text: str, anchors: list[_ScriptAnchor]) -> str:
    """Replace `word   2` or `word2` artifacts with Unicode superscript/subscript markers."""
    for anchor in anchors:
        formatted = _format_script(anchor.script_text, anchor.kind, anchor.left_word)
        if not formatted:
            continue
        left_esc = re.escape(anchor.left_word)
        script_esc = re.escape(anchor.script_text)
        # Match either `word   1` (layout spacing) or `word1` (glued), once per anchor occurrence.
        pattern = re.compile(rf'(\b{left_esc})[ \t]{{0,60}}{script_esc}(?=\s|[A-Z.,;:)/]|$)')
        text, count = pattern.subn(rf'\1{formatted}', text, count=1)
        if count == 0:
            # Handle superscript pushed onto the line immediately above/below in layout mode.
            multiline_pattern = re.compile(rf'(\b{left_esc})[ \t]*\n[ \t]*{script_esc}(?=\s|[A-Z.,;:)/]|$)')
            text = multiline_pattern.sub(rf'\1{formatted}', text, count=1)
    # Also normalize common scientific/area units even if font metadata was flattened.
    text = re.sub(r'\b(km|m|cm|mm)2\b', r'\1²', text)
    text = re.sub(r'\b(km|m|cm|mm)3\b', r'\1³', text)
    text = re.sub(r'\b(km|m)\s+2(?=/|\b)', r'\1²', text)
    text = re.sub(r'\b(km|m)\s+3(?=/|\b)', r'\1³', text)
    return text


def _repair_mid_word_splits(line: str) -> str:
    """Repair Word-to-PDF split words such as `along t   he boundaries` or `measu   res`."""
    def _join(match: re.Match[str]) -> str:
        left, spaces, right = match.group(1), match.group(2), match.group(3)
        if len(spaces) < 3:
            return match.group(0)
        if left.lower() in _COMMON_SHORT_WORDS and right.lower() in _COMMON_SHORT_WORDS:
            return match.group(0)
        # Single stray letter (not 'a'/'I') or obvious split suffix
        if len(left) == 1 and left.lower() not in {'a', 'i'}:
            return left + right
        if right in {'he', 'res', 'hquake', 'nces', 'ties', 's', 'es', 'ed', 'ing', 'ly', 'tion', 'ment'}:
            return left + right
        return match.group(0)

    return re.sub(r'\b([A-Za-z]+)([ ]{3,})([a-z]+)\b', _join, line)


def _split_layout_segments(line: str, min_gap: int = 4) -> list[tuple[int, str]]:
    """Split a layout line into `(start_col, text)` segments separated by >= min_gap spaces."""
    segments: list[tuple[int, str]] = []
    for match in re.finditer(rf'(?:(?! {{{min_gap},}}).)+', line):
        raw = match.group(0)
        stripped = raw.strip()
        if not stripped:
            continue
        lead = len(raw) - len(raw.lstrip(' '))
        cleaned = re.sub(r' {2,}', ' ', stripped)
        segments.append((match.start() + lead, cleaned))
    return segments


def _cluster_layout_columns(rows: list[list[tuple[int, str]]], tolerance: int = 8) -> list[int]:
    xs = sorted(col for row in rows for col, _ in row)
    if not xs:
        return []
    clusters: list[list[int]] = [[xs[0]]]
    for x in xs[1:]:
        if x - clusters[-1][-1] <= tolerance:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    return [round(sum(group) / len(group)) for group in clusters]


def _render_layout_table(rows: list[list[tuple[int, str]]]) -> list[str]:
    col_positions = _cluster_layout_columns(rows, tolerance=10)
    if len(col_positions) < 2 or len(col_positions) > 10:
        return [' | '.join(text for _, text in row) for row in rows]

    grid: list[list[str]] = []
    for row in rows:
        slots = [''] * len(col_positions)
        for col_x, text in row:
            idx = min(range(len(col_positions)), key=lambda i: abs(col_positions[i] - col_x))
            escaped = text.replace('|', r'\|')
            slots[idx] = (slots[idx] + ' ' + escaped).strip() if slots[idx] else escaped

        populated = [i for i, val in enumerate(slots) if val]
        # Merge single-cell wrapped continuation into previous row ONLY when it looks like
        # a true continuation (lowercase start, parenthetical, or previous cell ended with comma/hyphen).
        if (
            grid
            and len(populated) == 1
            and len([v for v in grid[-1] if v]) >= 2
        ):
            idx = populated[0]
            prev_cell = grid[-1][idx]
            cur_cell = slots[idx]
            is_continuation = bool(prev_cell) and (
                cur_cell[0].islower()
                or cur_cell.startswith('(')
                or prev_cell.endswith((',', '-', '–', '/', 'of', 'the', 'and', 'for', 'to', 'in'))
            )
            if is_continuation and not re.match(r'^(?:\d+[.)]|[A-Z]\.|Total\b|Source\b)', cur_cell, re.IGNORECASE):
                grid[-1][idx] = (prev_cell + ' ' + cur_cell).strip()
                continue
        grid.append(slots)

    active = [c for c in range(len(col_positions)) if any(r[c] for r in grid)]
    if len(active) < 2:
        return [' '.join(v for v in r if v) for r in grid]
    grid = [[r[c] for c in active] for r in grid]

    # If the first two rows look like a two-line wrapped column header (row 0 has no digits and row 1 has no digits or leading row index),
    # merge row 1 into row 0 so the Markdown header is complete (e.g. "Land Area (est. in hectare)").
    if (
        len(grid) >= 3
        and not any(re.search(r'\d', cell) for cell in grid[1])
        and not re.match(r'^\d+[.)]', grid[1][0])
        and not re.match(r'^\d+[.)]', grid[0][0])
    ):
        grid[0] = [((a + ' ' + b).strip() if (a and b) else (a or b)) for a, b in zip(grid[0], grid[1], strict=True)]
        grid.pop(1)

    header = grid[0]
    out = [
        '| ' + ' | '.join(header) + ' |',
        '| ' + ' | '.join('---' for _ in header) + ' |',
    ]
    for row in grid[1:]:
        out.append('| ' + ' | '.join(row) + ' |')
    return out


def _is_table_candidate(line: str, segments: list[tuple[int, str]]) -> bool:
    if len(segments) < 2:
        return False
    stripped = line.strip()
    if re.match(r'^(?:Table|Figure|Chapter|Source|Note)\b', stripped, re.IGNORECASE):
        return False
    # Ignore justified prose lines that only happened to have one large mid-word kerning gap.
    if len(segments) == 2:
        first, second = segments[0][1], segments[1][1]
        # Two long lowercase prose clauses separated by a gap are usually justified prose, not a table.
        if len(first) > 45 and len(second) > 25 and not re.search(r'\d', first + second):
            return False
    return True


def normalize_pdf_text(text: str) -> str:
    """Clean standalone PDF text without coordinate metadata."""
    normalized = unicodedata.normalize('NFC', text).replace('\x00', '')
    lines = [re.sub(r'[ \t]{2,}', ' ', line.rstrip()) for line in normalized.splitlines()]
    return '\n'.join(lines).strip()


def extract_pdf_page_text(page) -> str:
    """Extract structured, table- and script-aware text from a pypdf PageObject."""
    anchors = _detect_script_anchors(page)
    try:
        layout_text = page.extract_text(extraction_mode='layout') or ''
    except TypeError:
        return normalize_pdf_text(page.extract_text() or '')

    if not layout_text.strip():
        return normalize_pdf_text(page.extract_text() or '')

    text = unicodedata.normalize('NFC', layout_text).replace('\x00', '')
    text = _apply_script_anchors(text, anchors)

    raw_lines = [line.rstrip() for line in text.splitlines()]
    # Repair Word-to-PDF broken mid-word spaces BEFORE segmenting columns so broken words don't look like tables.
    repaired_lines = [_repair_mid_word_splits(line) for line in raw_lines]

    parsed: list[tuple[str, list[tuple[int, str]]]] = [
        (line, _split_layout_segments(line, min_gap=5) if line.strip() else [])
        for line in repaired_lines
    ]

    output: list[str] = []
    idx = 0
    total = len(parsed)
    while idx < total:
        line, segments = parsed[idx]
        if not segments:
            if output and output[-1] != '':
                output.append('')
            idx += 1
            continue

        if _is_table_candidate(line, segments):
            # Look ahead to confirm at least one more multi-column row nearby (allowing 1 blank or wrapped line).
            table_rows: list[list[tuple[int, str]]] = [segments]
            scan = idx + 1
            multi_count = 1
            while scan < total:
                next_line, next_segs = parsed[scan]
                if not next_segs:
                    # Allow a single blank line inside a table only if followed immediately by another table row
                    if scan + 1 < total and _is_table_candidate(parsed[scan + 1][0], parsed[scan + 1][1]):
                        scan += 1
                        continue
                    break
                if _is_table_candidate(next_line, next_segs):
                    table_rows.append(next_segs)
                    multi_count += 1
                    scan += 1
                elif (
                    len(next_segs) == 1
                    and len(next_segs[0][1]) <= 45
                    and not re.match(r'^(?:Source|Note|Table|Figure|Chapter|\d+\.\s+[A-Z][a-z]+ )', next_segs[0][1])
                    and scan + 1 < total
                    and _is_table_candidate(parsed[scan + 1][0], parsed[scan + 1][1])
                ):
                    table_rows.append(next_segs)
                    scan += 1
                else:
                    break

            if multi_count >= 2:
                if output and output[-1] != '':
                    output.append('')
                output.extend(_render_layout_table(table_rows))
                output.append('')
                idx = scan
                continue

        # Regular prose / heading line: collapse internal justified spacing cleanly.
        prose = re.sub(r' {2,}', ' ', line.strip())
        output.append(prose)
        idx += 1

    # Collapse consecutive blank lines
    collapsed: list[str] = []
    for item in output:
        if item == '' and (not collapsed or collapsed[-1] == ''):
            continue
        collapsed.append(item)
    return '\n'.join(collapsed).strip()


def extract_pdf_pages(reader) -> list[dict]:
    """Extract all pages from a pypdf PdfReader as [{'page': int, 'text': str}, ...]."""
    return [
        {'page': index, 'text': extract_pdf_page_text(page)}
        for index, page in enumerate(reader.pages, 1)
    ]

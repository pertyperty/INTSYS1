from pathlib import Path

from pypdf import PdfReader

from sandig.rag_local import PageText, page_chunks
from sandig.rag_pdf import extract_pdf_page_text


class _SyntheticPage:
    def __init__(self, layout_text: str, spans: list[tuple[float, float, float, str]]):
        self._layout_text = layout_text
        self._spans = spans

    def extract_text(self, *, extraction_mode=None, visitor_text=None):
        if visitor_text is not None:
            for x, y, size, text in self._spans:
                visitor_text(text, [1, 0, 0, 1, 0, 0], [1, 0, 0, 1, x, y], None, size)
            return ''
        return self._layout_text


def test_extract_pdf_page_handles_superscripts_subscripts_and_ordinals():
    page = _SyntheticPage(
        layout_text=(
            'Baguio population   1 had 8,600 m   3/day and CO   2 emissions in the 20   th century.\n'
            'Area is 57.7 km2 with H   2O testing.\n'
        ),
        spans=[
            (50, 700, 11.0, 'Baguio population'),
            (180, 704.0, 7.0, '1'),
            (190, 700, 11.0, ' had 8,600 m'),
            (270, 704.0, 7.0, '3'),
            (278, 700, 11.0, '/day and CO'),
            (350, 697.0, 7.0, '2'),
            (358, 700, 11.0, ' emissions in the 20'),
            (460, 704.0, 7.0, 'th'),
            (472, 700, 11.0, ' century.'),
            (50, 680, 11.0, 'Area is 57.7 km2 with H'),
            (200, 677.0, 7.0, '2'),
            (208, 680, 11.0, 'O testing.'),
        ],
    )
    extracted = extract_pdf_page_text(page)
    assert 'population¹' in extracted
    assert '8,600 m³/day' in extracted
    assert 'CO₂' in extracted
    assert '20th century' in extracted
    assert '57.7 km²' in extracted
    assert 'H₂O testing.' in extracted


def test_extract_pdf_page_builds_markdown_table_and_repairs_kerning():
    page = _SyntheticPage(
        layout_text=(
            'The city has mitigating measu     res along t     he boundaries.\n\n'
            'Table 1. Sample Hazard Table\n'
            '     Barangay              Population          Landslide\n'
            '     Irisan                36,562              Moderate\n'
            '     Camp 7                13,875              Low\n'
        ),
        spans=[],
    )
    extracted = extract_pdf_page_text(page)
    assert 'mitigating measures along the boundaries.' in extracted
    assert '| Barangay | Population | Landslide |' in extracted
    assert '| --- | --- | --- |' in extracted
    assert '| Irisan | 36,562 | Moderate |' in extracted
    assert '| Camp 7 | 13,875 | Low |' in extracted


def test_page_chunks_preserves_table_newlines_and_overlap():
    text = (
        'Intro paragraph.\n'
        '| Barangay | Population |\n'
        '| --- | --- |\n'
        '| Irisan | 36,562 |\n'
        '| Camp 7 | 13,875 |'
    )
    chunks = page_chunks([PageText(page=1, text=text)], words=50, overlap=10)
    assert len(chunks) == 1
    assert '| Barangay | Population |\n| --- | --- |\n| Irisan | 36,562 |' in chunks[0]['passage']


def test_real_baguio_pdfs_preserve_tables_and_superscripts():
    base = Path(__file__).resolve().parents[1] / 'data' / 'source-downloads'
    ldrrm = PdfReader(base / 'ldrrm-plan-2023-2025.pdf')
    p11 = extract_pdf_page_text(ldrrm.pages[10])
    assert 'institutional population¹' in p11
    assert '| 1. Irisan | 36,562 | 10.0% |' in p11

    p29 = extract_pdf_page_text(ldrrm.pages[28])
    assert 'EGIS⁴' in p29
    assert '8,600 m³/day' in p29

    eq = PdfReader(base / 'earthquake-contingency-2025-11.pdf')
    eq_p11 = extract_pdf_page_text(eq.pages[10])
    assert 'along the boundaries' in eq_p11
    assert 'mitigating measures' in eq_p11
    assert '| --- |' in eq_p11

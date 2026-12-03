"""Literal worksheet quote context; all source content is synthetic."""

import json
from datetime import date
from types import SimpleNamespace

import openpyxl
import pytest

from sandig import rag_local
from sandig.llm_rag_api import Citation
from sandig.rag_local import LocalRagError, LocalRagStore, extract_worksheet, page_chunks


@pytest.fixture
def worksheet_search(tmp_path, monkeypatch):
    path = tmp_path / 'worksheet.xlsx'
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Barangays'
    sheet.append(['Barangay', 'Flood', 'Notes', 'Count', 'Recorded'])
    note = ('Needs validation means  more evidence is required.\n'
            'It does not establish safety or a Low hazard rating.')
    sheet.append(['North Hill', 'Needs validation', note, 2, date(2025, 1, 1)])
    sheet.append(['South Lake', 'High (supplied; unverified)', 'A different literal note.'])
    workbook.create_sheet('Original Supplied').append(['RAW_TAB_MUST_NOT_BE_QUOTED'])
    workbook.save(path)
    manifest = {'documents': [{
        'source_id': 'synthetic-worksheet', 'file': path.name, 'sheet_name': 'Barangays',
        'title': 'Synthetic provisional worksheet', 'publisher': 'Test fixture', 'version': 'v1',
    }]}
    manifest_path = tmp_path / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest))
    store = LocalRagStore(manifest_path, tmp_path / 'index')
    spec = store.manifest().documents[0]
    records = [{'id': f'row-{index}', 'passage': chunk['passage'],
                'metadata': {**spec.model_dump(mode='json'), 'page': 0, 'section': chunk['section']}}
               for index, chunk in enumerate(page_chunks(extract_worksheet(path)))]
    store.index_dir.mkdir()
    store.state_path.write_text(json.dumps({
        'schema_version': 1, 'collection': 'sandig-local-' + 'a' * 32,
        'chunk_count': len(records), 'manifest_fingerprint': store.fingerprint(store.manifest()),
        'embedding_model': store.embedding_model, 'embedding_key': 'synthetic-embedding',
    }))

    class Collection:
        def get(self, *, limit, offset, include):
            batch = records[offset:offset + limit]
            return {'ids': [item['id'] for item in batch],
                    'documents': [item['passage'] for item in batch],
                    'metadatas': [item['metadata'] for item in batch]}

        def query(self, **kwargs):
            return {'ids': [[item['id'] for item in records]], 'distances': [[0.1] * len(records)]}

    monkeypatch.setattr(store, '_collection', lambda state: Collection())
    monkeypatch.setattr(store, '_embedding', lambda client: SimpleNamespace(
        key='synthetic-embedding', embed=lambda texts: [[1.0, 0.0]]))
    # Ranking has its own synthetic tests. Keep both retrieved rows here to
    # exercise row matching and per-source read reuse deterministically.
    monkeypatch.setattr(rag_local, 'rank_local_passages', lambda question, rows, *args: rows)
    return store, path, note, records


def test_cell_collector_preserves_raw_strings_without_changing_index_text(worksheet_search):
    _, path, note, _ = worksheet_search
    original = extract_worksheet(path)
    cells = {}
    collected = extract_worksheet(path, source_cells=cells)
    assert [page.model_dump() for page in original] == [page.model_dump() for page in collected]
    assert cells['Barangays row 2 — North Hill'] == ['North Hill', 'Needs validation', note]
    assert cells['Barangays row 3 — South Lake'] == [
        'South Lake', 'High (supplied; unverified)', 'A different literal note.']


def test_search_attaches_only_real_row_cells_and_keeps_them_private(worksheet_search, monkeypatch):
    store, _, note, _ = worksheet_search
    reader, calls = rag_local.extract_worksheet, []

    def track_read(*args, **kwargs):
        calls.append(args[0])
        return reader(*args, **kwargs)

    monkeypatch.setattr(rag_local, 'extract_worksheet', track_read)
    matches = store.search('What does Needs validation mean in the worksheet?')
    assert len(calls) == 1
    assert matches[0]['source_cells'] == ['North Hill', 'Needs validation', note]
    assert matches[1]['source_cells'][0] == 'South Lake'
    assert note not in matches[1]['source_cells']
    assert '  ' in matches[0]['source_cells'][2] and '\n' in matches[0]['source_cells'][2]
    assert all(' '.join(cell.split()) in match['passage']
               for match in matches for cell in match['source_cells'])
    public = Citation.model_validate(matches[0]).model_dump()
    assert 'source_cells' not in public
    assert public['section'] == 'Barangays row 2 — North Hill'
    assert 'RAW_TAB_MUST_NOT_BE_QUOTED' not in json.dumps(matches)


def test_search_excludes_cells_cut_by_the_indexed_chunk(worksheet_search):
    store, _, note, records = worksheet_search
    records[0]['passage'] = records[0]['passage'].split('Notes:')[0] + 'Notes: Needs validation means'
    match = store.search('Needs validation worksheet')[0]
    assert note not in match['source_cells']
    assert match['source_cells'] == ['North Hill', 'Needs validation']


def test_unknown_row_section_does_not_fall_back_to_serialized_values(worksheet_search):
    store, _, _, records = worksheet_search
    records[0]['metadata']['section'] = 'Barangays row 99 — North Hill'
    assert store.search('Needs validation worksheet')[0]['source_cells'] == []


def test_worksheet_edit_is_rejected_before_retrieval(worksheet_search):
    store, path, _, _ = worksheet_search
    workbook = openpyxl.load_workbook(path)
    workbook['Barangays']['B2'] = 'Changed after indexing'
    workbook.save(path)
    with pytest.raises(LocalRagError) as error:
        store.search('Needs validation worksheet')
    assert error.value.code == 'index_stale'


def test_worksheet_edit_during_cell_read_cannot_mix_fresh_cells_and_old_index(worksheet_search, monkeypatch):
    store, path, _, _ = worksheet_search
    reader = rag_local.extract_worksheet

    def mutate_after_read(*args, **kwargs):
        result = reader(*args, **kwargs)
        workbook = openpyxl.load_workbook(path)
        workbook['Barangays']['C2'] = 'Changed during retrieval'
        workbook.save(path)
        return result

    monkeypatch.setattr(rag_local, 'extract_worksheet', mutate_after_read)
    with pytest.raises(LocalRagError) as error:
        store.search('Needs validation worksheet')
    assert error.value.code == 'index_stale'

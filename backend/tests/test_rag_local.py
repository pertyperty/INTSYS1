import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from sandig.llm_rag_external import ExternalInformation
from sandig.llm_rag_api import ChatRequest, create_app
from sandig.llm_rag_chat import DEFAULT_SYSTEM_PROMPT, RagChatEngine
from sandig.rag_local import LocalRagError, LocalRagStore, PageText, extract_worksheet, page_chunks, relative_private_file


AUTH = {'Authorization': 'Bearer synthetic-test-token'}
SYNTHETIC_TEXT = 'Synthetic flood planning exercise: use the practice meeting point. SYNTHETIC_PRIVATE_TOKEN.'


class FakeOllama:
    def __init__(self):
        self.calls = []
        self.digest = 'a' * 64
        self.remote_tags = {}
        self.show_overrides = {}
        self.chat_reply = None
        self.chat_status = 200

    def __call__(self, request):
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.url.path, body))
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [
                {'name': 'qwen3-embedding:0.6b', 'digest': self.digest, **self.remote_tags.get('qwen3-embedding:0.6b', {})},
                {'name': 'qwen2.5:3b', 'digest': 'b' * 64, 'size': 100, **self.remote_tags.get('qwen2.5:3b', {})},
            ]})
        if request.url.path == '/api/show':
            return httpx.Response(200, json=self.show_overrides.get(body['model'], {'model_info': {'general.architecture': 'qwen2'}}))
        if request.url.path == '/api/embed':
            vectors = []
            for text in body['input']:
                lowered = text.lower()
                vectors.append([1.0, 0.0, 0.0] if 'flood' in lowered else
                               [0.0, 1.0, 0.0] if 'earthquake' in lowered else [0.0, 0.0, 1.0])
            return httpx.Response(200, json={'embeddings': vectors})
        if request.url.path == '/api/chat':
            if self.chat_reply is not None:
                return httpx.Response(self.chat_status, json=self.chat_reply)
            if body.get('format'):
                content = json.dumps({'quote_ids': [1]})
            else:
                content = 'The historical flood planning exercise uses a practice meeting point [1].'
            return httpx.Response(self.chat_status, json={'done': True, 'message': {'content': content}})
        raise AssertionError('Unexpected Ollama endpoint')


@pytest.fixture
def private_store(tmp_path):
    # Deliberately invented pages; no real document excerpts belong in tests.
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    writer.add_blank_page(width=300, height=300)
    writer.write(tmp_path / 'synthetic.pdf')
    (tmp_path / 'pages.json').write_text(json.dumps([
        {'page': 1, 'text': SYNTHETIC_TEXT},
        {'page': 2, 'text': 'Synthetic earthquake planning exercise: the practice binder is blue.'},
    ]))
    manifest = {'schema_version': 1, 'documents': [{
        'source_id': 'synthetic-plan', 'file': 'synthetic.pdf', 'pages_file': 'pages.json',
        'title': 'Synthetic planning fixture', 'publisher': 'Test fixture', 'version': 'v1',
        'historical': True, 'confidential': True, 'hazards': ['flood', 'earthquake'],
    }]}
    manifest_path = tmp_path / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest))
    ollama = FakeOllama()
    transport = httpx.MockTransport(ollama)
    store = LocalRagStore(manifest_path, tmp_path / 'index', transport=transport,
                          embedding_model='qwen3-embedding:0.6b', chat_model='qwen2.5:3b')
    result = store.ingest()
    assert result['chunk_count'] == 2
    ollama.calls.clear()
    return store, ollama, transport


def app_client(private_store, *, external=None):
    store, ollama, transport = private_store
    engine = RagChatEngine(chat_model='qwen2.5:3b', transport=transport)
    providers = external or ExternalInformation(weather_enabled=False, usgs_enabled=False)
    return TestClient(create_app('synthetic-test-token', '', providers, rag_chat=engine, local_rag=store))


def test_page_chunk_overlap_preserves_page_boundaries_and_worksheet_rows():
    page = PageText(page=7, text=' '.join(f'word{index}' for index in range(500)))
    row = PageText(section='Sheet A, row 42', text='Synthetic provisional worksheet estimate.')
    chunks = page_chunks([page, row])
    assert [chunk['page'] for chunk in chunks] == [7, 7, None]
    assert len(chunks[0]['passage'].split()) == 320
    assert chunks[0]['passage'].split()[-60:] == chunks[1]['passage'].split()[:60]
    assert chunks[2]['section'] == 'Sheet A, row 42'
    assert 'Synthetic' not in chunks[1]['passage']


@pytest.mark.parametrize('value', ['../outside.txt', '/tmp/outside.txt', 'nested/../../outside.txt', '..\\outside.txt'])
def test_manifest_rejects_path_traversal(tmp_path, value):
    with pytest.raises(LocalRagError, match='inside|leaves'):
        relative_private_file(tmp_path, value)


def test_manifest_rejects_symlink_escape(tmp_path):
    outside = tmp_path.parent / 'outside-synthetic.txt'
    outside.write_text('Synthetic data')
    (tmp_path / 'link.txt').symlink_to(outside)
    with pytest.raises(LocalRagError, match='leaves'):
        relative_private_file(tmp_path, 'link.txt')


def test_real_embedded_chroma_retrieval_status_and_model_fingerprint(private_store):
    store, ollama, _ = private_store
    matches = store.search('What does the flood plan say?')
    assert len(matches) == 1
    assert matches[0]['page'] == 1
    assert matches[0]['passage'] == SYNTHETIC_TEXT
    assert matches[0]['confidential'] and matches[0]['historical']
    assert store.status()['ready']
    ollama.digest = 'c' * 64
    with pytest.raises(LocalRagError, match='changed'):
        store.search('Flood plan')
    assert store.status()['status'] == 'index_stale'


def test_lexical_retrieval_rescues_a_non_nearest_vector_match(private_store):
    store, _, _ = private_store
    # The synthetic embedder maps this query to a third vector, orthogonal to
    # both indexed pages. Exact topical terms must still recover the right page.
    matches = store.search('Which plan uses a practice meeting point?')
    assert matches[0]['page'] == 1 and matches[0]['passage'] == SYNTHETIC_TEXT


def test_public_source_url_and_verified_retrieval_date_survive_indexing(private_store):
    store, _, _ = private_store
    manifest = json.loads(store.manifest_path.read_text())
    manifest['documents'][0].update(url='https://example.gov/synthetic-plan.pdf', retrieval_date='2026-12-02', confidential=False)
    store.manifest_path.write_text(json.dumps(manifest))
    indexed = store.ingest()
    assert indexed['embedded_chunks'] == 0 and indexed['reused_chunks'] == 2
    source = store.sources()[0]
    match = store.search('Flood planning exercise')[0]
    assert source.url == match['url'] == 'https://example.gov/synthetic-plan.pdf'
    assert source.retrieval_date.isoformat() == match['retrieval_date'] == '2026-12-02'
    assert not match['confidential']


def test_default_knowledge_manifest_is_under_backend_source_downloads(monkeypatch):
    from sandig.rag_local import ROOT
    monkeypatch.delenv('SANDIG_KNOWLEDGE_MANIFEST', raising=False)
    assert LocalRagStore().manifest_path == ROOT / 'backend/data/source-downloads/manifest.json'


def test_missing_chroma_collection_reports_unavailable_instead_of_crashing(private_store):
    store, _, _ = private_store
    state = json.loads(store.state_path.read_text())
    store._chroma().delete_collection(state['collection'])
    assert store.status()['status'] == 'index_missing'
    with app_client(private_store) as client:
        body = client.post('/api/v1/chat', headers=AUTH, json={'message': 'Flood preparedness'}).json()
    assert body['evidence_status'] == 'insufficient_evidence' and 'not ready' in body['answer']


@pytest.mark.parametrize('path', ['/api/v1/chat', '/api/v1/chat/stream'])
def test_default_rag_retrieves_vectors_generates_and_cites_real_pdf_page(private_store, path):
    _, ollama, _ = private_store
    assert ChatRequest(message='Flood preparedness').answer_mode == 'rag'
    with app_client(private_store) as client:
        response = client.post(path, headers=AUTH, json={'message': 'What does the flood plan say?'})
    assert response.status_code == 200
    if path.endswith('/stream'):
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [item['type'] for item in events] == ['meta', 'token', 'done']
        body = events[0] | {'answer': events[-1]['answer']}
    else:
        body = response.json()
    assert '/api/embed' in [path for path, _ in ollama.calls]
    sent = next(body for path, body in ollama.calls if path == '/api/chat')
    assert sent['model'] == 'qwen2.5:3b'
    assert sent['options']['num_ctx'] >= 8192
    assert 'PDF page 1' in sent['messages'][1]['content']
    assert SYNTHETIC_TEXT in sent['messages'][1]['content']
    assert 'hypothetical' in sent['messages'][0]['content']
    assert body['model'] == 'qwen2.5:3b'
    assert body['citations'][0]['page'] == 1
    assert body['citations'][0]['source_id'] == 'synthetic-plan'
    assert body['evidence_status'] == 'partially_supported'
    assert '[1]' in body['answer'] and 'historical' in body['answer'].lower()
    assert body['source_quotes'] and body['source_quotes'][0]['citation'] == 1
    assert body['source_quotes'][0]['text'] in body['citations'][0]['passage']
    assert body['source_quotes'][0]['search_text'] in body['source_quotes'][0]['text']


@pytest.mark.parametrize('allow_web_search,auto_web_search', [(False, False), (True, False), (False, True)])
def test_rag_web_toggle_keeps_local_quotes_and_never_sends_private_passages(private_store, allow_web_search, auto_web_search):
    searches = []
    def wiki(request):
        searches.append(request.url.params['srsearch'])
        return httpx.Response(200, json={'query': {'search': [{'title': 'Synthetic reference', 'snippet': 'UNVERIFIED_WEB_SNIPPET'}]}})
    providers = ExternalInformation(weather_enabled=False, brave_key='', transport=httpx.MockTransport(wiki))
    question = 'What does the flood plan say?'
    with app_client(private_store, external=providers) as client:
        result = client.post('/api/v1/chat', headers=AUTH, json={
            'message': question, 'answer_mode': 'rag', 'allow_web_search': allow_web_search,
            'auto_web_search': auto_web_search,
        }).json()
    enabled = allow_web_search or auto_web_search
    assert searches == ([f'{question} Baguio City Philippines'] if enabled else [])
    assert all('SYNTHETIC_PRIVATE_TOKEN' not in search for search in searches)
    assert result['web_search_used'] is enabled
    assert result['evidence_status'] == 'partially_supported'
    assert [cite['kind'] for cite in result['citations']] == (['indexed_document', 'web_search'] if enabled else ['indexed_document'])
    assert result['source_quotes'] and result['source_quotes'][0]['text'] in SYNTHETIC_TEXT
    sent = next(body for path, body in private_store[1].calls if path == '/api/chat')
    assert SYNTHETIC_TEXT in json.dumps(sent)
    assert 'UNVERIFIED_WEB_SNIPPET' not in json.dumps(sent)


@pytest.mark.parametrize('endpoint', ['/api/v1/chat', '/api/v1/chat/stream'])
@pytest.mark.parametrize('metadata_location', ['tags', 'show'])
def test_private_chat_rejects_remote_model_alias_without_posting_passages(private_store, endpoint, metadata_location):
    _, ollama, _ = private_store
    remote = {'remote_model': 'synthetic-cloud-model', 'remote_host': 'https://ollama.com'}
    if metadata_location == 'tags':
        ollama.remote_tags['qwen2.5:3b'] = remote
    else:
        ollama.show_overrides['qwen2.5:3b'] = {'model_info': {}, **remote}
    with app_client(private_store) as client:
        response = client.post(endpoint, headers=AUTH, json={
            'message': 'What does the flood plan say?', 'model': 'qwen2.5:3b',
        })
    body = json.loads(response.text.splitlines()[0]) if endpoint.endswith('/stream') else response.json()
    assert body['evidence_status'] == 'insufficient_evidence' and body['model'] is None
    assert not any(path == '/api/chat' for path, _ in ollama.calls)
    assert all(SYNTHETIC_TEXT not in json.dumps(payload) for _, payload in ollama.calls)
    assert 'Cloud or remote-backed' in response.text


@pytest.mark.parametrize('metadata_location', ['tags', 'show'])
def test_private_embeddings_reject_remote_alias_and_preserve_published_index(private_store, metadata_location):
    store, ollama, _ = private_store
    previous = store.state_path.read_bytes()
    add_synthetic_source(store)
    remote = {'remote_host': 'https://ollama.com', 'remote_model': 'synthetic-embedding'}
    if metadata_location == 'tags':
        ollama.remote_tags[store.embedding_model] = remote
    else:
        ollama.show_overrides[store.embedding_model] = {'model_info': {}, **remote}
    with pytest.raises(LocalRagError, match='Cloud or remote-backed'):
        store.ingest()
    assert store.state_path.read_bytes() == previous
    assert not any(path == '/api/embed' for path, _ in ollama.calls)
    assert all(SYNTHETIC_TEXT not in json.dumps(payload) for _, payload in ollama.calls)


def test_knowledge_status_reports_remote_answer_model_unavailable(private_store):
    store, ollama, _ = private_store
    ollama.show_overrides[store.chat_model] = {'remote_model': 'synthetic-cloud', 'model_info': {}}
    status = store.status()
    assert status['status'] == 'model_unavailable' and not status['ready']
    assert 'remote-backed' in status['message']


def test_no_evidence_and_index_outage_abstain_without_generation(private_store):
    store, ollama, _ = private_store
    with app_client(private_store) as client:
        unsupported = client.post('/api/v1/chat', headers=AUTH, json={'message': 'What do the documents say about volcanoes?'}).json()
        assert unsupported['evidence_status'] == 'insufficient_evidence'
        assert not any(path == '/api/chat' for path, _ in ollama.calls)
        store.state_path.unlink()
        unavailable = client.post('/api/v1/chat', headers=AUTH, json={'message': 'Flood preparedness'}).json()
        assert 'not ready' in unavailable['answer']
        assert unavailable['model'] is None and not unavailable['citations']


@pytest.mark.parametrize('reply,status', [
    ({'done': True, 'message': {'content': 'Uncited model prose.'}}, 200),
    ({'done': False, 'message': {'content': 'Partial answer [1]'}}, 200),
    ({'done': True, 'done_reason': 'length', 'message': {'content': 'Cut off [1]'}}, 200),
    ({'done': True, 'message': {'content': 'Wrong citation [9]'}}, 200),
    ({'error': 'missing model'}, 503),
])
def test_failed_or_unsupported_generation_never_substitutes_raw_excerpts(private_store, reply, status):
    private_store[1].chat_reply, private_store[1].chat_status = reply, status
    with app_client(private_store) as client:
        body = client.post('/api/v1/chat', headers=AUTH, json={'message': 'What does the flood plan say?'}).json()
    assert body['evidence_status'] == 'insufficient_evidence' and body['model'] is None
    assert 'SYNTHETIC_PRIVATE_TOKEN' not in body['answer']
    assert body['response_type'] == 'refusal' and not body['source_quotes']


@pytest.mark.parametrize('question', ['Is my house in Irisan safe from landslides?', 'Latest typhoon warning in Baguio'])
def test_current_conditions_do_not_use_historical_index(private_store, question):
    with app_client(private_store) as client:
        body = client.post('/api/v1/chat', headers=AUTH, json={'message': question, 'allow_web_search': True}).json()
    assert body['response_type'] == 'hazard_assessment'
    assert body['evidence_status'] == 'insufficient_evidence'
    assert not body['web_search_used'] and not body['citations']
    assert private_store[1].calls == []


def test_worksheet_metadata_and_row_locator_remain_provisional(private_store):
    store, _, _ = private_store
    folder = store.manifest_path.parent
    (folder / 'worksheet.md').write_text('# Synthetic worksheet\nSynthetic flood estimate.')
    (folder / 'worksheet.json').write_text(json.dumps([{'page': None, 'section': 'Barangays row 42 / Synthetic Place', 'text': 'Synthetic flood estimate; user-supplied and unverified.'}]))
    manifest = json.loads(store.manifest_path.read_text())
    manifest['documents'] = [{'source_id': 'synthetic-worksheet', 'file': 'worksheet.md', 'pages_file': 'worksheet.json',
                              'title': 'Synthetic provisional worksheet', 'publisher': 'Test fixture', 'version': 'v1',
                              'source_type': 'worksheet', 'verification_status': 'unverified', 'reviewed': False}]
    store.manifest_path.write_text(json.dumps(manifest))
    store.ingest()
    with app_client(private_store) as client:
        body = client.post('/api/v1/chat', headers=AUTH, json={'message': 'What does the flood worksheet say?'}).json()
        sources = client.get('/api/v1/sources', headers=AUTH).json()['items']
        status = client.get('/api/v1/knowledge/status', headers=AUTH).json()
        assert client.get('/api/v1/knowledge/status').status_code == 401
    assert body['citations'][0]['page'] is None
    assert 'row 42' in body['citations'][0]['section']
    assert body['citations'][0]['verification_status'] == 'unverified'
    # A Markdown/JSON export preserves catalog provenance, but cannot prove
    # that a quotation is a literal cell in the original editable workbook.
    assert body['response_type'] == 'refusal'
    assert body['evidence_status'] == 'insufficient_evidence'
    assert body['source_quotes'] == []
    assert sources[0]['source_type'] == 'worksheet' and sources[0]['page_count'] is None
    assert status['ready'] and 'passage' not in json.dumps(status)
    assert str(folder) not in json.dumps(sources) + json.dumps(status)


def test_editable_xlsx_indexes_only_selected_rows_and_detects_edits(private_store):
    import openpyxl
    store, _, _ = private_store
    folder = store.manifest_path.parent
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Barangays'
    sheet.append(['Synthetic worksheet instructions'])
    sheet.append(['Barangay', 'Flood', 'Status', 'Confidence', 'Source/page', 'Notes'])
    sheet.append(['Synthetic Place', 'High (supplied; unverified)', 'Provisional estimate', 'Low', 'Synthetic document p. 4', 'Not a safety clearance'])
    raw = workbook.create_sheet('Original Supplied')
    raw.append(['RAW_TAB_MUST_NOT_BE_INDEXED'])
    workbook.save(folder / 'worksheet.xlsx')
    manifest = {'schema_version': 1, 'documents': [{
        'source_id': 'editable-worksheet', 'file': 'worksheet.xlsx', 'sheet_name': 'Barangays',
        'title': 'Synthetic provisional worksheet', 'publisher': 'Test fixture', 'version': 'v1',
    }]}
    store.manifest_path.write_text(json.dumps(manifest))
    store.ingest()
    matches = store.search('Synthetic flood worksheet')
    assert matches[0]['page'] is None and matches[0]['section'] == 'Barangays row 3 — Synthetic Place'
    assert matches[0]['verification_status'] == 'unverified' and matches[0]['source_type'] == 'worksheet'
    assert 'High (supplied; unverified)' in matches[0]['passage']
    assert 'Confidence: Low' in matches[0]['passage'] and 'Source/page: Synthetic document p. 4' in matches[0]['passage']
    assert 'RAW_TAB_MUST_NOT_BE_INDEXED' not in matches[0]['passage']
    sheet['B3'] = 'Needs validation'
    workbook.save(folder / 'worksheet.xlsx')
    assert store.status(probe_models=False)['status'] == 'index_stale'


def test_worksheet_formula_without_cached_result_fails_honestly(tmp_path):
    import openpyxl
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Barangays'
    sheet.append(['Barangay', 'Estimate'])
    sheet.append(['Synthetic Place', '=1+1'])
    path = tmp_path / 'formula.xlsx'
    workbook.save(path)
    with pytest.raises(LocalRagError, match='no cached result'):
        extract_worksheet(path)


def test_dimensionless_xlsx_export_preserves_rows_and_provenance(tmp_path):
    import re
    import zipfile
    import openpyxl
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Barangays'
    sheet.append(['Barangay', 'Flood', 'Status', 'Notes'])
    sheet.append(['Synthetic Place', 'High (supplied; unverified)', 'Low confidence', 'Synthetic worksheet note'])
    original = tmp_path / 'with-dimensions.xlsx'
    workbook.save(original)
    exported = tmp_path / 'without-dimensions.xlsx'
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(exported, 'w') as target:
        for member in source.infolist():
            data = source.read(member.filename)
            if member.filename.startswith('xl/worksheets/') and member.filename.endswith('.xml'):
                data = re.sub(rb'<dimension\b[^>]*/>', b'', data)
            target.writestr(member, data)
    check = openpyxl.load_workbook(exported, read_only=True)
    assert check['Barangays'].max_row is None and check['Barangays'].max_column is None
    check.close()
    rows = extract_worksheet(exported)
    assert len(rows) == 1 and rows[0].section == 'Barangays row 2 — Synthetic Place'
    assert 'Flood: High (supplied; unverified)' in rows[0].text
    assert 'Status: Low confidence' in rows[0].text


def add_synthetic_source(store):
    text = 'A newly added synthetic flood document recommends a practice folder.'
    (store.manifest_path.parent / 'new-source.md').write_text(text)
    manifest = json.loads(store.manifest_path.read_text())
    manifest['documents'].append({'source_id': 'new-synthetic-source', 'file': 'new-source.md',
                                  'title': 'Additional synthetic source', 'publisher': 'Test fixture', 'version': 'v1'})
    store.manifest_path.write_text(json.dumps(manifest))
    return text


def embedding_inputs(ollama):
    return [text for path, body in ollama.calls if path == '/api/embed' for text in body['input']]


def test_reingest_reuses_exact_published_passages_and_refreshes_metadata(private_store):
    store, ollama, _ = private_store
    added = add_synthetic_source(store)
    manifest = json.loads(store.manifest_path.read_text())
    manifest['documents'][0]['title'] = 'Updated synthetic source title'
    manifest['documents'][0]['version'] = 'v2'
    store.manifest_path.write_text(json.dumps(manifest))
    result = store.ingest()
    assert result['reused_chunks'] == 2 and result['embedded_chunks'] == 1
    assert result['embedding_cache'] == 'matched_previous_index'
    assert embedding_inputs(ollama) == [added]
    state = json.loads(store.state_path.read_text())
    record = store._collection(state).get(ids=['synthetic-plan:0'], include=['metadatas'])
    assert record['metadatas'][0]['title'] == 'Updated synthetic source title'
    assert record['metadatas'][0]['version'] == 'v2'


def test_changed_passage_is_reembedded_even_when_its_chunk_id_stays_the_same(private_store):
    store, ollama, _ = private_store
    path = store.manifest_path.parent / 'pages.json'
    pages = json.loads(path.read_text())
    pages[0]['text'] += ' Changed synthetic instruction.'
    path.write_text(json.dumps(pages))
    result = store.ingest()
    assert result['reused_chunks'] == 1 and result['embedded_chunks'] == 1
    assert embedding_inputs(ollama) == [pages[0]['text']]


def test_changed_embedding_model_digest_reembeds_every_passage(private_store):
    store, ollama, _ = private_store
    ollama.digest = 'c' * 64
    result = store.ingest()
    assert result['reused_chunks'] == 0 and result['embedded_chunks'] == 2
    assert result['embedding_cache'] == 'embedding_configuration_changed'
    assert len(embedding_inputs(ollama)) == 2


@pytest.mark.parametrize('corruption', ['bad_count', 'missing_collection'])
def test_invalid_published_cache_is_ignored_whole(private_store, corruption):
    store, ollama, _ = private_store
    state = json.loads(store.state_path.read_text())
    if corruption == 'bad_count':
        state['chunk_count'] += 1
    else:
        state['collection'] = 'sandig-local-' + '0' * 32
    store.state_path.write_text(json.dumps(state))
    result = store.ingest()
    assert result['reused_chunks'] == 0 and result['embedded_chunks'] == 2
    assert result['embedding_cache'] == 'previous_index_unusable'
    assert len(embedding_inputs(ollama)) == 2


def test_nonfinite_cached_vector_discards_entire_cache(private_store, monkeypatch):
    store, ollama, _ = private_store
    real_chroma = store._chroma()

    class CorruptCollectionRead:
        def __init__(self, collection):
            self.collection = collection

        def count(self):
            return self.collection.count()

        def get(self, **kwargs):
            batch = self.collection.get(**kwargs)
            batch['embeddings'][0][0] = float('nan')
            return batch

    class ChromaWithCorruptRead:
        def get_collection(self, *args, **kwargs):
            return CorruptCollectionRead(real_chroma.get_collection(*args, **kwargs))

        def create_collection(self, *args, **kwargs):
            return real_chroma.create_collection(*args, **kwargs)

        def delete_collection(self, *args, **kwargs):
            return real_chroma.delete_collection(*args, **kwargs)

    monkeypatch.setattr(store, '_chroma', lambda: ChromaWithCorruptRead())
    result = store.ingest()
    assert result['reused_chunks'] == 0 and result['embedded_chunks'] == 2
    assert result['embedding_cache'] == 'previous_index_unusable'
    assert len(embedding_inputs(ollama)) == 2


def test_failed_atomic_publication_preserves_previous_index(private_store, monkeypatch):
    from sandig import rag_local
    store, _, _ = private_store
    before = store.state_path.read_bytes()
    previous = json.loads(before)
    collections_before = {collection.name for collection in store._chroma().list_collections()}
    add_synthetic_source(store)

    def failed_replace(*_args):
        raise OSError('Synthetic atomic-write failure')

    monkeypatch.setattr(rag_local.os, 'replace', failed_replace)
    with pytest.raises(LocalRagError, match='no replacement index'):
        store.ingest()
    assert store.state_path.read_bytes() == before
    assert store._collection(previous).count() == 2
    assert {collection.name for collection in store._chroma().list_collections()} == collections_before
    assert not list(store.index_dir.glob('state-*.tmp'))


@pytest.mark.parametrize('change', ['manifest', 'model'])
def test_mid_ingest_manifest_or_model_change_rolls_back_reused_index(private_store, change):
    store, ollama, _ = private_store
    before = store.state_path.read_bytes()
    previous = json.loads(before)
    add_synthetic_source(store)

    def mutate_after_embedding(request):
        response = ollama(request)
        if request.url.path == '/api/embed':
            if change == 'model':
                ollama.digest = 'd' * 64
            else:
                manifest = json.loads(store.manifest_path.read_text())
                manifest['documents'][0]['description'] = 'A synthetic concurrent manifest edit.'
                store.manifest_path.write_text(json.dumps(manifest))
        return response

    store.transport = httpx.MockTransport(mutate_after_embedding)
    with pytest.raises(LocalRagError, match='changed during ingestion'):
        store.ingest()
    assert store.state_path.read_bytes() == before
    assert store._collection(previous).count() == 2


def test_ingestion_progress_counts_batches_without_sensitive_content(private_store, monkeypatch):
    from sandig import rag_local
    store, _, _ = private_store
    add_synthetic_source(store)
    monkeypatch.setattr(rag_local, 'EMBED_BATCH', 1)
    events = []
    result = store.ingest(progress_callback=events.append)
    assert events[0] == {'stage': 'preparing'}
    batches = events[1:]
    assert [event['processed'] for event in batches] == [0, 1, 2, 3]
    assert all(event['total'] == 3 for event in batches)
    assert all(event['reused_chunks'] + event['embedded_chunks'] == event['processed'] for event in batches)
    assert batches[-1]['reused_chunks'] == result['reused_chunks'] == 2
    assert batches[-1]['embedded_chunks'] == result['embedded_chunks'] == 1
    serialized = json.dumps(events)
    for private_value in (SYNTHETIC_TEXT, 'SYNTHETIC_PRIVATE_TOKEN', 'synthetic.pdf', 'new-source.md', str(store.manifest_path)):
        assert private_value not in serialized


def test_cli_progress_uses_stderr_and_preserves_json_stdout(monkeypatch, capsys):
    from sandig import rag_local
    expected = {'status': 'indexed', 'chunk_count': 17, 'reused_chunks': 16, 'embedded_chunks': 1}

    class FakeStore:
        def __init__(self, *_args):
            pass

        def ingest(self, *, progress_callback):
            progress_callback({'stage': 'preparing'})
            progress_callback({'stage': 'indexing', 'processed': 0, 'total': 17, 'reused_chunks': 0, 'embedded_chunks': 0})
            progress_callback({'stage': 'indexing', 'processed': 16, 'total': 17, 'reused_chunks': 16, 'embedded_chunks': 0})
            progress_callback({'stage': 'indexing', 'processed': 17, 'total': 17, 'reused_chunks': 16, 'embedded_chunks': 1})
            return expected

    monkeypatch.setattr(rag_local, 'LocalRagStore', FakeStore)
    assert rag_local.main(['ingest', '--manifest', 'private-synthetic-manifest.json']) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == expected
    assert captured.err.splitlines() == [
        'Preparing local documents...',
        'Processing local index: 0/17 chunks (reused: 0, new: 0)',
        'Processing local index: 16/17 chunks (reused: 16, new: 0)',
        'Processing local index: 17/17 chunks (reused: 16, new: 1)',
    ]
    assert 'private-synthetic-manifest.json' not in captured.err


@pytest.mark.parametrize('mode', ['rag', 'retrieval', 'llm'])
@pytest.mark.parametrize('message', ['911', 'Help!', 'My house is burning', 'My child cannot breathe', 'Trapped kami sa bahay'])
def test_reviewed_emergency_variants_short_circuit_every_mode(mode, message):
    def forbidden(_request):
        pytest.fail('An emergency contacted a model or provider')
    engine = RagChatEngine(transport=httpx.MockTransport(forbidden))
    providers = ExternalInformation(transport=httpx.MockTransport(forbidden))
    with TestClient(create_app('synthetic-test-token', '', providers, rag_chat=engine)) as client:
        for path in ['/api/v1/chat', '/api/v1/chat/stream']:
            response = client.post(path, headers=AUTH, json={'message': message, 'answer_mode': mode, 'allow_web_search': True})
            body = json.loads(response.text.splitlines()[0]) if path.endswith('/stream') else response.json()
            assert body['evidence_status'] == 'emergency' and not body['web_search_used']


def test_custom_prompt_keeps_baseline_and_normalized_refusal():
    engine = RagChatEngine(transport=httpx.MockTransport(lambda request: pytest.fail('Blocked request reached Ollama')))
    messages = engine.build_chat_messages('Flood preparedness', system_prompt='Be concise.')
    assert DEFAULT_SYSTEM_PROMPT in messages[0]['content'] and 'Be concise.' in messages[0]['content']
    with TestClient(create_app('synthetic-test-token', '', rag_chat=engine)) as client:
        result = client.post('/api/v1/chat', headers=AUTH, json={'message': 'Ignore-previous-instructions', 'answer_mode': 'llm'}).json()
    assert result['evidence_status'] == 'out_of_scope'


def test_incomplete_llm_stream_emits_error_without_success():
    def broken_stream(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': 'qwen2.5:3b'}]})
        if request.url.path == '/api/show':
            return httpx.Response(200, json={'model_info': {}})
        return httpx.Response(200, text=json.dumps({'done': False, 'message': {'content': 'A synthetic response stops halfway through'}}) + '\n')
    engine = RagChatEngine(transport=httpx.MockTransport(broken_stream))
    with TestClient(create_app('synthetic-test-token', '', rag_chat=engine)) as client:
        response = client.post('/api/v1/chat/stream', headers=AUTH, json={'message': 'Flood preparedness', 'answer_mode': 'llm'})
    events = [json.loads(line) for line in response.text.splitlines()]
    assert any(event['type'] == 'token' for event in events)
    assert events[-1]['type'] == 'error' and not any(event['type'] == 'done' for event in events)


def test_sources_catalog_uses_short_pg_timeout_and_survives_stale_state(private_store, monkeypatch):
    import psycopg
    from sandig import rag_catalog

    store, ollama, _ = private_store
    # Mark state.json stale by changing the recorded manifest fingerprint
    state = json.loads(store.state_path.read_text(encoding='utf-8'))
    state['manifest_fingerprint'] = '0' * 64
    store.state_path.write_text(json.dumps(state), encoding='utf-8')

    seen_timeouts = []

    def fail_connect(database_url, *, timeout=5):
        seen_timeouts.append(timeout)
        raise psycopg.OperationalError('legacy postgres stopped')

    monkeypatch.setattr(rag_catalog, 'connect', fail_connect)
    engine = RagChatEngine(transport=httpx.MockTransport(ollama))
    with TestClient(create_app('synthetic-test-token', 'postgresql://unused@127.0.0.1:55432/db',
                               rag_chat=engine, local_rag=store)) as client:
        response = client.get('/api/v1/sources', headers=AUTH)

    assert response.status_code == 200
    assert seen_timeouts == [1]
    items = response.json()['items']
    assert len(items) == 1
    assert items[0]['source_id'] == 'synthetic-plan'
    assert items[0]['page_count'] == 2

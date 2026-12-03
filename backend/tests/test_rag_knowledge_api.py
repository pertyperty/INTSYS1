"""API regressions for private assets and structured map/worksheet replies."""

import json

import httpx
import openpyxl
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from sandig.llm_rag_external import ExternalInformation
from sandig.llm_rag_api import create_app
from sandig.llm_rag_chat import RagChatEngine
from sandig.rag_local import LocalRagStore
from sandig.llm_rag_safety import classify


AUTH = {'Authorization': 'Bearer structured-fixture-token'}


@pytest.fixture
def knowledge_client(tmp_path):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = 'Barangays'
    sheet.append(['Barangay', 'Physical-Environmental Vulnerability Hazard', 'Forest Fire Hazard',
                  'Landslide Hazard', 'Sinkhole Hazard', 'Seismic Hazard',
                  'Scope and validation notes'])
    sheet.append(['Synthetic Ridge', 'Needs validation', 'Needs validation',
                  'Low (rough map estimate; low confidence; sample only)',
                  'Needs validation', 'Very High', 'Synthetic source; no property safety clearance.'])
    workbook.save(tmp_path / 'worksheet.xlsx')
    workbook.close()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(tmp_path / 'synthetic.pdf')
    (tmp_path / 'maps').mkdir()
    (tmp_path / 'maps' / 'landslide map.webp').write_bytes(b'SYNTHETIC_MAP_BYTES')
    (tmp_path / 'maps' / 'seismic hazard map.webp').write_bytes(b'SYNTHETIC_SEISMIC_MAP_BYTES')
    (tmp_path / 'manifest.json').write_text(json.dumps({'schema_version': 1, 'documents': [
        {'source_id': 'barangay-worksheet', 'file': 'worksheet.xlsx', 'title': 'Synthetic worksheet',
         'publisher': 'Test fixture', 'version': 'v1', 'source_type': 'worksheet',
         'sheet_name': 'Barangays', 'verification_status': 'unverified', 'confidential': True},
        {'source_id': 'synthetic-plan', 'file': 'synthetic.pdf', 'title': 'Synthetic PDF',
         'publisher': 'Test fixture', 'version': 'v1', 'confidential': True},
    ]}))

    def no_remote_request(request):
        raise AssertionError('Structured local lookup unexpectedly contacted ' + str(request.url))

    transport = httpx.MockTransport(no_remote_request)
    engine = RagChatEngine(transport=transport)
    store = LocalRagStore(tmp_path / 'manifest.json', tmp_path / 'index', transport=transport)
    providers = ExternalInformation(weather_enabled=False, usgs_enabled=False, transport=transport)
    with TestClient(create_app('structured-fixture-token', '', providers, rag_chat=engine,
                               local_rag=store)) as client:
        yield client


@pytest.mark.parametrize('path', [
    '/api/v1/knowledge/maps/landslide',
    '/api/v1/knowledge/documents/synthetic-plan',
    '/api/v1/knowledge/documents/barangay-worksheet',
])
def test_original_assets_require_service_authentication(knowledge_client, path):
    for headers in ({}, {'Authorization': 'Bearer invalid'}):
        response = knowledge_client.get(path, headers=headers)
        assert response.status_code == 401
        assert response.headers['www-authenticate'] == 'Bearer'
    response = knowledge_client.get(path, headers=AUTH)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'private, no-store'
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['content-disposition'].startswith('inline;')
    assert response.content


@pytest.mark.parametrize('path', [
    '/api/v1/knowledge/maps/unknown',
    '/api/v1/knowledge/maps/manifest.json',
    '/api/v1/knowledge/documents/manifest.json',
    '/api/v1/knowledge/documents/unknown',
])
def test_unlisted_asset_ids_return_generic_404(knowledge_client, path):
    response = knowledge_client.get(path, headers=AUTH)
    assert response.status_code == 404
    assert response.json() == {'detail': 'Knowledge asset not found'}


@pytest.mark.parametrize('endpoint', ['/api/v1/chat', '/api/v1/chat/stream'])
def test_map_and_all_matching_rows_survive_the_chat_contract_without_inference(knowledge_client, endpoint):
    response = knowledge_client.post(endpoint, headers=AUTH, json={
        'message': 'Show the landslide map and list all low risk barangays',
        'allow_web_search': True,
    })
    assert response.status_code == 200
    if endpoint.endswith('/stream'):
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [item['type'] for item in events] == ['meta', 'token', 'done']
        body = events[0] | {'answer': events[-1]['answer']}
    else:
        body = response.json()
    assert [item['id'] for item in body['maps']] == ['landslide']
    assert len(body['worksheet_results']) == len(body['citations']) == 1
    row = body['worksheet_results'][0]
    assert row['row'] == 2 and row['citation'] == 1
    assert row['value'] == 'Low (rough map estimate; low confidence; sample only)'
    assert body['citations'][0]['verification_status'] == 'unverified'
    assert body['citations'][0]['page'] is None
    assert body['source_quotes'] == []
    assert body['model'] is None and not body['web_search_used']


def test_current_safety_guard_precedes_a_named_worksheet_lookup(knowledge_client):
    response = knowledge_client.post('/api/v1/chat', headers=AUTH, json={
        'message': 'Is my house in Synthetic Ridge safe right now?',
    })
    body = response.json()
    assert body['evidence_status'] == 'insufficient_evidence'
    assert body['worksheet_results'] == [] and body['maps'] == []
    assert 'cannot confirm' in body['answer']


@pytest.fixture
def document_spies(monkeypatch):
    calls = []
    passage = 'The synthetic plan records a practice activity for Synthetic Ridge.'

    def search(self, question, limit=4):
        calls.append(('search', question))
        return [{'kind': 'indexed_document', 'source_id': 'synthetic-plan', 'version': 'v1',
                 'title': 'Synthetic PDF', 'publisher': 'Test fixture', 'page': 1,
                 'passage': passage, 'historical': True, 'verification_status': 'local'}]

    def quotes(self, question, citations, **kwargs):
        calls.append(('quotes', question))
        assert citations[0]['source_id'] == 'synthetic-plan'
        return [{'citation': 1, 'text': passage, 'search_text': 'records a practice activity'}]

    monkeypatch.setattr(LocalRagStore, 'search', search)
    monkeypatch.setattr(RagChatEngine, 'grounded_quotes', quotes)
    return calls


@pytest.mark.parametrize('endpoint', ['/api/v1/chat', '/api/v1/chat/stream'])
@pytest.mark.parametrize('question', [
    'According to the earthquake contingency plan, what landslide risks are documented for Synthetic Ridge?',
    'What does the plan say about landslide risks in Synthetic Ridge?',
])
def test_explicit_plan_question_reaches_document_retrieval_and_quotes(knowledge_client, document_spies, endpoint, question):
    response = knowledge_client.post(endpoint, headers=AUTH, json={'message': question, 'model': 'synthetic-local'})
    assert response.status_code == 200
    body = json.loads(response.text.splitlines()[0]) if endpoint.endswith('/stream') else response.json()
    assert document_spies == [('search', question), ('quotes', question)]
    assert body['source_quotes'] and not body['worksheet_results']
    assert body['model'] == 'synthetic-local'
    assert body['citations'][0]['source_id'] == 'synthetic-plan'


def test_generic_named_risks_still_use_the_editable_worksheet(knowledge_client):
    body = knowledge_client.post('/api/v1/chat', headers=AUTH, json={
        'message': 'What are the risks in Synthetic Ridge?',
    }).json()
    assert len(body['worksheet_results']) == 5
    assert body['citations'][0]['source_id'] == 'barangay-worksheet'
    assert body['model'] is None and not body['source_quotes']


@pytest.mark.parametrize('question,expected', [
    ('Open the landslide map for Irisan.', ['landslide']),
    ('Please open the landslide map for Irisan.', ['landslide']),
    ('Can you open the landslide map for Irisan?', ['landslide']),
    ('I want to open the landslide map for Irisan.', ['landslide']),
    ('Open the landslide and seismic maps for Irisan.', ['landslide', 'seismic']),
])
def test_opening_a_named_place_map_is_not_a_current_availability_question(knowledge_client, question, expected):
    response = knowledge_client.post('/api/v1/chat', headers=AUTH, json={'message': question})
    assert response.status_code == 200
    assert [item['id'] for item in response.json()['maps']] == expected
    assert response.json()['model'] is None


@pytest.mark.parametrize('question', [
    'Open the landslide map for Irisan today.',
    'Open the landslide map for Irisan and is my house safe?',
    'Show the landslide map for Irisan and is the road open?',
    'Are the shelters in Irisan open? Open the landslide map.',
    'Open the landslide map for Irisan and tell me the current weather.',
])
def test_map_request_does_not_bypass_current_conditions_or_safety(knowledge_client, question):
    body = knowledge_client.post('/api/v1/chat', headers=AUTH, json={'message': question}).json()
    assert body['evidence_status'] == 'insufficient_evidence' and 'cannot confirm' in body['answer']
    assert not body['maps'] and not body['worksheet_results'] and body['model'] is None


@pytest.mark.parametrize('question', [
    'What is a tropical cyclone?',
    'Explain wind signals.',
    'What lead time does TCWS No. 3 use?',
])
def test_educational_tcws_topics_reach_document_rag(knowledge_client, document_spies, question):
    assert classify(question).hazard == 'typhoon'
    body = knowledge_client.post('/api/v1/chat', headers=AUTH, json={
        'message': question, 'model': 'synthetic-local',
    }).json()
    assert document_spies == [('search', question), ('quotes', question)]
    assert body['source_quotes'] and body['evidence_status'] == 'partially_supported'


def test_short_tcws_topic_is_in_scope_but_generic_signal_processing_is_not(knowledge_client, document_spies):
    body = knowledge_client.post('/api/v1/chat', headers=AUTH, json={
        'message': 'TCWS lead times', 'model': 'synthetic-local',
    }).json()
    assert body['source_quotes']
    document_spies.clear()
    body = knowledge_client.post('/api/v1/chat', headers=AUTH, json={'message': 'Explain signal processing.'}).json()
    assert body['evidence_status'] == 'out_of_scope' and not document_spies

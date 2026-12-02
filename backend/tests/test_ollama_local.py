import json

import httpx
import pytest

from sandig.llmrag_chat import GenerationError, RagChatEngine
from sandig.ollama_local import LocalModelError, require_local_model
from sandig.rag_catalog import CatalogError
from sandig.rag_index import OllamaEmbedder


@pytest.mark.parametrize('show_status,show_body', [(503, {}), (200, {}), (200, []), (200, {'model_info': 'invalid'})])
def test_unverifiable_model_fails_closed_before_private_generation(show_status, show_body):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': 'custom-local:latest'}]})
        if request.url.path == '/api/show':
            return httpx.Response(show_status, json=show_body)
        pytest.fail('Private inference was attempted before local metadata was verified')

    engine = RagChatEngine(chat_model='custom-local:latest', transport=httpx.MockTransport(handler))
    with pytest.raises(GenerationError, match='could not verify'):
        engine.grounded_answer('Synthetic question', [{
            'title': 'Synthetic reference', 'publisher': 'Test fixture', 'page': 1,
            'passage': 'SYNTHETIC_PRIVATE_CANARY',
        }])
    assert all(b'SYNTHETIC_PRIVATE_CANARY' not in request.content for request in calls)


def test_model_list_uses_metadata_for_remote_aliases_and_preserves_custom_local_models():
    def handler(request):
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [
                {'name': 'cloud-tag:latest', 'remote_host': 'https://ollama.com'},
                {'name': 'ordinary-alias:latest'},
                {'name': 'my-cloud-themed-local:latest', 'size': 123},
                {'name': 'qwen3-embedding:0.6b'},
            ]})
        model = json.loads(request.content)['model']
        if model == 'ordinary-alias:latest':
            return httpx.Response(200, json={'model_info': {}, 'remote_model': 'remote-model'})
        assert model == 'my-cloud-themed-local:latest'
        return httpx.Response(200, json={'model_info': {'general.architecture': 'llama'}})

    engine = RagChatEngine(chat_model='missing-local:latest', transport=httpx.MockTransport(handler))
    assert engine.list_chat_models() == {
        'default_model': 'my-cloud-themed-local:latest',
        'models': [{'name': 'my-cloud-themed-local:latest', 'size': 123}],
    }


def test_cloud_only_installation_never_becomes_default_fallback():
    def handler(request):
        assert request.url.path == '/api/tags'
        return httpx.Response(200, json={'models': [
            {'name': 'remote-alias:latest', 'remote_model': 'remote-model'},
        ]})

    engine = RagChatEngine(chat_model='missing-local:latest', transport=httpx.MockTransport(handler))
    assert engine.list_chat_models() == {'default_model': 'missing-local:latest', 'models': []}


def test_embedding_rechecks_remote_metadata_before_each_private_batch():
    remote = False
    embedded = []

    def handler(request):
        body = json.loads(request.content) if request.content else {}
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': 'custom:embedding', 'digest': 'a' * 64}]})
        if request.url.path == '/api/show':
            return httpx.Response(200, json={'model_info': {}, **({'remote_host': 'https://ollama.com'} if remote else {})})
        assert request.url.path == '/api/embed'
        embedded.extend(body['input'])
        return httpx.Response(200, json={'embeddings': [[1.0, 0.0]]})

    with httpx.Client(transport=httpx.MockTransport(handler), base_url='http://127.0.0.1:11434') as client:
        embedder = OllamaEmbedder(client, 'custom:embedding', True, local_only=True)
        assert embedder.embed(['First synthetic local batch']) == [[1.0, 0.0]]
        remote = True
        with pytest.raises(CatalogError, match='Cloud or remote-backed'):
            embedder.embed(['SYNTHETIC_PRIVATE_CANARY'])
    assert embedded == ['First synthetic local batch']


def test_uninstalled_model_is_rejected_before_show():
    def handler(request):
        assert request.url.path == '/api/tags'
        return httpx.Response(200, json={'models': []})

    with httpx.Client(transport=httpx.MockTransport(handler), base_url='http://127.0.0.1:11434') as client:
        with pytest.raises(LocalModelError, match='not installed'):
            require_local_model(client, 'missing-model')

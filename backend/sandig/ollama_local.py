"""Verify installed Ollama models before sending private input.

A loopback Ollama server can proxy cloud inference. Ollama's tags and show
responses identify such models with remote_host / remote_model, including
aliases. Only model names are sent during this check, never document content.
"""

import httpx


class LocalModelError(ValueError):
    pass


def is_remote_model(metadata: dict) -> bool:
    return any(metadata.get(field) not in (None, '') for field in ('remote_host', 'remote_model'))


def require_local_model(client: httpx.Client, model: str, *, entry: dict | None = None) -> dict:
    """Require an installed tag and successful, non-remote show metadata.

    Do not cache this across inference requests: an operator can replace a tag
    with a remote alias while the application is running.
    """
    try:
        if entry is None:
            response = client.get('/api/tags')
            response.raise_for_status()
            models = response.json()['models']
            if not isinstance(models, list):
                raise ValueError
            entry = next((item for item in models if isinstance(item, dict)
                          and item.get('name') == model), None)
        if entry is None or entry.get('name') != model:
            raise LocalModelError('The selected local model is not installed in Ollama.')
        if is_remote_model(entry):
            raise LocalModelError('Cloud or remote-backed models cannot receive private document content. Select an installed local model.')
        response = client.post('/api/show', json={'model': model})
        response.raise_for_status()
        metadata = response.json()
        if not isinstance(metadata, dict):
            raise ValueError
        if is_remote_model(metadata):
            raise LocalModelError('Cloud or remote-backed models cannot receive private document content. Select an installed local model.')
        if metadata.get('error') or not isinstance(metadata.get('model_info'), dict):
            raise ValueError
        return entry
    except LocalModelError:
        raise
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        raise LocalModelError('Ollama could not verify that the selected model runs locally. No private input was sent.') from None

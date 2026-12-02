import pytest


@pytest.fixture(autouse=True)
def isolate_private_knowledge(monkeypatch, tmp_path):
    """Tests must never read the operator's confidential knowledge pack."""
    monkeypatch.setenv('SANDIG_KNOWLEDGE_MANIFEST', str(tmp_path / 'not-configured.json'))
    monkeypatch.setenv('SANDIG_LOCAL_INDEX_DIR', str(tmp_path / 'unused-index'))

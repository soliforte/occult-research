import os

import pytest

from occult_research.config import Settings


def test_settings_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    env = {
        "SURREAL_URL": "wss://test.surreal.cloud",
        "SURREAL_USER": "u",
        "SURREAL_PASS": "p",
        "FIRECRAWL_API_KEY": "fc-test",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("SURREAL_NAMESPACE", raising=False)
    monkeypatch.delenv("SURREAL_DATABASE", raising=False)

    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.surreal_url == "wss://test.surreal.cloud"
    assert s.surreal_namespace == "occult"
    assert s.surreal_database == "corpus"
    assert s.ollama_embed_dim == 1024


def test_entity_register_score_bounds() -> None:
    from occult_research.schema.entity import Entity

    with pytest.raises(Exception):
        Entity(
            kind="deity",
            canonical_name="Test",
            summary="x",
            register_score=1.5,
        )


def test_allowlist_loads() -> None:
    from pathlib import Path

    from occult_research.ingest.sources import load_allowlist

    path = Path(__file__).resolve().parents[1] / "sources.yml"
    allow = load_allowlist(path)
    assert any(s.name == "wikipedia" for s in allow.sources)
    assert "Hermeticism" in allow.seed_topics.traditions

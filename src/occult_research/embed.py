from typing import Sequence

import httpx

from occult_research.config import Settings, get_settings


class EmbeddingDimMismatch(RuntimeError):
    pass


class OllamaEmbedder:
    """Thin wrapper around Ollama's /api/embed endpoint.

    Verifies that the model returns the configured dimension on first use, so a
    misconfigured model is caught before we write mixed-dimension vectors to the DB.
    """

    def __init__(self, settings: Settings | None = None, *, client: httpx.AsyncClient | None = None) -> None:
        self._cfg = settings or get_settings()
        self._client = client or httpx.AsyncClient(timeout=60.0)
        self._owns_client = client is None
        self._dim_verified = False

    async def __aenter__(self) -> "OllamaEmbedder":
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def embed(self, texts: str | Sequence[str]) -> list[list[float]]:
        payload_input = [texts] if isinstance(texts, str) else list(texts)
        resp = await self._client.post(
            f"{self._cfg.ollama_url}/api/embed",
            json={"model": self._cfg.ollama_embed_model, "input": payload_input},
        )
        if resp.is_error:
            body = resp.text[:500]
            raise RuntimeError(
                f"Ollama embed {resp.status_code} {resp.reason_phrase} — body: {body!r}"
            )
        vectors: list[list[float]] = resp.json()["embeddings"]
        if not self._dim_verified and vectors:
            actual = len(vectors[0])
            if actual != self._cfg.ollama_embed_dim:
                raise EmbeddingDimMismatch(
                    f"Ollama model {self._cfg.ollama_embed_model} returned dim={actual}, "
                    f"config expects {self._cfg.ollama_embed_dim}"
                )
            self._dim_verified = True
        return vectors

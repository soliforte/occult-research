from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
from urllib.parse import urlparse

from firecrawl import Firecrawl

from occult_research.config import Settings, get_settings


@dataclass(slots=True)
class RawDocument:
    url: str
    title: str | None
    domain: str
    license: str
    content_md: str
    content_sha256: str
    fetched_at: datetime


class FirecrawlClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self._cfg = settings or get_settings()
        self._app = Firecrawl(api_key=self._cfg.firecrawl_api_key)

    def scrape(self, url: str, *, license: str) -> RawDocument:
        result = self._app.scrape(url, formats=["markdown"])
        markdown = _extract_markdown(result)
        title = _extract_title(result)
        domain = urlparse(url).netloc
        return RawDocument(
            url=url,
            title=title,
            domain=domain,
            license=license,
            content_md=markdown,
            content_sha256=sha256(markdown.encode("utf-8")).hexdigest(),
            fetched_at=datetime.now(timezone.utc),
        )


def _extract_markdown(result: Any) -> str:
    """firecrawl-py shapes have varied across versions — handle a few."""
    if hasattr(result, "markdown") and result.markdown:
        return result.markdown
    if isinstance(result, dict):
        if "markdown" in result and result["markdown"]:
            return result["markdown"]
        data = result.get("data")
        if isinstance(data, dict) and data.get("markdown"):
            return data["markdown"]
    raise RuntimeError(f"Could not find markdown in Firecrawl response: {type(result).__name__}")


def _extract_title(result: Any) -> str | None:
    metadata: Any = None
    if hasattr(result, "metadata"):
        metadata = result.metadata
    elif isinstance(result, dict):
        metadata = result.get("metadata") or (result.get("data") or {}).get("metadata")
    if metadata is None:
        return None
    if isinstance(metadata, dict):
        return metadata.get("title") or metadata.get("ogTitle")
    return getattr(metadata, "title", None) or getattr(metadata, "ogTitle", None)

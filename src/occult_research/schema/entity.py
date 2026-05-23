from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

EntityKind = Literal[
    "figure",
    "deity",
    "symbol",
    "ritual",
    "tradition",
    "term",
    "text",
    "place",
    "substance",
    "phenomenon",
]

Provenance = Literal["factual", "fictional", "syncretic"]


class SourceDocument(BaseModel):
    id: str | None = None
    url: str
    title: str | None = None
    domain: str
    license: str
    content_md: str
    content_sha256: str
    fetched_at: datetime
    embedding: list[float] | None = None


class Entity(BaseModel):
    id: str | None = None
    kind: EntityKind
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    summary: str
    attributes: dict[str, Any] = Field(default_factory=dict)
    provenance: Provenance = "factual"
    register_score: float = Field(ge=0.0, le=1.0)
    register_notes: str = ""
    register_tags: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    narrative_hooks: list[str] = Field(default_factory=list)
    aesthetic_tags: list[str] = Field(default_factory=list)
    gameplay_inspiration: str | None = None
    embedding: list[float] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Citation(BaseModel):
    id: str | None = None
    entity: str
    source: str
    field_path: str
    excerpt: str
    added_at: datetime | None = None


class MergeAudit(BaseModel):
    id: str | None = None
    kept: str
    absorbed_name: str
    absorbed_summary: str
    name_similarity: float
    vector_similarity: float
    decided_by: Literal["heuristic", "llm", "manual-override"]
    rationale: str
    decided_at: datetime | None = None

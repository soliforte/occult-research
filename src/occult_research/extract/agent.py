from typing import Any

from pydantic import BaseModel, Field
from pydantic_ai import Agent, PromptedOutput
from pydantic_ai.models import Model

from occult_research.config import Settings, get_settings
from occult_research.extract.prompt import SYSTEM_PROMPT
from occult_research.schema.entity import EntityKind, Provenance

DEFAULT_MODEL_BY_PROVIDER: dict[str, str] = {
    "ollama": "",  # falls back to settings.ollama_gen_model
    "anthropic": "claude-haiku-4-5-20251001",
    "google": "gemini-2.5-flash",
}

EDGE_PREDICATES = {
    "founded",
    "member_of",
    "belongs_to",
    "practiced_by",
    "originates_in",
    "derived_from",
    "symbolized_by",
    "associated_with",
    "used_in",
    "appears_in",
    "critiques",
    "cites",
    "studies",
    "influenced",
    "influenced_by",
    "includes",
    "translated_by",
    "inspired_by",
}

# Common LLM tense/synonym variants we silently normalize to canonical predicates.
PREDICATE_ALIASES: dict[str, str] = {
    "originated_in": "originates_in",
    "based_on": "derived_from",
    "founded_by": "founded",  # we'll reverse the edge direction at insert time
    "translated": "translated_by",
}

# Predicates whose alias inverts the relation direction (subject <-> object).
INVERTED_PREDICATE_ALIASES: set[str] = {"founded_by"}

# Predicates we silently drop without warning — they're meta-properties not graph edges.
SUPPRESSED_PREDICATES: set[str] = {"aliases", "alias_of", "same_as"}


def normalize_predicate(predicate: str) -> tuple[str, bool] | None:
    """Return (canonical_predicate, invert_direction) or None if unknown/suppressed."""
    p = predicate.strip().lower()
    if p in SUPPRESSED_PREDICATES:
        return None
    invert = False
    if p in PREDICATE_ALIASES:
        invert = p in INVERTED_PREDICATE_ALIASES
        p = PREDICATE_ALIASES[p]
    if p in EDGE_PREDICATES:
        return p, invert
    return None


def is_suppressed_predicate(predicate: str) -> bool:
    return predicate.strip().lower() in SUPPRESSED_PREDICATES


class ExtractedEntity(BaseModel):
    kind: EntityKind
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    summary: str
    provenance: Provenance = "factual"
    attributes: dict[str, Any] = Field(default_factory=dict)
    register_score: float = Field(ge=0.0, le=1.0)
    register_notes: str
    register_tags: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    narrative_hooks: list[str] = Field(default_factory=list)
    aesthetic_tags: list[str] = Field(default_factory=list)
    gameplay_inspiration: str | None = None


class ExtractedRelation(BaseModel):
    subject_name: str
    predicate: str
    object_name: str
    rationale: str | None = None


class ExtractionResult(BaseModel):
    entities: list[ExtractedEntity] = Field(default_factory=list)
    relations: list[ExtractedRelation] = Field(default_factory=list)


def build_agent(settings: Settings | None = None) -> Agent[None, ExtractionResult]:
    cfg = settings or get_settings()
    model = _build_model(cfg)
    return Agent(
        model,
        output_type=PromptedOutput(ExtractionResult),
        system_prompt=SYSTEM_PROMPT,
    )


def describe_extraction_target(settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    model_id = cfg.extraction_model or DEFAULT_MODEL_BY_PROVIDER[cfg.extraction_provider] or cfg.ollama_gen_model
    return f"{cfg.extraction_provider}:{model_id}"


def _build_model(cfg: Settings) -> Model:
    provider = cfg.extraction_provider
    model_id = cfg.extraction_model or DEFAULT_MODEL_BY_PROVIDER[provider]

    if provider == "ollama":
        from pydantic_ai.models.openai import OpenAIModel
        from pydantic_ai.providers.openai import OpenAIProvider

        return OpenAIModel(
            model_id or cfg.ollama_gen_model,
            provider=OpenAIProvider(
                base_url=f"{cfg.ollama_url.rstrip('/')}/v1",
                api_key="ollama",
            ),
        )

    if provider == "anthropic":
        if not cfg.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required when EXTRACTION_PROVIDER=anthropic")
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        return AnthropicModel(
            model_id,
            provider=AnthropicProvider(api_key=cfg.anthropic_api_key),
        )

    if provider == "google":
        if not cfg.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required when EXTRACTION_PROVIDER=google")
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        return GoogleModel(
            model_id,
            provider=GoogleProvider(api_key=cfg.google_api_key),
        )

    raise RuntimeError(f"Unknown EXTRACTION_PROVIDER: {provider}")

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class SourceConfig(BaseModel):
    name: str
    base: str
    license: str
    qps: float = 0.5
    notes: str | None = None


class SeedTopics(BaseModel):
    traditions: list[str] = Field(default_factory=list)
    fringe_science: list[str] = Field(default_factory=list)
    bridge_topics: list[str] = Field(default_factory=list)
    divination: list[str] = Field(default_factory=list)
    fiction: list[str] = Field(default_factory=list)


class AllowList(BaseModel):
    sources: list[SourceConfig]
    seed_topics: SeedTopics = SeedTopics()


def load_allowlist(path: str | Path = "sources.yml") -> AllowList:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return AllowList.model_validate(raw)

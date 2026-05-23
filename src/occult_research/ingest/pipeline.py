import asyncio
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from rich.console import Console
from surrealdb import AsyncSurreal, RecordID

from occult_research.config import Settings, get_settings
from occult_research.db import connect
from occult_research.embed import OllamaEmbedder
from occult_research.extract.agent import (
    ExtractedEntity,
    ExtractedRelation,
    ExtractionResult,
    build_agent,
    describe_extraction_target,
    is_suppressed_predicate,
    normalize_predicate,
)
from occult_research.ingest.chunking import chunk_markdown
from occult_research.ingest.firecrawl_client import FirecrawlClient, RawDocument
from occult_research.ingest.sources import load_allowlist

# Per-chunk character budget passed to the extraction agent.
CHUNK_CHAR_BUDGET = 6_000
# Overlap between adjacent chunks, so straddling entities get full context once.
CHUNK_OVERLAP = 400
# Source-document embedding only sees this much of the article (head). Real per-chunk
# source embeddings are a future Phase 4 concern.
# 3000 chars stays well under mxbai-embed-large's 512-token ceiling even for content
# heavy with Greek/Hebrew/Coptic/Sanskrit, which tokenize 2-4× heavier than Latin script.
SOURCE_EMBED_CHAR_BUDGET = 3_000
# Rate-limit retry tuning.
MAX_RATE_LIMIT_ATTEMPTS = 5
DEFAULT_RATE_LIMIT_BACKOFF = 30.0  # seconds, used when the API doesn't tell us
RATE_LIMIT_BACKOFF_CAP = 120.0     # don't sleep longer than this between retries


@dataclass
class IngestSummary:
    url: str
    source_id: str
    entities_created: int
    entities_existing: int
    relations_created: int
    relations_skipped: int


def _resolve_license(domain: str, allowlist_path: str = "sources.yml") -> str:
    allow = load_allowlist(allowlist_path)
    for src in allow.sources:
        if domain.endswith(urlparse(src.base).netloc):
            return src.license
    return "unknown"


async def _try_embed_source(
    embedder: OllamaEmbedder, content: str, console: Console
) -> list[float] | None:
    """Embed the head of a source document. Non-fatal: returns None on failure so a
    bad embedding doesn't block ingest of an otherwise good source."""
    snippet = content[:SOURCE_EMBED_CHAR_BUDGET]
    console.print(f"  embedding source ({len(snippet):,} chars)…")
    try:
        [vec] = await embedder.embed(snippet)
        return vec
    except Exception as e:
        console.print(
            f"  [yellow]source embed skipped[/]: {type(e).__name__}: {e}"
        )
        return None


async def _scrape_and_create(
    db: AsyncSurreal,
    embedder: OllamaEmbedder,
    cfg: Settings,
    url: str,
    license: str,
    console: Console,
) -> tuple[RecordID, str]:
    fc = FirecrawlClient(cfg)
    console.print("  scraping…")
    raw: RawDocument = fc.scrape(url, license=license)
    console.print(f"  got {len(raw.content_md):,} chars  title={raw.title!r}")
    vec = await _try_embed_source(embedder, raw.content_md, console)
    created = await db.create(
        "source_document",
        {
            "url": raw.url,
            "title": raw.title,
            "domain": raw.domain,
            "license": raw.license,
            "content_md": raw.content_md,
            "content_sha256": raw.content_sha256,
            "fetched_at": raw.fetched_at,
            "embedding": vec,
        },
    )
    source_id = created["id"] if isinstance(created, dict) else created[0]["id"]
    console.print(f"  source_document created: {source_id}")
    return source_id, raw.content_md


async def _scrape_and_update(
    db: AsyncSurreal,
    embedder: OllamaEmbedder,
    cfg: Settings,
    existing: dict,
    url: str,
    license: str,
    console: Console,
) -> tuple[RecordID, str]:
    fc = FirecrawlClient(cfg)
    console.print("  [yellow]--update[/]: re-scraping…")
    raw: RawDocument = fc.scrape(url, license=license)
    if raw.content_sha256 == existing.get("content_sha256"):
        console.print("  [dim]content unchanged (sha256 match) — skipping re-embed[/]")
        return existing["id"], existing["content_md"]
    console.print(f"  content changed; got {len(raw.content_md):,} chars, re-embedding")
    vec = await _try_embed_source(embedder, raw.content_md, console)
    await db.query(
        """UPDATE $id SET
            title = $title,
            content_md = $md,
            content_sha256 = $sha,
            fetched_at = $fetched,
            embedding = $vec
            RETURN NONE;""",
        {
            "id": existing["id"],
            "title": raw.title,
            "md": raw.content_md,
            "sha": raw.content_sha256,
            "fetched": raw.fetched_at,
            "vec": vec,
        },
    )
    console.print(f"  source_document updated: {existing['id']}")
    return existing["id"], raw.content_md


async def _fetch_existing_source(db: AsyncSurreal, url: str) -> dict | None:
    rows = await db.query(
        "SELECT id, content_md, content_sha256, fetched_at FROM source_document "
        "WHERE url = $url LIMIT 1;",
        {"url": url},
    )
    return rows[0] if rows else None


_ENTITY_FIELDS = (
    "id, kind, canonical_name, aliases, summary, attributes, register_notes, register_tags, "
    "motifs, narrative_hooks, aesthetic_tags, gameplay_inspiration"
)


async def _find_duplicate_entity(
    db: AsyncSurreal, ent: ExtractedEntity
) -> tuple[dict, str] | None:
    """Return (existing_row, rationale) if this entity is a duplicate of an existing one."""
    name_set = sorted({ent.canonical_name, *ent.aliases})

    # 1. Same kind, name or alias overlap — strongest signal.
    rows = await db.query(
        f"SELECT {_ENTITY_FIELDS} FROM entity "
        "WHERE kind = $kind AND (canonical_name IN $names OR aliases ANYINSIDE $names) LIMIT 1;",
        {"kind": ent.kind, "names": name_set},
    )
    if rows:
        return rows[0], f"same-kind ({ent.kind}) name/alias overlap"

    # 2. Different kind, exact canonical-name match — LLM ambiguity (figure vs deity, etc).
    rows = await db.query(
        f"SELECT {_ENTITY_FIELDS} FROM entity WHERE canonical_name = $name LIMIT 1;",
        {"name": ent.canonical_name},
    )
    if rows:
        existing_kind = rows[0]["kind"]
        return rows[0], f"cross-kind canonical match (kept={existing_kind}, absorbed={ent.kind})"

    return None


async def _record_merge(
    db: AsyncSurreal, existing: dict, ent: ExtractedEntity, *, rationale: str
) -> None:
    await db.create(
        "merge_audit",
        {
            "kept": existing["id"],
            "absorbed_name": ent.canonical_name,
            "absorbed_summary": ent.summary,
            "name_similarity": 1.0,
            "vector_similarity": 0.0,
            "decided_by": "heuristic",
            "rationale": rationale,
        },
    )


_RETRY_DELAY_PATTERNS = (
    re.compile(r"'retryDelay':\s*'(\d+(?:\.\d+)?)s'"),  # google.rpc.RetryInfo
    re.compile(r"retry[- ]?after[\"':]\s*['\"]?(\d+(?:\.\d+)?)"),  # http retry-after
    re.compile(r"retry in (\d+(?:\.\d+)?)s"),  # human-readable
)


def _is_rate_limit_error(err: BaseException) -> bool:
    status = getattr(err, "status_code", None)
    if status == 429:
        return True
    text = str(err).lower()
    return "429" in text or "resource_exhausted" in text or "rate limit" in text


def _parse_retry_after(err: BaseException) -> float | None:
    text = str(err)
    for pat in _RETRY_DELAY_PATTERNS:
        m = pat.search(text)
        if m:
            return float(m.group(1))
    return None


async def _run_with_rate_limit_retry(agent, prompt: str, *, console: Console):
    """Call agent.run, sleeping and retrying on 429s using the API's suggested delay."""
    last_err: Exception | None = None
    for attempt in range(1, MAX_RATE_LIMIT_ATTEMPTS + 1):
        try:
            return await agent.run(prompt)
        except Exception as e:
            last_err = e
            if not _is_rate_limit_error(e) or attempt == MAX_RATE_LIMIT_ATTEMPTS:
                raise
            suggested = _parse_retry_after(e)
            # Add a small fudge over the API's window; cap to avoid pathological waits.
            delay = min(
                (suggested + 1.5) if suggested is not None else DEFAULT_RATE_LIMIT_BACKOFF * attempt,
                RATE_LIMIT_BACKOFF_CAP,
            )
            console.print(
                f"    [yellow]429 rate-limited[/]; sleeping {delay:.1f}s "
                f"(attempt {attempt}/{MAX_RATE_LIMIT_ATTEMPTS})"
            )
            await asyncio.sleep(delay)
    if last_err:
        raise last_err


def _aggregate_extractions(results: list[ExtractionResult]) -> ExtractionResult:
    """Collapse per-chunk extractions into one. Entities with the same canonical_name
    (case-insensitive) get their list fields unioned and their text fields filled
    in from the richest version. Relations are concatenated."""
    by_key: dict[str, ExtractedEntity] = {}
    relations: list[ExtractedRelation] = []
    for res in results:
        for ent in res.entities:
            key = ent.canonical_name.strip().lower()
            existing = by_key.get(key)
            by_key[key] = _merge_extracted(existing, ent) if existing else ent
        relations.extend(res.relations)
    return ExtractionResult(entities=list(by_key.values()), relations=relations)


def _merge_extracted(a: ExtractedEntity, b: ExtractedEntity) -> ExtractedEntity:
    return ExtractedEntity(
        kind=a.kind,
        canonical_name=a.canonical_name,
        aliases=_union(a.aliases, b.aliases),
        summary=_pick_richer(a.summary, b.summary) or a.summary,
        provenance=a.provenance,
        attributes=_merge_attributes(a.attributes, b.attributes),
        register_score=(a.register_score + b.register_score) / 2,
        register_notes=_pick_richer(a.register_notes, b.register_notes) or a.register_notes,
        register_tags=_union(a.register_tags, b.register_tags),
        motifs=_union(a.motifs, b.motifs),
        narrative_hooks=_union(a.narrative_hooks, b.narrative_hooks),
        aesthetic_tags=_union(a.aesthetic_tags, b.aesthetic_tags),
        gameplay_inspiration=_pick_richer(a.gameplay_inspiration, b.gameplay_inspiration),
    )


def _merge_attributes(a: dict, b: dict) -> dict:
    """Shallow merge: lists union (sorted, deduped); scalar/dict — first-write wins."""
    out: dict = {**(a or {})}
    for k, v in (b or {}).items():
        if k not in out:
            out[k] = v
            continue
        if isinstance(out[k], list) and isinstance(v, list):
            try:
                out[k] = sorted({*out[k], *v})
            except TypeError:
                # mixed/unhashable types — keep existing
                pass
    return out


def _union(existing: list[str] | None, new: list[str] | None) -> list[str]:
    return sorted({*(existing or []), *(new or [])})


def _pick_richer(existing: str | None, new: str | None) -> str | None:
    """Keep the longer of two text fields; fall back to whichever is non-empty."""
    e = (existing or "").strip()
    n = (new or "").strip()
    if not e:
        return n or None
    if not n:
        return e or None
    return n if len(n) > len(e) else e


async def _merge_into_existing(
    db: AsyncSurreal,
    existing: dict,
    ent: ExtractedEntity,
) -> None:
    """Union list fields, keep the richer text fields. Never overwrite with empties."""
    new_aliases = _union(existing.get("aliases"), [ent.canonical_name, *ent.aliases])
    if existing.get("canonical_name") in new_aliases:
        new_aliases.remove(existing["canonical_name"])

    await db.query(
        """UPDATE $id SET
            aliases = $aliases,
            attributes = $attributes,
            register_tags = $register_tags,
            motifs = $motifs,
            narrative_hooks = $narrative_hooks,
            aesthetic_tags = $aesthetic_tags,
            summary = $summary,
            register_notes = $register_notes,
            gameplay_inspiration = $gameplay_inspiration,
            updated_at = time::now()
            RETURN NONE;""",
        {
            "id": existing["id"],
            "aliases": new_aliases,
            "attributes": _merge_attributes(existing.get("attributes") or {}, ent.attributes or {}),
            "register_tags": _union(existing.get("register_tags"), ent.register_tags),
            "motifs": _union(existing.get("motifs"), ent.motifs),
            "narrative_hooks": _union(existing.get("narrative_hooks"), ent.narrative_hooks),
            "aesthetic_tags": _union(existing.get("aesthetic_tags"), ent.aesthetic_tags),
            "summary": _pick_richer(existing.get("summary"), ent.summary),
            "register_notes": _pick_richer(existing.get("register_notes"), ent.register_notes),
            "gameplay_inspiration": _pick_richer(
                existing.get("gameplay_inspiration"), ent.gameplay_inspiration
            ),
        },
    )


async def ingest_url(
    url: str,
    *,
    update: bool = False,
    console: Console | None = None,
    settings: Settings | None = None,
) -> IngestSummary:
    cfg = settings or get_settings()
    console = console or Console()
    domain = urlparse(url).netloc
    license = _resolve_license(domain)
    console.print(f"[bold]Ingesting[/] {url}  [dim](domain={domain}, license={license})[/]")

    async with OllamaEmbedder(cfg) as embedder, connect(cfg) as db:
        existing = await _fetch_existing_source(db, url)

        if existing is None:
            source_id, content_md = await _scrape_and_create(
                db, embedder, cfg, url, license, console
            )
        elif update:
            source_id, content_md = await _scrape_and_update(
                db, embedder, cfg, existing, url, license, console
            )
        else:
            source_id = existing["id"]
            content_md = existing["content_md"]
            console.print(
                f"  [dim]using cached markdown[/]: {len(content_md):,} chars "
                f"(fetched {existing.get('fetched_at')}). Pass --update to re-scrape."
            )

        console.print(f"  running extraction agent ({describe_extraction_target(cfg)})…")
        agent = build_agent(cfg)
        chunks = chunk_markdown(content_md, chunk_size=CHUNK_CHAR_BUDGET, overlap=CHUNK_OVERLAP)
        console.print(f"  chunked into {len(chunks)} pieces (~{CHUNK_CHAR_BUDGET} chars each)")
        per_chunk: list[ExtractionResult] = []
        for i, chunk in enumerate(chunks, 1):
            console.print(f"  [dim]chunk {i}/{len(chunks)}[/] ({len(chunk):,} chars)")
            prompt = f"Source URL: {url}\n\nChunk {i}/{len(chunks)} of source markdown:\n\n{chunk}"
            try:
                run = await _run_with_rate_limit_retry(agent, prompt, console=console)
                per_chunk.append(run.output)
            except Exception as e:
                console.print(f"    [red]chunk {i} failed[/]: {type(e).__name__}: {e}")
        result = _aggregate_extractions(per_chunk)
        console.print(
            f"  aggregated: {len(result.entities)} entities, {len(result.relations)} relations "
            f"across {len(per_chunk)}/{len(chunks)} successful chunks"
        )

        name_to_id: dict[str, RecordID] = {}
        created_count = 0
        merged_count = 0
        for ent in result.entities:
            res = await _upsert_entity(db, embedder, ent)
            if res.created:
                created_count += 1
            else:
                merged_count += 1
                console.print(
                    f"  [dim]merged[/]: {ent.canonical_name!r} -> existing {res.record}  ({res.merge_rationale})"
                )
            for n in {ent.canonical_name, *ent.aliases}:
                name_to_id[n.strip().lower()] = res.record
            await db.query(
                "RELATE $source->mentions->$entity;",
                {"source": source_id, "entity": res.record},
            )

        relations_created = 0
        relations_skipped = 0
        for rel in result.relations:
            ok = await _create_relation(db, rel, name_to_id, console)
            if ok:
                relations_created += 1
            else:
                relations_skipped += 1

    console.print(
        f"[green]Done.[/]  entities: {created_count} new / {merged_count} merged.  "
        f"relations: {relations_created} created / {relations_skipped} skipped."
    )
    return IngestSummary(
        url=url,
        source_id=str(source_id),
        entities_created=created_count,
        entities_existing=merged_count,
        relations_created=relations_created,
        relations_skipped=relations_skipped,
    )


@dataclass
class _UpsertResult:
    record: RecordID
    created: bool
    merge_rationale: str | None = None


async def _upsert_entity(
    db: AsyncSurreal, embedder: OllamaEmbedder, ent: ExtractedEntity
) -> _UpsertResult:
    dup = await _find_duplicate_entity(db, ent)
    if dup is not None:
        existing, rationale = dup
        await _record_merge(db, existing, ent, rationale=rationale)
        await _merge_into_existing(db, existing, ent)
        return _UpsertResult(record=existing["id"], created=False, merge_rationale=rationale)

    [vec] = await embedder.embed(f"{ent.canonical_name}\n\n{ent.summary}")
    created = await db.create(
        "entity",
        {
            "kind": ent.kind,
            "canonical_name": ent.canonical_name,
            "aliases": ent.aliases,
            "summary": ent.summary,
            "provenance": ent.provenance,
            "attributes": ent.attributes,
            "register_score": ent.register_score,
            "register_notes": ent.register_notes,
            "register_tags": ent.register_tags,
            "motifs": ent.motifs,
            "narrative_hooks": ent.narrative_hooks,
            "aesthetic_tags": ent.aesthetic_tags,
            "gameplay_inspiration": ent.gameplay_inspiration,
            "embedding": vec,
        },
    )
    rec_id = created["id"] if isinstance(created, dict) else created[0]["id"]
    return _UpsertResult(record=rec_id, created=True)


async def _create_relation(
    db: AsyncSurreal,
    rel: ExtractedRelation,
    name_to_id: dict[str, RecordID],
    console: Console,
) -> bool:
    norm = normalize_predicate(rel.predicate)
    if norm is None:
        if not is_suppressed_predicate(rel.predicate):
            console.print(f"  [yellow]skip relation[/]: unknown predicate {rel.predicate!r}")
        return False
    predicate, invert = norm

    subj_key = rel.subject_name.strip().lower()
    obj_key = rel.object_name.strip().lower()
    if invert:
        subj_key, obj_key = obj_key, subj_key

    subj = name_to_id.get(subj_key)
    obj = name_to_id.get(obj_key)
    if subj is None or obj is None:
        console.print(
            f"  [yellow]skip relation[/]: name not found "
            f"({rel.subject_name!r} -[{rel.predicate}]-> {rel.object_name!r})"
        )
        return False
    await db.query(
        f"RELATE $subj->{predicate}->$obj;",
        {"subj": subj, "obj": obj},
    )
    return True

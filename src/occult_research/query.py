"""Read-side query primitives. Used by both the CLI and the MCP server so the
behavior is identical across surfaces."""

from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Any

from surrealdb import RecordID

from occult_research.config import Settings, get_settings
from occult_research.db import connect
from occult_research.embed import OllamaEmbedder
from occult_research.extract.agent import EDGE_PREDICATES

# Fields returned for display. Skips `embedding` (huge) and `attributes` (mostly empty).
DISPLAY_FIELDS = (
    "id, kind, canonical_name, aliases, summary, provenance, "
    "register_score, register_notes, register_tags, "
    "motifs, narrative_hooks, aesthetic_tags, gameplay_inspiration"
)


# ---------------------------------------------------------------------------
# Semantic search
# ---------------------------------------------------------------------------

async def search_corpus(
    query: str,
    *,
    kind: str | None = None,
    provenance: str | None = None,
    register_min: float | None = None,
    register_max: float | None = None,
    limit: int = 10,
    settings: Settings | None = None,
) -> list[dict]:
    """Semantic search via Ollama embedding + SurrealDB HNSW cosine similarity."""
    cfg = settings or get_settings()
    async with OllamaEmbedder(cfg) as embedder, connect(cfg) as db:
        [vec] = await embedder.embed(query)
        # Over-fetch so post-KNN filters can prune; cap at 100.
        knn_k = min(max(limit * 4, 25), 100)
        where_parts = [f"embedding <|{knn_k},{knn_k * 2}|> $vec"]
        params: dict[str, Any] = {"vec": vec, "limit": limit}
        for field, value in (
            ("kind", kind),
            ("provenance", provenance),
        ):
            if value is not None:
                where_parts.append(f"{field} = ${field}")
                params[field] = value
        if register_min is not None:
            where_parts.append("register_score >= $register_min")
            params["register_min"] = register_min
        if register_max is not None:
            where_parts.append("register_score <= $register_max")
            params["register_max"] = register_max
        where_clause = " AND ".join(where_parts)
        rows = await db.query(
            f"SELECT {DISPLAY_FIELDS}, "
            "vector::similarity::cosine(embedding, $vec) AS score "
            f"FROM entity WHERE {where_clause} "
            "ORDER BY score DESC LIMIT $limit;",
            params,
        )
        return rows or []


# ---------------------------------------------------------------------------
# Entity lookup
# ---------------------------------------------------------------------------

async def get_entity(
    name_or_id: str,
    *,
    settings: Settings | None = None,
) -> dict | None:
    """Resolve by record id (`entity:abc...`), canonical_name, or alias."""
    cfg = settings or get_settings()
    async with connect(cfg) as db:
        if name_or_id.startswith("entity:"):
            rows = await db.query(
                f"SELECT {DISPLAY_FIELDS} FROM type::record('entity', $key);",
                {"key": name_or_id.split(":", 1)[1]},
            )
        else:
            rows = await db.query(
                f"SELECT {DISPLAY_FIELDS} FROM entity "
                "WHERE canonical_name = $name OR aliases ANYINSIDE [$name] "
                "LIMIT 1;",
                {"name": name_or_id},
            )
        if not rows:
            return None
        entity = rows[0]
        entity["neighbors"] = await _fetch_neighbors(db, entity["id"])
        return entity


async def find_neighbors(
    name_or_id: str,
    *,
    predicate: str | None = None,
    direction: str | None = None,
    settings: Settings | None = None,
) -> list[dict]:
    """Graph neighbors of an entity. `direction` ∈ {None, "in", "out"}."""
    cfg = settings or get_settings()
    async with connect(cfg) as db:
        if name_or_id.startswith("entity:"):
            entity_id: RecordID | str = name_or_id
        else:
            rows = await db.query(
                "SELECT id FROM entity "
                "WHERE canonical_name = $name OR aliases ANYINSIDE [$name] LIMIT 1;",
                {"name": name_or_id},
            )
            if not rows:
                return []
            entity_id = rows[0]["id"]
        return await _fetch_neighbors(db, entity_id, predicate=predicate, direction=direction)


async def _fetch_neighbors(
    db,
    entity_id,
    *,
    predicate: str | None = None,
    direction: str | None = None,
) -> list[dict]:
    """Iterate edge tables and collect neighbors. Loops over predicates rather
    than using one big graph query — clearer and queries are cheap on this corpus."""
    predicates = [predicate] if predicate else sorted(EDGE_PREDICATES)
    out: list[dict] = []
    for p in predicates:
        if direction in (None, "out"):
            rows = await db.query(
                f"SELECT id, in, out, out.canonical_name AS other_name, "
                f"out.kind AS other_kind FROM {p} WHERE in = $id;",
                {"id": entity_id},
            )
            for r in rows:
                out.append(
                    {
                        "predicate": p,
                        "direction": "out",
                        "other_id": str(r["out"]),
                        "other_name": r.get("other_name"),
                        "other_kind": r.get("other_kind"),
                    }
                )
        if direction in (None, "in"):
            rows = await db.query(
                f"SELECT id, in, out, in.canonical_name AS other_name, "
                f"in.kind AS other_kind FROM {p} WHERE out = $id;",
                {"id": entity_id},
            )
            for r in rows:
                out.append(
                    {
                        "predicate": p,
                        "direction": "in",
                        "other_id": str(r["in"]),
                        "other_name": r.get("other_name"),
                        "other_kind": r.get("other_kind"),
                    }
                )
    return out


# ---------------------------------------------------------------------------
# Structured filter
# ---------------------------------------------------------------------------

async def filter_entities(
    *,
    kind: str | None = None,
    provenance: str | None = None,
    tag: str | None = None,
    motif: str | None = None,
    aesthetic: str | None = None,
    register_min: float | None = None,
    register_max: float | None = None,
    limit: int = 20,
    order: str = "canonical_name",
    settings: Settings | None = None,
) -> list[dict]:
    """Structured filter, no embedding. All criteria AND together."""
    cfg = settings or get_settings()
    where, params = _build_filter(
        kind=kind,
        provenance=provenance,
        tag=tag,
        motif=motif,
        aesthetic=aesthetic,
        register_min=register_min,
        register_max=register_max,
    )
    params["limit"] = limit
    where_clause = " AND ".join(where) if where else "true"
    async with connect(cfg) as db:
        rows = await db.query(
            f"SELECT {DISPLAY_FIELDS} FROM entity "
            f"WHERE {where_clause} ORDER BY {order} LIMIT $limit;",
            params,
        )
        return rows or []


async def random_sample(
    *,
    n: int = 3,
    kind: str | None = None,
    provenance: str | None = None,
    tag: str | None = None,
    motif: str | None = None,
    aesthetic: str | None = None,
    register_min: float | None = None,
    register_max: float | None = None,
    settings: Settings | None = None,
) -> list[dict]:
    """Random N entities matching optional filters — inspiration draw."""
    return await filter_entities(
        kind=kind,
        provenance=provenance,
        tag=tag,
        motif=motif,
        aesthetic=aesthetic,
        register_min=register_min,
        register_max=register_max,
        limit=n,
        order="rand()",
        settings=settings,
    )


# ---------------------------------------------------------------------------
# Aggregations / corpus-level summaries
# ---------------------------------------------------------------------------

async def prominence(
    *,
    kind: str | None = None,
    provenance: str | None = None,
    limit: int = 10,
    by: str = "combined",
    settings: Settings | None = None,
) -> list[dict]:
    """Rank entities by connectivity. `by` ∈ {'mentions','connections','combined'}.
    `mentions` = source_document → entity references. `connections` = entity → entity edges
    across all predicates (in + out). `combined` is their sum."""
    if by not in ("mentions", "connections", "combined"):
        raise ValueError(f"invalid by={by!r}; expected mentions|connections|combined")

    cfg = settings or get_settings()
    async with connect(cfg) as db:
        mention_counts: Counter[str] = Counter()
        if by in ("mentions", "combined"):
            rows = await db.query("SELECT out FROM mentions;")
            for r in rows or []:
                mention_counts[str(r["out"])] += 1

        edge_counts: Counter[str] = Counter()
        if by in ("connections", "combined"):
            for predicate in sorted(EDGE_PREDICATES):
                rows = await db.query(f"SELECT in, out FROM {predicate};")
                for r in rows or []:
                    edge_counts[str(r["in"])] += 1
                    edge_counts[str(r["out"])] += 1

        if by == "mentions":
            total = mention_counts
        elif by == "connections":
            total = edge_counts
        else:
            total = Counter()
            for k, v in mention_counts.items():
                total[k] += v
            for k, v in edge_counts.items():
                total[k] += v

        if kind or provenance:
            valid_ids = await _entity_ids_matching(db, kind=kind, provenance=provenance)
            total = Counter({k: v for k, v in total.items() if k in valid_ids})

        top_ids = [eid for eid, _ in total.most_common(limit)]
        results: list[dict] = []
        for eid in top_ids:
            row = await _fetch_entity_by_id(db, eid)
            if row is None:
                continue
            row["mentions"] = mention_counts.get(eid, 0)
            row["connections"] = edge_counts.get(eid, 0)
            row["score"] = total.get(eid, 0)
            results.append(row)
        return results


async def overlap(
    names: list[str],
    *,
    limit: int = 30,
    settings: Settings | None = None,
) -> list[dict]:
    """Entities that are graph-neighbors of ALL of the named entities — i.e. shared
    connections. Use to ask 'what do Hermeticism and Thelema have in common?'"""
    if len(names) < 2:
        raise ValueError("overlap needs at least two entity names")

    neighbor_sets: list[set[str]] = []
    for name in names:
        nbrs = await find_neighbors(name, settings=settings)
        neighbor_sets.append({n["other_id"] for n in nbrs if n.get("other_id")})
        if not neighbor_sets[-1]:
            return []  # one of the names had no neighbors → no shared anything

    shared = set.intersection(*neighbor_sets)
    if not shared:
        return []

    cfg = settings or get_settings()
    async with connect(cfg) as db:
        rows: list[dict] = []
        for eid in sorted(shared):
            row = await _fetch_entity_by_id(db, eid)
            if row is not None:
                rows.append(row)
                if len(rows) >= limit:
                    break
        return rows


async def cooccurrence(
    *,
    kind: str | None = None,
    provenance: str | None = None,
    limit: int = 10,
    settings: Settings | None = None,
) -> list[dict]:
    """Top entity pairs ranked by number of shared source documents.
    Each result is {'entity_a': {...}, 'entity_b': {...}, 'shared_sources': N}."""
    cfg = settings or get_settings()
    async with connect(cfg) as db:
        mentions = await db.query("SELECT in, out FROM mentions;")
        source_to_entities: dict[str, list[str]] = {}
        for r in mentions or []:
            source_to_entities.setdefault(str(r["in"]), []).append(str(r["out"]))

        valid_ids: set[str] | None = None
        if kind or provenance:
            valid_ids = await _entity_ids_matching(db, kind=kind, provenance=provenance)

        pair_counts: Counter[tuple[str, str]] = Counter()
        for eids in source_to_entities.values():
            unique = set(eids)
            if valid_ids is not None:
                unique &= valid_ids
            for a, b in combinations(sorted(unique), 2):
                pair_counts[(a, b)] += 1

        top_pairs = pair_counts.most_common(limit)
        if not top_pairs:
            return []

        all_ids = {eid for pair, _ in top_pairs for eid in pair}
        details: dict[str, dict] = {}
        for eid in all_ids:
            row = await _fetch_entity_brief(db, eid)
            if row is not None:
                details[eid] = row

        results: list[dict] = []
        for (a, b), count in top_pairs:
            results.append(
                {
                    "entity_a": details.get(a, {"id": a, "canonical_name": "?"}),
                    "entity_b": details.get(b, {"id": b, "canonical_name": "?"}),
                    "shared_sources": count,
                }
            )
        return results


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

async def _entity_ids_matching(
    db, *, kind: str | None = None, provenance: str | None = None
) -> set[str]:
    where: list[str] = []
    params: dict[str, Any] = {}
    if kind:
        where.append("kind = $kind")
        params["kind"] = kind
    if provenance:
        where.append("provenance = $provenance")
        params["provenance"] = provenance
    rows = await db.query(
        f"SELECT id FROM entity WHERE {' AND '.join(where)};",
        params,
    )
    return {str(r["id"]) for r in rows or []}


async def _fetch_entity_by_id(db, id_str: str) -> dict | None:
    if not id_str.startswith("entity:"):
        return None
    _, key = id_str.split(":", 1)
    rows = await db.query(
        f"SELECT {DISPLAY_FIELDS} FROM type::record('entity', $k);",
        {"k": key},
    )
    return rows[0] if rows else None


async def _fetch_entity_brief(db, id_str: str) -> dict | None:
    if not id_str.startswith("entity:"):
        return None
    _, key = id_str.split(":", 1)
    rows = await db.query(
        "SELECT id, canonical_name, kind, provenance, register_score "
        "FROM type::record('entity', $k);",
        {"k": key},
    )
    return rows[0] if rows else None


def _build_filter(**kw) -> tuple[list[str], dict[str, Any]]:
    where: list[str] = []
    params: dict[str, Any] = {}
    if kw.get("kind"):
        where.append("kind = $kind")
        params["kind"] = kw["kind"]
    if kw.get("provenance"):
        where.append("provenance = $provenance")
        params["provenance"] = kw["provenance"]
    if kw.get("tag"):
        where.append("$tag IN register_tags")
        params["tag"] = kw["tag"]
    if kw.get("motif"):
        where.append("$motif IN motifs")
        params["motif"] = kw["motif"]
    if kw.get("aesthetic"):
        where.append("$aesthetic IN aesthetic_tags")
        params["aesthetic"] = kw["aesthetic"]
    if kw.get("register_min") is not None:
        where.append("register_score >= $register_min")
        params["register_min"] = kw["register_min"]
    if kw.get("register_max") is not None:
        where.append("register_score <= $register_max")
        params["register_max"] = kw["register_max"]
    return where, params

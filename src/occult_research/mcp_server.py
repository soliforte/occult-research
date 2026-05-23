"""MCP server exposing the corpus as tools for claude.ai / Claude Code.

Run with `uv run python -m occult_research mcp` (stdio). Add a corresponding
entry to your MCP host config and the tools become available in chat:

    {
      "mcpServers": {
        "occult-research": {
          "command": "uv",
          "args": [
            "--directory", "C:\\\\Users\\\\regin\\\\Documents\\\\dev\\\\occult-research",
            "run", "python", "-m", "occult_research", "mcp"
          ]
        }
      }
    }
"""

from mcp.server.fastmcp import FastMCP

from occult_research import query
from occult_research.formatting import (
    format_cooccurrence,
    format_entity_full,
    format_neighbors,
    format_prominence,
    format_results,
)

mcp = FastMCP("occult-research")


@mcp.tool()
async def search(
    query_text: str,
    kind: str | None = None,
    provenance: str | None = None,
    register_min: float | None = None,
    register_max: float | None = None,
    limit: int = 10,
) -> str:
    """Semantic search across the corpus by natural-language query.

    Returns matching entities ranked by embedding cosine similarity. Use
    optional filters to narrow:
      - kind: figure | deity | symbol | ritual | tradition | term | text | place | substance | phenomenon
      - provenance: factual | fictional | syncretic
      - register_min / register_max: 0.0 (mythic / revelatory) to 1.0 (grounded / empirical)
      - limit: max results (default 10)
    """
    rows = await query.search_corpus(
        query_text,
        kind=kind,
        provenance=provenance,
        register_min=register_min,
        register_max=register_max,
        limit=limit,
    )
    return format_results(rows)


@mcp.tool()
async def show(name_or_id: str) -> str:
    """Fetch full details for one entity (canonical name, alias, or `entity:<id>`).
    Includes graph neighbors."""
    e = await query.get_entity(name_or_id)
    if e is None:
        return f"No entity matching {name_or_id!r}."
    return format_entity_full(e)


@mcp.tool()
async def neighbors(
    name_or_id: str,
    predicate: str | None = None,
    direction: str | None = None,
) -> str:
    """Graph neighbors of an entity.

    `predicate` filters by edge type (founded, symbolized_by, used_in, ...).
    `direction` is "in", "out", or omitted for both.
    """
    rows = await query.find_neighbors(
        name_or_id, predicate=predicate, direction=direction
    )
    return format_neighbors(rows)


@mcp.tool()
async def filter(
    kind: str | None = None,
    provenance: str | None = None,
    tag: str | None = None,
    motif: str | None = None,
    aesthetic: str | None = None,
    register_min: float | None = None,
    register_max: float | None = None,
    limit: int = 20,
) -> str:
    """Structured filter, no embedding search. Combine any criteria; AND together.

    Example call (in chat): filter(kind="deity", aesthetic="chthonic", register_max=0.3)
    """
    rows = await query.filter_entities(
        kind=kind,
        provenance=provenance,
        tag=tag,
        motif=motif,
        aesthetic=aesthetic,
        register_min=register_min,
        register_max=register_max,
        limit=limit,
    )
    return format_results(rows)


@mcp.tool()
async def sample(
    n: int = 3,
    kind: str | None = None,
    provenance: str | None = None,
    tag: str | None = None,
    motif: str | None = None,
    aesthetic: str | None = None,
    register_min: float | None = None,
    register_max: float | None = None,
) -> str:
    """Random N entities matching optional filters. For inspiration draws."""
    rows = await query.random_sample(
        n=n,
        kind=kind,
        provenance=provenance,
        tag=tag,
        motif=motif,
        aesthetic=aesthetic,
        register_min=register_min,
        register_max=register_max,
    )
    return format_results(rows)


@mcp.tool()
async def prominence(
    kind: str | None = None,
    provenance: str | None = None,
    by: str = "combined",
    limit: int = 10,
) -> str:
    """Most prominent entities in the corpus, ranked by connectivity.

    `by` chooses the metric:
      - "mentions": how many source documents reference this entity
      - "connections": graph degree (incoming + outgoing entity-entity edges)
      - "combined": sum of both (default)

    Use this to answer "who/what is most discussed?", "the biggest deities", "the
    most-cited fringe-science topics", etc.
    """
    rows = await query.prominence(
        kind=kind, provenance=provenance, by=by, limit=limit
    )
    return format_prominence(rows)


@mcp.tool()
async def overlap(names: list[str], limit: int = 30) -> str:
    """Entities connected to ALL of the given entities — their shared neighbors.

    Pass two or more canonical names (or aliases). Use this to ask things like
    "what do Hermeticism and Thelema have in common?" or to find the figures /
    symbols / texts that bridge multiple traditions.
    """
    rows = await query.overlap(names, limit=limit)
    return format_results(rows)


@mcp.tool()
async def cooccurrence(
    kind: str | None = None,
    provenance: str | None = None,
    limit: int = 10,
) -> str:
    """Top entity pairs ranked by number of shared source documents.

    Surfaces "topics that show up together" at corpus scale — a different lens
    than `overlap`, which traverses the explicit graph. cooccurrence is implicit:
    if two entities are routinely mentioned by the same articles, that's a signal.
    """
    rows = await query.cooccurrence(kind=kind, provenance=provenance, limit=limit)
    return format_cooccurrence(rows)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

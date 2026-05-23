import asyncio
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from occult_research import query as q
from occult_research.config import get_settings
from occult_research.db import connect
from occult_research.embed import OllamaEmbedder
from occult_research.formatting import (
    format_cooccurrence,
    format_entity_full,
    format_neighbors,
    format_prominence,
    format_results,
)
from occult_research.ingest.pipeline import ingest_url
from occult_research.ingest.sources import load_allowlist
from occult_research.inspect import inspect_corpus
from occult_research.schema.migrations import apply_migrations

app = typer.Typer(no_args_is_help=True, add_completion=False)
console = Console()


@app.command()
def check() -> None:
    """Smoke-test config, SurrealDB connection, and Ollama embeddings."""
    asyncio.run(_check())


async def _check() -> None:
    cfg = get_settings()

    table = Table(title="occult-research — environment", show_header=False)
    table.add_row("SurrealDB URL", cfg.surreal_url)
    table.add_row("Namespace / DB", f"{cfg.surreal_namespace} / {cfg.surreal_database}")
    table.add_row("Ollama URL", cfg.ollama_url)
    table.add_row("Embed model", f"{cfg.ollama_embed_model} (dim={cfg.ollama_embed_dim})")
    console.print(table)

    console.print("[bold]Testing SurrealDB...[/]")
    async with connect(cfg) as db:
        info = await db.query("INFO FOR DB;")
        console.print("  connected, INFO FOR DB returned:", type(info).__name__)

    console.print("[bold]Testing Ollama embeddings...[/]")
    async with OllamaEmbedder(cfg) as embedder:
        vectors = await embedder.embed("the cup, the wand, the sword, the disk")
        console.print(f"  ok — got {len(vectors)} vector(s) of dim {len(vectors[0])}")

    console.print("[green]All checks passed.[/]")


@app.command()
def migrate() -> None:
    """Apply .surql schema migrations to the configured database."""
    asyncio.run(_migrate())


async def _migrate() -> None:
    async with connect() as db:
        applied = await apply_migrations(db)
        for name in applied:
            console.print(f"  applied [cyan]{name}[/]")
        if not applied:
            console.print("[yellow]No new migrations.[/]")


@app.command()
def ingest(
    url: str,
    update: bool = typer.Option(
        False, "--update", help="Re-scrape via Firecrawl and replace the cached markdown."
    ),
) -> None:
    """Scrape a URL (or use cached markdown if already ingested), extract entities, and persist."""
    asyncio.run(ingest_url(url, update=update, console=console))


@app.command(name="ingest-batch")
def ingest_batch(
    file: Path | None = typer.Argument(
        None,
        help="Text file with one URL per line (# for comments). Mutually exclusive with --seeds.",
    ),
    seeds: bool = typer.Option(
        False,
        "--seeds",
        help="Ingest English Wikipedia URLs derived from sources.yml seed_topics.",
    ),
    stop_on_error: bool = typer.Option(
        False,
        "--stop-on-error",
        help="Abort the batch on the first failure (default: log and continue).",
    ),
    update: bool = typer.Option(
        False,
        "--update",
        help="Re-scrape via Firecrawl for each URL, replacing cached markdown.",
    ),
) -> None:
    """Ingest multiple URLs sequentially."""
    asyncio.run(_ingest_batch(file, seeds, stop_on_error, update))


async def _ingest_batch(file: Path | None, seeds: bool, stop_on_error: bool, update: bool) -> None:
    urls = _resolve_batch_urls(file, seeds)
    if not urls:
        console.print("[red]No URLs to ingest. Provide a file or pass --seeds.[/]")
        return
    console.print(f"Ingesting {len(urls)} URL(s) sequentially…")
    success = failed = 0
    for i, url in enumerate(urls, 1):
        console.print(f"\n[bold cyan]({i}/{len(urls)})[/]")
        try:
            await ingest_url(url, update=update, console=console)
            success += 1
        except Exception as e:
            failed += 1
            console.print(f"[red]FAILED[/] {url}: {type(e).__name__}: {e}")
            if stop_on_error:
                console.print("[red]--stop-on-error set; aborting batch.[/]")
                break
    console.print(f"\n[green]Batch done.[/] {success} succeeded, {failed} failed.")


def _resolve_batch_urls(file: Path | None, seeds: bool) -> list[str]:
    if seeds and file is not None:
        raise typer.BadParameter("Pass either a file or --seeds, not both.")
    if seeds:
        allow = load_allowlist()
        topics = [
            *allow.seed_topics.traditions,
            *allow.seed_topics.fringe_science,
            *allow.seed_topics.bridge_topics,
            *allow.seed_topics.divination,
            *allow.seed_topics.fiction,
        ]
        return [f"https://en.wikipedia.org/wiki/{t.replace(' ', '_')}" for t in topics]
    if file is not None:
        return [
            line.strip()
            for line in file.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    return []


@app.command()
def inspect() -> None:
    """Print corpus stats: counts by kind, top tags, relations, recent merges."""
    asyncio.run(inspect_corpus(console))


# ---------------------------------------------------------------------------
# Query commands
# ---------------------------------------------------------------------------

@app.command()
def search(
    query: str = typer.Argument(..., help="Natural-language query."),
    kind: str | None = typer.Option(None, "--kind"),
    provenance: str | None = typer.Option(None, "--provenance"),
    register_min: float | None = typer.Option(None, "--reg-min"),
    register_max: float | None = typer.Option(None, "--reg-max"),
    limit: int = typer.Option(10, "--limit", "-n"),
) -> None:
    """Semantic search across the corpus."""
    rows = asyncio.run(
        q.search_corpus(
            query,
            kind=kind,
            provenance=provenance,
            register_min=register_min,
            register_max=register_max,
            limit=limit,
        )
    )
    console.print(format_results(rows))


@app.command()
def show(name_or_id: str) -> None:
    """Show full details for an entity by name, alias, or record id."""
    e = asyncio.run(q.get_entity(name_or_id))
    if e is None:
        console.print(f"[yellow]No entity matching[/] {name_or_id!r}")
        return
    console.print(format_entity_full(e))


@app.command()
def neighbors(
    name_or_id: str,
    predicate: str | None = typer.Option(None, "--predicate"),
    direction: str | None = typer.Option(None, "--direction", help="in|out|both (default both)"),
) -> None:
    """List graph neighbors for an entity."""
    rows = asyncio.run(
        q.find_neighbors(name_or_id, predicate=predicate, direction=direction)
    )
    console.print(format_neighbors(rows))


@app.command(name="filter")
def filter_cmd(
    kind: str | None = typer.Option(None, "--kind"),
    provenance: str | None = typer.Option(None, "--provenance"),
    tag: str | None = typer.Option(None, "--tag"),
    motif: str | None = typer.Option(None, "--motif"),
    aesthetic: str | None = typer.Option(None, "--aesthetic"),
    register_min: float | None = typer.Option(None, "--reg-min"),
    register_max: float | None = typer.Option(None, "--reg-max"),
    limit: int = typer.Option(20, "--limit", "-n"),
) -> None:
    """Structured filter; no embedding search."""
    rows = asyncio.run(
        q.filter_entities(
            kind=kind,
            provenance=provenance,
            tag=tag,
            motif=motif,
            aesthetic=aesthetic,
            register_min=register_min,
            register_max=register_max,
            limit=limit,
        )
    )
    console.print(format_results(rows))


@app.command()
def sample(
    n: int = typer.Option(3, "--n", "-n"),
    kind: str | None = typer.Option(None, "--kind"),
    provenance: str | None = typer.Option(None, "--provenance"),
    aesthetic: str | None = typer.Option(None, "--aesthetic"),
    tag: str | None = typer.Option(None, "--tag"),
    motif: str | None = typer.Option(None, "--motif"),
    register_min: float | None = typer.Option(None, "--reg-min"),
    register_max: float | None = typer.Option(None, "--reg-max"),
) -> None:
    """Random sample of N entities matching optional filters."""
    rows = asyncio.run(
        q.random_sample(
            n=n,
            kind=kind,
            provenance=provenance,
            tag=tag,
            motif=motif,
            aesthetic=aesthetic,
            register_min=register_min,
            register_max=register_max,
        )
    )
    console.print(format_results(rows))


@app.command()
def prominence(
    kind: str | None = typer.Option(None, "--kind"),
    provenance: str | None = typer.Option(None, "--provenance"),
    by: str = typer.Option("combined", "--by", help="mentions | connections | combined"),
    limit: int = typer.Option(10, "--limit", "-n"),
) -> None:
    """Most-cited / most-connected entities in the corpus."""
    rows = asyncio.run(
        q.prominence(kind=kind, provenance=provenance, by=by, limit=limit)
    )
    console.print(format_prominence(rows))


@app.command()
def overlap(
    names: list[str] = typer.Argument(..., help="Two or more canonical names or aliases."),
    limit: int = typer.Option(30, "--limit", "-n"),
) -> None:
    """Entities connected to ALL of the given entities — shared neighbors."""
    rows = asyncio.run(q.overlap(names, limit=limit))
    console.print(format_results(rows))


@app.command()
def cooccurrence(
    kind: str | None = typer.Option(None, "--kind"),
    provenance: str | None = typer.Option(None, "--provenance"),
    limit: int = typer.Option(10, "--limit", "-n"),
) -> None:
    """Top entity pairs by number of shared source documents."""
    rows = asyncio.run(q.cooccurrence(kind=kind, provenance=provenance, limit=limit))
    console.print(format_cooccurrence(rows))


@app.command()
def mcp() -> None:
    """Run the corpus as an MCP stdio server (for claude.ai / Claude Code)."""
    from occult_research.mcp_server import main as mcp_main
    mcp_main()


if __name__ == "__main__":
    app()

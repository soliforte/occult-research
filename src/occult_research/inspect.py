from collections import Counter

from rich.console import Console
from rich.table import Table

from occult_research.config import Settings, get_settings
from occult_research.db import connect
from occult_research.extract.agent import EDGE_PREDICATES


async def inspect_corpus(console: Console, settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    async with connect(cfg) as db:
        src_total = await _scalar_count(db, "source_document")
        ent_total = await _scalar_count(db, "entity")
        mentions_total = await _scalar_count(db, "mentions")
        merge_total = await _scalar_count(db, "merge_audit")

        ent_by_kind = await db.query(
            "SELECT kind, count() AS n FROM entity GROUP BY kind ORDER BY n DESC;"
        )
        ent_by_provenance = await db.query(
            "SELECT provenance, count() AS n FROM entity GROUP BY provenance ORDER BY n DESC;"
        )
        domains = await db.query(
            "SELECT domain, count() AS n FROM source_document GROUP BY domain ORDER BY n DESC LIMIT 10;"
        )

        relation_counts: list[tuple[str, int]] = []
        for predicate in sorted(EDGE_PREDICATES):
            n = await _scalar_count(db, predicate)
            if n:
                relation_counts.append((predicate, n))

        register_counter: Counter[str] = Counter()
        aesthetic_counter: Counter[str] = Counter()
        motif_counter: Counter[str] = Counter()
        for row in await db.query(
            "SELECT register_tags, aesthetic_tags, motifs FROM entity;"
        ):
            register_counter.update(row.get("register_tags") or [])
            aesthetic_counter.update(row.get("aesthetic_tags") or [])
            motif_counter.update(row.get("motifs") or [])

        merges = await db.query(
            "SELECT absorbed_name, kept, rationale, decided_at "
            "FROM merge_audit ORDER BY decided_at DESC LIMIT 5;"
        )

    summary = Table(title="Corpus summary", show_header=False)
    summary.add_row("Source documents", str(src_total))
    summary.add_row("Entities", str(ent_total))
    summary.add_row("Mentions edges", str(mentions_total))
    summary.add_row("Merge audit rows", str(merge_total))
    console.print(summary)

    _print_kv_table(console, "Entities by kind", ent_by_kind, "kind", "n")
    _print_kv_table(console, "Entities by provenance", ent_by_provenance, "provenance", "n")
    _print_kv_table(console, "Top source domains", domains, "domain", "n")
    _print_pairs(console, "Relations", relation_counts)
    _print_counter(console, "Top register tags", register_counter)
    _print_counter(console, "Top aesthetic tags", aesthetic_counter)
    _print_counter(console, "Top motifs", motif_counter)

    if merges:
        t = Table(title="Recent merges (5)")
        t.add_column("absorbed_name")
        t.add_column("kept")
        t.add_column("rationale")
        for m in merges:
            t.add_row(m["absorbed_name"], str(m["kept"]), m["rationale"])
        console.print(t)


async def _scalar_count(db, table: str) -> int:
    rows = await db.query(f"SELECT count() AS n FROM {table} GROUP ALL;")
    if not rows:
        return 0
    return int(rows[0].get("n") or 0)


def _print_kv_table(
    console: Console, title: str, rows: list[dict], key_col: str, count_col: str
) -> None:
    if not rows:
        return
    t = Table(title=title)
    t.add_column(key_col)
    t.add_column("count", justify="right")
    for r in rows:
        t.add_row(str(r[key_col]), str(r[count_col]))
    console.print(t)


def _print_pairs(console: Console, title: str, pairs: list[tuple[str, int]]) -> None:
    if not pairs:
        return
    t = Table(title=title)
    t.add_column("predicate")
    t.add_column("count", justify="right")
    for k, n in pairs:
        t.add_row(k, str(n))
    console.print(t)


def _print_counter(console: Console, title: str, counter: Counter[str], top: int = 10) -> None:
    if not counter:
        return
    t = Table(title=f"{title} (top {top})")
    t.add_column("value")
    t.add_column("count", justify="right")
    for v, n in counter.most_common(top):
        t.add_row(v, str(n))
    console.print(t)

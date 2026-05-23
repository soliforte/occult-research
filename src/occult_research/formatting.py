"""Compact string formatters shared by the CLI and the MCP server."""

from typing import Any


def format_entity_brief(e: dict[str, Any]) -> str:
    """One-line-plus summary line: `[kind/provenance r=0.42] Name — short summary`."""
    score = e.get("register_score")
    score_s = f"r={score:.2f}" if score is not None else "r=?"
    cosine = e.get("score")
    cos_s = f"  sim={cosine:.3f}" if cosine is not None else ""
    summary = (e.get("summary") or "").strip().replace("\n", " ")
    if len(summary) > 240:
        summary = summary[:237] + "…"
    aliases = e.get("aliases") or []
    alias_s = f"  aliases: {', '.join(aliases)}" if aliases else ""
    return (
        f"[{e.get('kind')}/{e.get('provenance')} {score_s}{cos_s}] "
        f"{e.get('canonical_name')}{alias_s}\n"
        f"  {summary}"
    )


def format_entity_full(e: dict[str, Any]) -> str:
    parts: list[str] = [format_entity_brief(e)]
    for label, key in (
        ("register_notes", "register_notes"),
        ("gameplay_inspiration", "gameplay_inspiration"),
    ):
        v = e.get(key)
        if v:
            parts.append(f"  {label}: {v}")
    for label, key in (
        ("register_tags", "register_tags"),
        ("aesthetic_tags", "aesthetic_tags"),
        ("motifs", "motifs"),
        ("narrative_hooks", "narrative_hooks"),
    ):
        vs = e.get(key)
        if vs:
            parts.append(f"  {label}: {', '.join(vs)}")
    if e.get("neighbors"):
        parts.append("  neighbors:")
        for n in e["neighbors"][:30]:
            arrow = "->" if n["direction"] == "out" else "<-"
            parts.append(
                f"    {arrow}{n['predicate']}{arrow} "
                f"{n.get('other_name')} ({n.get('other_kind')})"
            )
        if len(e["neighbors"]) > 30:
            parts.append(f"    ...and {len(e['neighbors']) - 30} more")
    return "\n".join(parts)


def format_results(rows: list[dict]) -> str:
    if not rows:
        return "(no matches)"
    return "\n\n".join(format_entity_brief(r) for r in rows)


def format_neighbors(rows: list[dict]) -> str:
    if not rows:
        return "(no neighbors)"
    lines = []
    for n in rows:
        arrow = "->" if n["direction"] == "out" else "<-"
        lines.append(
            f"{arrow}{n['predicate']}{arrow} "
            f"{n.get('other_name')} ({n.get('other_kind')})"
        )
    return "\n".join(lines)


def format_prominence(rows: list[dict]) -> str:
    if not rows:
        return "(no data)"
    lines: list[str] = []
    for i, e in enumerate(rows, 1):
        score = e.get("score", 0)
        m = e.get("mentions", 0)
        c = e.get("connections", 0)
        lines.append(
            f"{i:>2}. [{e.get('kind')}/{e.get('provenance')}] "
            f"{e.get('canonical_name')}  "
            f"— {score} total ({m} mentions, {c} connections)"
        )
        summary = (e.get("summary") or "").strip().replace("\n", " ")
        if summary:
            if len(summary) > 200:
                summary = summary[:197] + "…"
            lines.append(f"      {summary}")
    return "\n".join(lines)


def format_cooccurrence(rows: list[dict]) -> str:
    if not rows:
        return "(no data)"
    lines: list[str] = []
    for i, r in enumerate(rows, 1):
        a, b = r["entity_a"], r["entity_b"]
        lines.append(
            f"{i:>2}. {a.get('canonical_name')} ({a.get('kind')}) "
            f"<-> {b.get('canonical_name')} ({b.get('kind')}) "
            f"— shared in {r['shared_sources']} source(s)"
        )
    return "\n".join(lines)

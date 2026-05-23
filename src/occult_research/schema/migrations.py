from importlib.resources import files
from pathlib import Path

from surrealdb import AsyncSurreal

MIGRATIONS_PKG = "occult_research.schema.surql"


async def _ensure_migrations_table(db: AsyncSurreal) -> None:
    await db.query(
        """
        DEFINE TABLE IF NOT EXISTS schema_migration SCHEMAFULL;
        DEFINE FIELD IF NOT EXISTS name       ON schema_migration TYPE string;
        DEFINE FIELD IF NOT EXISTS applied_at ON schema_migration TYPE datetime DEFAULT time::now();
        DEFINE INDEX IF NOT EXISTS uniq_name ON schema_migration FIELDS name UNIQUE;
        """
    )


async def _already_applied(db: AsyncSurreal) -> set[str]:
    rows = await db.query("SELECT name FROM schema_migration;")
    if not rows:
        return set()
    return {r["name"] for r in rows}


def _migration_files() -> list[tuple[str, str]]:
    pkg = files(MIGRATIONS_PKG)
    out: list[tuple[str, str]] = []
    for entry in sorted(pkg.iterdir(), key=lambda p: p.name):
        if entry.name.endswith(".surql"):
            out.append((entry.name, entry.read_text(encoding="utf-8")))
    return out


async def apply_migrations(db: AsyncSurreal) -> list[str]:
    """Apply any .surql files under schema/surql/ that haven't been applied yet.
    Returns the names that were applied this run."""
    await _ensure_migrations_table(db)
    seen = await _already_applied(db)
    applied: list[str] = []
    for name, body in _migration_files():
        if name in seen:
            continue
        await db.query(body)
        await db.create("schema_migration", {"name": name})
        applied.append(name)
    return applied


def list_migrations() -> list[str]:
    return [name for name, _ in _migration_files()]


if __name__ == "__main__":
    for f in list_migrations():
        print(f)

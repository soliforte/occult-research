# occult-research

A Python pipeline that harvests freely-available material on occult traditions, religions, and fringe science (Firecrawl), loads it into SurrealDB Cloud with embeddings from local Ollama, and tags entities along a mythic ↔ grounded register. The corpus is **inspiration material for game design** — see [PLAN.md](PLAN.md) for the full design.

## Quick start

```powershell
# 1. Install uv if you don't have it: https://docs.astral.sh/uv/
uv sync

# 2. Copy and fill the env
copy .env.example .env

# 3. Verify Ollama has the embedding model
ollama pull mxbai-embed-large

# 4. Smoke test config + connections
uv run python -m occult_research check
```

## Layout

- `PLAN.md` — design doc and decisions log.
- `src/occult_research/` — Python package.
  - `config.py` — env-driven settings (pydantic-settings).
  - `db.py` — SurrealDB Cloud connection helper.
  - `embed.py` — Ollama embedding client.
  - `ingest/` — Firecrawl wrappers and source-allowlist parsing.
  - `extract/` — pydantic-ai extraction agent (Phase 3).
  - `schema/` — Pydantic models, .surql migrations, and the runner that applies them.
- `sources.yml` — allowlisted source domains, per-source rate limits, license notes.
- `tests/` — pytest suite.

## MCP server (Claude Code)

The corpus exposes itself as an MCP server with eight tools (`search`, `show`, `neighbors`, `filter`, `sample`, `prominence`, `overlap`, `cooccurrence`). After `uv sync`, register it with your local Claude Code:

```powershell
claude mcp add occult-research --scope project -- uv --directory <absolute path to this clone> run python -m occult_research mcp
```

That writes a `.mcp.json` (gitignored — the directory path is per-clone). Exit and restart Claude Code; approve the project's MCP servers on next launch. `/mcp` inside a session shows status.

## Status

Phase 0 — scaffold. Phases 1-5 partially implemented. See [PLAN.md](PLAN.md#phases).

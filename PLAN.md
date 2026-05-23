# Occult / Fringe Research Corpus — Plan

A Python pipeline that uses **Firecrawl** to harvest content on occult traditions, religions, and fringe science from freely available sources, then loads it into **SurrealDB** with embeddings for semantic exploration. Each entity is placed on a **spiritual ↔ science** register to make it easy to pull material in the right tone for a given game context.

**Purpose: this is inspiration material for game design.** The goal is to mine mythology, ritual, symbolism, and fringe-science aesthetics for gameplay elements — factions, items, lore, mechanics, atmospheres. It is *not* an effort to evaluate the truth of any tradition or belief, and the database should not be written as if it were. Capture what's *evocative* and *usable*, not what's "real."

**Scope rules**
- Public-domain / CC-licensed / openly-published sources only (sacred-texts.com, Wikipedia, arXiv, PubMed open-access, Wikisource, Project Gutenberg, Internet Archive open texts, university OA repos, Theosophical Society public archives, etc.).
- **Scientology is out of scope.** The org is litigious about reproduction of its texts — legal risk with no creative upside that isn't already covered by other sci-fi-flavored traditions.
- Descriptive framing only. Record what traditions *do* and *depict* and what motifs they carry. No editorializing in either direction (no debunking, no endorsement).

---

## The spectrum (a creative register, not a truth claim)

A single float `register_score` per entity — a tonal axis from "mystical / revelatory" (0.0) to "grounded / empirical" (1.0). Useful for picking the right material when a game needs a specific *feel*: a mystery cult vs a research lab, a relic vs a prototype, an oracle vs an analyst.

| Score | Register | Example flavor |
|-------|----------|----------------|
| 0.0   | Pure mythic / revelatory                          | Trinitarian angelology, Kabbalistic emanations, Norse cosmology |
| 0.25  | Lived ritual practice with esoteric mechanism     | Tarot, astrology, ceremonial magick, ifá divination |
| 0.5   | Bridge / weird-science territory                  | Parapsychology, NDEs, remote viewing programs, orgone |
| 0.75  | Studied phenomena with partial mechanistic story  | Psychedelic neuroscience, hypnosis, biofeedback, dream research |
| 1.0   | Hard science framing                              | Pharmacology of psilocybin, EEG signatures, neurochemistry |

Store the score alongside a `register_notes` string and a tag set like `mythic`, `ritual`, `experiential`, `clinical`, `apocryphal`, `cosmological`, `body-horror`, `transcendent`. **Multi-register entries are encouraged** — ayahuasca gets one entry as a sacrament (~0.2) and another as a DMT-delivery vehicle in clinical research (~0.85). The bleed-over is the most game-useful zone.

Also capture, per entity, fields tuned for game-design plundering:
- `motifs[]` — recurring sensory/visual hooks (eyes-in-the-dark, salt circle, fingerless gloves, recursive geometry, the smell of ozone).
- `narrative_hooks[]` — short story-seed sentences ("a society that initiates members by burying them alive for three days").
- `aesthetic_tags[]` — `gothic`, `solar`, `chthonic`, `industrial-occult`, `cosmic-horror`, `pastoral`, `neon-mystic`.
- `gameplay_inspiration` — free-form note on what this could become (item, mechanic, faction trait, setting beat).

---

## Phases

### Phase 0 — Foundations (1–2 days)
- Init repo. Stack locked: **Python 3.11+**, `uv` or `poetry` for deps, `ruff` for lint.
- Core deps: `firecrawl-py`, `surrealdb` (official Python client), `httpx`, `pydantic`, `pydantic-ai` (provider-agnostic LLM interface for the extraction stage), `python-dotenv`, `ollama` (or just `httpx` against the Ollama HTTP API), `rich` for CLI output.
- Verify the local Ollama instance has `mxbai-embed-large` pulled (or chosen alternative); confirm Surreal Cloud connection from the dev box.
- Pick namespace `occult`, database `corpus` on the cloud instance.
- `.env` (see "Configuration" section below).
- Source allowlist file (`sources.yml`) — domains we'll crawl, with per-domain rate limits and license notes.
- Lock embedding model + dimension in config so vectors stay in one space.

### Phase 1 — Schema & seed taxonomy (2–3 days)
- Define SurrealDB tables and graph edges (see "Schema" below).
- Hand-author a seed list (~50 entries) across the major buckets so retrieval and clustering have something to anchor against:
  - **Traditions:** Hermeticism, Thelema, Norse heathenry, Vodou, Tibetan Buddhism, Theosophy, Discordianism, Chaos Magick, Catholic mysticism, Sufism, Kabbalah, Hindu Tantra, Yoruba/Ifá, Druidry, Wicca, Gnosticism…
  - **Fringe science:** parapsychology, psychedelic research, remote viewing programs (Stargate), Kirlian photography, orgone, morphic resonance, panpsychism, cymatics.
  - **Bridge topics:** entheogens, meditation neuroscience, NDE research, sleep paralysis, dreaming traditions.
- Write `epistemic_score` rubric doc so scoring is consistent across sessions.

### Phase 2 — Ingestion pipeline (3–5 days)
- Firecrawl wrappers: `scrape` for single pages, `crawl` for site sections, `map` to enumerate URLs first.
- Per-source adapter modules (Wikipedia is structured, sacred-texts.com is plain HTML, arXiv has metadata API, etc.) — normalize into a common `RawDocument` shape.
- Deduplication on URL + content hash.
- Polite crawling: respect `robots.txt`, per-domain QPS, exponential backoff.
- Store raw markdown + provenance (URL, fetched_at, license, sha256) in `source_document` table before any extraction.

### Phase 3 — Extraction & entity resolution (5–7 days)
- LLM extraction pass over each `source_document` → structured entities (figures, symbols, terms, rituals, traditions, places, texts). Use **pydantic-ai** so the agent + structured-output code is provider-agnostic — same extraction code can run against Anthropic, OpenAI, or a local Ollama gen model by config alone.
- Entity resolution: same deity referenced as "Odin", "Wōden", "Wotan" collapses to one node with `aliases[]`. **Fully automated:** name-normalization heuristics + embedding cosine threshold + LLM tie-breaker for borderline matches. Every merge writes a row to a `merge_audit` table (source ids, scores, decision, rationale) so anything weird can be audited or reverted later — no review queue blocks ingestion.
- Relationship extraction: `(Aleister Crowley) -[founded]-> (Thelema)`, `(Thoth) -[associated_symbol]-> (Ibis)`, `(MAPS) -[studies]-> (MDMA-assisted therapy)`.
- Per-entity register scoring + tagging + motif / narrative-hook extraction (the game-design fields), citing the source documents that informed each.

### Phase 4 — Embeddings & semantic layer (2–3 days)
- Generate embeddings for: entity descriptions, ritual procedures, symbol meanings, motif lists, narrative hooks, and source document chunks (~512 token windows).
- Store in SurrealDB's HNSW vector index. Build a small CLI/notebook for `semantic_search("rituals involving blood and salt", aesthetic="cosmic-horror")`.
- Cluster the entity space and eyeball it against the register scores — useful sanity check that "mythic" stuff actually clusters away from "clinical" stuff.

### Phase 5 — Query & exploration (ongoing)
- Saved queries built around **game-design lookups**, not academic ones:
  - "give me 10 rituals that involve a body of water and a sacrifice"
  - "symbols associated with knowledge but not with light"
  - "figures who could anchor a cult-leader NPC, register ≤ 0.3"
  - "bridge entries between psychedelics and revelation, with strong motifs"
  - "everything tagged `chthonic` + `industrial-occult`"
- Light web UI (later) — for now a Jupyter / CLI front-end is enough.
- Export to graph viz (Cytoscape JSON) and to flat JSON/Markdown "inspiration packs" you can drop into a game design doc.

### Phase 6 — Maintenance
- Re-crawl cadence per source (Wikipedia: monthly; static archives: never).
- Curate as you go — when a query produces gold, save it; when an entry is too thin or too dry to inspire anything, prune or merge it.
- License audit before sharing any data outside personal use.

---

## SurrealDB schema (draft)

SurrealDB is schemaless-by-default but we'll declare schemas where it pays off. Edges are first-class via `RELATE`, which suits this graph-shaped data well.

### Core tables

```surql
-- Every harvested page, before extraction
DEFINE TABLE source_document SCHEMAFULL;
DEFINE FIELD url            ON source_document TYPE string ASSERT string::is::url($value);
DEFINE FIELD title          ON source_document TYPE option<string>;
DEFINE FIELD domain         ON source_document TYPE string;
DEFINE FIELD license        ON source_document TYPE string;        -- "public-domain" | "CC-BY-SA" | "fair-use-quote" | ...
DEFINE FIELD content_md     ON source_document TYPE string;
DEFINE FIELD content_sha256 ON source_document TYPE string;
DEFINE FIELD fetched_at     ON source_document TYPE datetime;
DEFINE FIELD embedding      ON source_document TYPE option<array<float>>;
DEFINE INDEX uniq_url       ON source_document FIELDS url UNIQUE;

-- Polymorphic supertype implemented via a `kind` field on `entity`
DEFINE TABLE entity SCHEMAFULL;
DEFINE FIELD kind                ON entity TYPE string
    ASSERT $value IN ['figure','deity','symbol','ritual','tradition','term','text','place','substance','phenomenon'];
DEFINE FIELD canonical_name      ON entity TYPE string;
DEFINE FIELD aliases             ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD summary             ON entity TYPE string;
DEFINE FIELD attributes          ON entity TYPE object DEFAULT {};   -- kind-specific bag (see below)
DEFINE FIELD register_score      ON entity TYPE float
    ASSERT $value >= 0.0 AND $value <= 1.0;
DEFINE FIELD register_notes      ON entity TYPE string;
DEFINE FIELD register_tags       ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD motifs              ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD narrative_hooks     ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD aesthetic_tags      ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD gameplay_inspiration ON entity TYPE option<string>;
DEFINE FIELD embedding           ON entity TYPE option<array<float>>;
DEFINE FIELD created_at          ON entity TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at          ON entity TYPE datetime DEFAULT time::now();
DEFINE INDEX entity_name         ON entity FIELDS canonical_name, kind UNIQUE;
DEFINE INDEX entity_vec          ON entity FIELDS embedding HNSW DIMENSION 1024;  -- match your embed model
```

`attributes` payloads by kind (illustrative — keep loose; tighten later if needed):

| kind         | suggested attributes |
|--------------|----------------------|
| `figure`     | `lifespan`, `nationality`, `roles[]` (e.g. occultist, scientist, prophet), `affiliations[]` |
| `deity`      | `pantheon`, `domains[]` (war, knowledge), `consorts[]`, `iconography[]` |
| `symbol`     | `geometric_form`, `colors[]`, `historical_first_use`, `appears_in_traditions[]` |
| `ritual`     | `purpose`, `materials[]`, `participants`, `duration`, `phases[]`, `substances_used[]` |
| `tradition`  | `era`, `region`, `lineage_of[]`, `core_texts[]`, `living: bool` |
| `term`       | `language_of_origin`, `literal_translation`, `concept_definition` |
| `text`       | `author_or_attributed`, `composed`, `language`, `canonical_for[]` |
| `place`      | `coordinates`, `still_extant: bool`, `significance` |
| `substance`  | `chemical_class`, `pharmacology`, `traditional_uses[]`, `legal_status_notes` |
| `phenomenon` | `domain` (parapsych, neuro, …), `claimed_effect`, `evidence_status` |

### Relationships (edges)

Use `RELATE` so we can traverse with graph syntax. Define edge tables for the load-bearing predicates rather than one giant `relation` blob — easier indexing and clearer queries.

```
-- examples
RELATE entity:crowley -> founded   -> entity:thelema;
RELATE entity:thoth   -> symbolized_by -> entity:ibis;
RELATE entity:ayahuasca -> used_in -> entity:santo_daime_ceremony;
RELATE entity:santo_daime_ceremony -> belongs_to -> entity:santo_daime;
RELATE entity:dawkins -> critiques -> entity:religion_general;
RELATE entity:maps -> studies -> entity:mdma_therapy;
RELATE source_document:abc -> mentions -> entity:thoth   SET salience = 0.8;
```

Edge tables to define: `founded`, `member_of`, `belongs_to`, `practiced_by`, `originates_in`, `derived_from`, `symbolized_by`, `associated_with`, `used_in`, `appears_in`, `critiques`, `cites`, `studies`, `mentions`. Keep this list small and additive — every new predicate is a maintenance cost.

### Source linkage

Every entity field that came from a document gets a citation row so we can show provenance:

```surql
DEFINE TABLE citation SCHEMAFULL;
DEFINE FIELD entity      ON citation TYPE record<entity>;
DEFINE FIELD source      ON citation TYPE record<source_document>;
DEFINE FIELD field_path  ON citation TYPE string;     -- e.g. "attributes.domains[2]"
DEFINE FIELD excerpt     ON citation TYPE string;     -- short quote backing the claim
DEFINE FIELD added_at    ON citation TYPE datetime DEFAULT time::now();
```

---

## Embeddings — what to use

**Decision: local Ollama, `mxbai-embed-large` (1024 dim).** Free, private, no rate limits, no per-token cost on a corpus that may run to millions of tokens. Lock the model name and dimension in config so vectors stay in one space — switching models later means re-embedding everything.

For reference, the alternatives considered:

| Option | Cost | Notes |
|---|---|---|
| **Ollama + `mxbai-embed-large`** *(picked)* | Free, local | 1024d, strong on English prose. |
| **Ollama + `nomic-embed-text`** | Free, local | 768d alternative if `mxbai` proves heavy. |
| **Voyage AI (`voyage-3-large`)** | ~$0.06–0.18 / M tokens | Anthropic's recommended partner; revisit only if local quality plateaus on a held-out test set. |
| **OpenAI `text-embedding-3-large`** | ~$0.13 / M tokens | Easy if you ever want to A/B. |

**Important note on Anthropic billing:** the Claude.ai chat subscription and the Anthropic API are **separate products with separate billing** — your chat sub does not grant programmatic API access. Anthropic also doesn't ship a first-party embedding model; their docs point at Voyage AI for that. So:

- **Embeddings:** local Ollama, no Anthropic involvement at all.
- **LLM extraction / scoring (Phase 3):** needs a generation model. Options are (a) buy Anthropic API credits at console.anthropic.com and call Claude, (b) use a local Ollama model (`llama3.1`, `qwen2.5`, etc.) for extraction — slower and rougher but free. We can pick this when we hit Phase 3; for the seed-list and schema work it doesn't matter yet.

---

## Configuration — `.env`

```dotenv
# --- SurrealDB (cloud) ---
# Surreal Cloud connection. Use the wss URL from the cloud dashboard.
# Auth is scoped at the DB level — signin() needs all four of user/pass/ns/db.
SURREAL_URL=wss://<your-instance>.surreal.cloud
SURREAL_NAMESPACE=occult
SURREAL_DATABASE=corpus
SURREAL_USER=<db-scoped-user>
SURREAL_PASS=<password>

# --- Ollama (local) ---
OLLAMA_URL=http://localhost:11434
OLLAMA_EMBED_MODEL=mxbai-embed-large
OLLAMA_EMBED_DIM=1024
# Optional: a local generation model for Phase 3 extraction if not using Anthropic API
OLLAMA_GEN_MODEL=llama3.1:8b

# --- Firecrawl ---
FIRECRAWL_API_KEY=<your-key>

# --- Anthropic (only if/when we wire Claude into extraction) ---
# ANTHROPIC_API_KEY=

# --- Misc ---
LOG_LEVEL=INFO
USER_AGENT=occult-research/0.1 (research; contact: ron.thegray@protonmail.com)
```

Commit `.env.example` with placeholders, never the real `.env`. Add `.env` to `.gitignore` from day one.

---

## Open questions to resolve before Phase 2
1. Single SurrealDB database, or separate `raw` and `curated` namespaces on the cloud instance? (Suggest one DB with table-prefix discipline — fewer connection juggles.)
2. Human-in-the-loop on entity merges, or fully automated with an audit log? (Start manual, automate once heuristics earn trust.)
3. Phase 3 generation model: Anthropic API (better extraction, costs money) vs local Ollama gen model (free, rougher)?
4. Multilingual scope — do we ingest non-English primary sources (Sanskrit transliteration, Old Norse, Yoruba) or rely on English translations only? Affects whether `mxbai-embed-large` stays the right call.
5. Is this strictly personal-use, or will the corpus / inspiration packs ever be shared with collaborators? Tightens or loosens the license-tracking requirements.

---

## Things explicitly **not** in scope
- Scientology (legal risk, no research upside).
- Closed proprietary occult orders' initiate-only material (OTO/Golden Dawn graded rituals beyond what's already public-domain via Crowley's published works are fine — private modern materials are not).
- Living-individual personal data beyond what's in published bios.
- Generating new ritual instructions, divinations, or "advice" — this is a corpus and analysis tool, not an oracle.

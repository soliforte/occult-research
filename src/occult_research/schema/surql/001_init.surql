-- 001_init.surql
-- Initial schema for the occult-research corpus.
-- Idempotent: uses IF NOT EXISTS so re-running does not error.

-- ============================================================================
-- source_document: every harvested page, before extraction
-- ============================================================================
DEFINE TABLE IF NOT EXISTS source_document SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS url            ON source_document TYPE string;
DEFINE FIELD IF NOT EXISTS title          ON source_document TYPE option<string>;
DEFINE FIELD IF NOT EXISTS domain         ON source_document TYPE string;
DEFINE FIELD IF NOT EXISTS license        ON source_document TYPE string;
DEFINE FIELD IF NOT EXISTS content_md     ON source_document TYPE string;
DEFINE FIELD IF NOT EXISTS content_sha256 ON source_document TYPE string;
DEFINE FIELD IF NOT EXISTS fetched_at     ON source_document TYPE datetime;
DEFINE FIELD IF NOT EXISTS embedding      ON source_document TYPE option<array<float>>;
DEFINE INDEX IF NOT EXISTS uniq_url       ON source_document FIELDS url UNIQUE;
DEFINE INDEX IF NOT EXISTS source_vec     ON source_document FIELDS embedding HNSW DIMENSION 1024;

-- ============================================================================
-- entity: polymorphic node for figures, deities, symbols, rituals, etc.
-- ============================================================================
DEFINE TABLE IF NOT EXISTS entity SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS kind                 ON entity TYPE string
    ASSERT $value IN ['figure','deity','symbol','ritual','tradition','term','text','place','substance','phenomenon'];
DEFINE FIELD IF NOT EXISTS canonical_name       ON entity TYPE string;
DEFINE FIELD IF NOT EXISTS aliases              ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS summary              ON entity TYPE string;
DEFINE FIELD IF NOT EXISTS attributes           ON entity TYPE object FLEXIBLE DEFAULT {};
DEFINE FIELD IF NOT EXISTS register_score       ON entity TYPE float
    ASSERT $value >= 0.0 AND $value <= 1.0;
DEFINE FIELD IF NOT EXISTS register_notes       ON entity TYPE string DEFAULT "";
DEFINE FIELD IF NOT EXISTS register_tags        ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS motifs               ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS narrative_hooks      ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS aesthetic_tags       ON entity TYPE array<string> DEFAULT [];
DEFINE FIELD IF NOT EXISTS gameplay_inspiration ON entity TYPE option<string>;
DEFINE FIELD IF NOT EXISTS embedding            ON entity TYPE option<array<float>>;
DEFINE FIELD IF NOT EXISTS created_at           ON entity TYPE datetime DEFAULT time::now();
DEFINE FIELD IF NOT EXISTS updated_at           ON entity TYPE datetime DEFAULT time::now();
DEFINE INDEX IF NOT EXISTS entity_name          ON entity FIELDS canonical_name, kind UNIQUE;
DEFINE INDEX IF NOT EXISTS entity_vec           ON entity FIELDS embedding HNSW DIMENSION 1024;

-- ============================================================================
-- citation: links an entity field back to the source excerpt that justifies it
-- ============================================================================
DEFINE TABLE IF NOT EXISTS citation SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS entity     ON citation TYPE record<entity>;
DEFINE FIELD IF NOT EXISTS source     ON citation TYPE record<source_document>;
DEFINE FIELD IF NOT EXISTS field_path ON citation TYPE string;
DEFINE FIELD IF NOT EXISTS excerpt    ON citation TYPE string;
DEFINE FIELD IF NOT EXISTS added_at   ON citation TYPE datetime DEFAULT time::now();

-- ============================================================================
-- merge_audit: every automated entity-resolution decision
-- ============================================================================
DEFINE TABLE IF NOT EXISTS merge_audit SCHEMAFULL;
DEFINE FIELD IF NOT EXISTS kept              ON merge_audit TYPE record<entity>;
DEFINE FIELD IF NOT EXISTS absorbed_name     ON merge_audit TYPE string;
DEFINE FIELD IF NOT EXISTS absorbed_summary  ON merge_audit TYPE string;
DEFINE FIELD IF NOT EXISTS name_similarity   ON merge_audit TYPE float;
DEFINE FIELD IF NOT EXISTS vector_similarity ON merge_audit TYPE float;
DEFINE FIELD IF NOT EXISTS decided_by        ON merge_audit TYPE string
    ASSERT $value IN ['heuristic','llm','manual-override'];
DEFINE FIELD IF NOT EXISTS rationale         ON merge_audit TYPE string;
DEFINE FIELD IF NOT EXISTS decided_at        ON merge_audit TYPE datetime DEFAULT time::now();

-- ============================================================================
-- relationship edges (RELATE targets). Schemaless edges with optional fields.
-- ============================================================================
DEFINE TABLE IF NOT EXISTS founded         TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS member_of       TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS belongs_to      TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS practiced_by    TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS originates_in   TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS derived_from    TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS symbolized_by   TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS associated_with TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS used_in         TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS appears_in      TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS critiques       TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS cites           TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS studies         TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS mentions        TYPE RELATION FROM source_document TO entity;
DEFINE FIELD IF NOT EXISTS salience ON mentions TYPE option<float>;

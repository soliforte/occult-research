-- 002_predicates.surql
-- Additional relationship edges seen in early extraction runs.

DEFINE TABLE IF NOT EXISTS influenced     TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS influenced_by  TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS includes       TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS translated_by  TYPE RELATION FROM entity TO entity;
DEFINE TABLE IF NOT EXISTS inspired_by    TYPE RELATION FROM entity TO entity;

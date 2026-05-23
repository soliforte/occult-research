-- 003_provenance.surql
-- Add a provenance dimension to entity so factual and fictional material can coexist
-- in the same table while remaining queryable apart.
--   factual    — real traditions, attested figures, peer-reviewed phenomena
--   fictional  — invented for books, films, comics, games (Cthulhu, Necronomicon, Bene Gesserit)
--   syncretic  — real tradition substantially shaped by, or absorbed into, fiction (use sparingly)

DEFINE FIELD IF NOT EXISTS provenance ON entity TYPE string
    ASSERT $value IN ['factual', 'fictional', 'syncretic']
    DEFAULT 'factual';

-- Backfill existing rows that predate this field.
UPDATE entity SET provenance = 'factual' WHERE provenance IS NONE;

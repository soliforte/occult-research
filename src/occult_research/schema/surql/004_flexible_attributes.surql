-- 004_flexible_attributes.surql
-- The original 001_init.surql defined `attributes` as `TYPE object`, which on a
-- SCHEMAFULL table causes Surreal to reject any undeclared sub-key path
-- ("Found field 'attributes.concept', but no such field exists..."). The
-- `attributes` bag is supposed to be kind-specific and arbitrary — it needs
-- FLEXIBLE so we don't have to declare every possible sub-path.

DEFINE FIELD OVERWRITE attributes ON entity TYPE object FLEXIBLE DEFAULT {};

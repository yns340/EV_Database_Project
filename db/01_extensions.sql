-- ============================================================================
-- 01_extensions.sql
-- PostgreSQL extensions required for reservation overlap exclusion and search
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

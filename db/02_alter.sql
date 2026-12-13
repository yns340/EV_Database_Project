-- ============================================================================
-- 02_alter.sql
-- ALTER TABLE statements adding columns and constraints (Lecture 9 & Proposal)
-- ============================================================================

ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS solar_battery_kwh NUMERIC(10, 3) NOT NULL DEFAULT 0.000
    CHECK (solar_battery_kwh >= 0);

ALTER TABLE chargers
    ADD COLUMN IF NOT EXISTS maintenance_interval_days INTEGER NOT NULL DEFAULT 90
    CHECK (maintenance_interval_days > 0);

ALTER TABLE invoices
    ADD COLUMN IF NOT EXISTS invoice_no VARCHAR(30) UNIQUE;

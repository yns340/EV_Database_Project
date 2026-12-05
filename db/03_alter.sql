-- ============================================================================
-- 03_alter.sql
-- Explicit ALTER TABLE schema evolution statements (Proposal DDL requirement)
-- ============================================================================

-- Track informational renewable energy share delivered during a charging session
ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS solar_battery_kwh NUMERIC(10, 3) NOT NULL DEFAULT 0.000
    CHECK (solar_battery_kwh >= 0);

-- Configure per-charger recurring maintenance interval (used by `trg_maintenance_status`)
ALTER TABLE chargers
    ADD COLUMN IF NOT EXISTS maintenance_interval_days INTEGER NOT NULL DEFAULT 90
    CHECK (maintenance_interval_days > 0);

-- Human-readable invoice number (e.g., INV-2026-000001) generated on invoice creation
ALTER TABLE invoices
    ADD COLUMN IF NOT EXISTS invoice_no VARCHAR(30) UNIQUE;

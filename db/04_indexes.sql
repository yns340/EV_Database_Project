-- ============================================================================
-- 04_indexes.sql
-- Performance, uniqueness, partial, and trigram search indexes
-- ============================================================================

-- Case-insensitive unique login email lookup
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower
    ON users (LOWER(email));

-- Proposal primary index requirement: accelerate date-range revenue & peak-hour queries
CREATE INDEX IF NOT EXISTS idx_sessions_start_time
    ON sessions (start_time);

-- Composite index for per-charger / per-station session timelines
CREATE INDEX IF NOT EXISTS idx_sessions_charger_start
    ON sessions (charger_id, start_time DESC);

-- Customer session history & JOINs
CREATE INDEX IF NOT EXISTS idx_sessions_customer_id
    ON sessions (customer_id);

-- Prevent more than one open session on the same charger or vehicle at a time
CREATE UNIQUE INDEX IF NOT EXISTS uq_sessions_active_charger
    ON sessions (charger_id)
    WHERE end_time IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_sessions_active_vehicle
    ON sessions (vehicle_id)
    WHERE end_time IS NULL;

-- Accelerate compatible free charger lookup (`connector_type`, `status`)
CREATE INDEX IF NOT EXISTS idx_chargers_connector_status
    ON chargers (connector_type, status);

CREATE INDEX IF NOT EXISTS idx_chargers_station_id
    ON chargers (station_id);

-- Partial index for overdue & open maintenance queries
CREATE INDEX IF NOT EXISTS idx_maintenance_open_scheduled
    ON maintenance_tasks (scheduled_date)
    WHERE status IN ('SCHEDULED', 'IN_PROGRESS');

-- Time-series indexes for station energy dashboards
CREATE INDEX IF NOT EXISTS idx_solar_logs_panel_time
    ON solar_production_logs (panel_id, recorded_at DESC);

CREATE INDEX IF NOT EXISTS idx_battery_logs_battery_time
    ON battery_logs (battery_id, recorded_at DESC);

-- GIN trigram indexes for fast `ILIKE '%...%'` SQL filtering (Feedback F2)
CREATE INDEX IF NOT EXISTS idx_users_full_name_trgm
    ON users USING gin (full_name gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_vehicles_plate_trgm
    ON vehicles USING gin (license_plate gin_trgm_ops);

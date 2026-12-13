-- ============================================================================
-- 03_indexes.sql
-- Standard B-Tree and function-based UPPER/LOWER indexes (Lectures 7 & 9)
-- ============================================================================

-- Proposal requirement: index on session dates for revenue and peak-hour queries
CREATE INDEX IF NOT EXISTS idx_sessions_start_time
    ON sessions (start_time);

-- Foreign-key and composite B-Tree indexes for common JOIN and WHERE filters
CREATE INDEX IF NOT EXISTS idx_sessions_customer_id
    ON sessions (customer_id);

CREATE INDEX IF NOT EXISTS idx_sessions_charger_id
    ON sessions (charger_id, start_time);

CREATE INDEX IF NOT EXISTS idx_chargers_connector_status
    ON chargers (connector_type, status);

CREATE INDEX IF NOT EXISTS idx_chargers_station_id
    ON chargers (station_id);

CREATE INDEX IF NOT EXISTS idx_reservations_charger_dates
    ON reservations (charger_id, reserved_start, reserved_end);

CREATE INDEX IF NOT EXISTS idx_maintenance_scheduled_date
    ON maintenance_tasks (scheduled_date, status);

CREATE INDEX IF NOT EXISTS idx_solar_logs_panel_time
    ON solar_production_logs (panel_id, recorded_at);

CREATE INDEX IF NOT EXISTS idx_battery_logs_battery_time
    ON battery_logs (battery_id, recorded_at);

-- Function-based indexes for case-insensitive lookup (Lecture 9 Slide 24)
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_lower_email
    ON users (LOWER(email));

CREATE INDEX IF NOT EXISTS idx_users_upper_name
    ON users (UPPER(full_name));

CREATE INDEX IF NOT EXISTS idx_vehicles_upper_plate
    ON vehicles (UPPER(license_plate));

-- ============================================================================
-- 03_indexes.sql
-- Standard B-Tree indexes (Lecture 7) and UPPER/LOWER function-based indexes (Lecture 9)
-- ============================================================================

-- Index on session start_time for daily/monthly revenue and peak-hour reports
CREATE INDEX IF NOT EXISTS idx_sessions_start_time
    ON sessions (start_time);

-- Foreign-key indexes for common JOIN and WHERE queries
CREATE INDEX IF NOT EXISTS idx_sessions_customer_id
    ON sessions (customer_id);

CREATE INDEX IF NOT EXISTS idx_sessions_charger_id
    ON sessions (charger_id);

CREATE INDEX IF NOT EXISTS idx_chargers_station_id
    ON chargers (station_id);

CREATE INDEX IF NOT EXISTS idx_reservations_charger_id
    ON reservations (charger_id, reserved_start, reserved_end);

CREATE INDEX IF NOT EXISTS idx_maintenance_scheduled_date
    ON maintenance_tasks (scheduled_date);

-- Function-based indexes for case-insensitive search (Lecture 9)
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_lower_email
    ON users (LOWER(email));

CREATE INDEX IF NOT EXISTS idx_users_upper_name
    ON users (UPPER(full_name));

CREATE INDEX IF NOT EXISTS idx_vehicles_upper_plate
    ON vehicles (UPPER(license_plate));

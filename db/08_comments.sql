-- ============================================================================
-- 08_comments.sql
-- Table and column metadata comments for Data Dictionary queries (Lecture 10)
-- ============================================================================

COMMENT ON TABLE users IS 'System accounts with ADMIN, STAFF, or CUSTOMER role';
COMMENT ON TABLE stations IS 'Physical EV charging station locations';
COMMENT ON TABLE customers IS 'Customer profile and prepaid wallet balance';
COMMENT ON TABLE staff IS 'Station personnel and technician assignments';
COMMENT ON TABLE chargers IS 'Charging units, connector types, power ratings, and kWh tariffs';
COMMENT ON TABLE vehicles IS 'Customer-registered electric vehicles';
COMMENT ON TABLE reservations IS 'Scheduled charging time-slot bookings';
COMMENT ON TABLE sessions IS 'Completed and active EV charging sessions';
COMMENT ON TABLE invoices IS 'Invoices automatically generated when sessions finish';
COMMENT ON TABLE balance_transactions IS 'Audit history of wallet top-ups and session payments';
COMMENT ON TABLE maintenance_tasks IS 'Routine and repair work orders assigned to staff';
COMMENT ON TABLE solar_panels IS 'On-site solar generation units per station';
COMMENT ON TABLE solar_production_logs IS 'Hourly solar power output logs';
COMMENT ON TABLE battery_storage IS 'Station stationary battery storage units';
COMMENT ON TABLE battery_logs IS 'Hourly battery state-of-charge logs';

COMMENT ON COLUMN chargers.cost_per_kwh IS 'Unit electricity tariff in TRY per kWh (editable by ADMIN only)';
COMMENT ON COLUMN sessions.applied_tariff IS 'Tariff snapshot at session start time';
COMMENT ON COLUMN customers.balance IS 'Current prepaid wallet balance in TRY';

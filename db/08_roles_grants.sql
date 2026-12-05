-- ============================================================================
-- 08_roles_grants.sql
-- Database-level Role-Based Access Control (Instructor Feedback F1, Decision D-02)
-- Group roles: ev_admin, ev_staff, ev_customer
-- Login roles: ev_app_auth, ev_app_admin, ev_app_staff, ev_app_customer
-- Passwords for login roles are synchronized from `.env` by `scripts/init_db.py`.
-- ============================================================================

DO $$
BEGIN
    -- Group roles (NOLOGIN)
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_admin') THEN
        CREATE ROLE ev_admin NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_staff') THEN
        CREATE ROLE ev_staff NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_customer') THEN
        CREATE ROLE ev_customer NOLOGIN;
    END IF;

    -- Application login roles
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_app_auth') THEN
        CREATE ROLE ev_app_auth LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_app_admin') THEN
        CREATE ROLE ev_app_admin LOGIN IN ROLE ev_admin;
    ELSE
        GRANT ev_admin TO ev_app_admin;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_app_staff') THEN
        CREATE ROLE ev_app_staff LOGIN IN ROLE ev_staff;
    ELSE
        GRANT ev_staff TO ev_app_staff;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ev_app_customer') THEN
        CREATE ROLE ev_app_customer LOGIN IN ROLE ev_customer;
    ELSE
        GRANT ev_customer TO ev_app_customer;
    END IF;
END
$$;

-- Start from least privilege: revoke default PUBLIC access
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ev_app_auth, ev_admin, ev_staff, ev_customer;

GRANT USAGE ON SCHEMA public TO ev_app_auth, ev_admin, ev_staff, ev_customer;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ev_app_auth, ev_admin, ev_staff, ev_customer;

-- ============================================================================
-- 1. ev_app_auth (login screen & customer self-registration ONLY)
-- ============================================================================
GRANT SELECT (user_id, email, full_name, password_hash, role, is_active),
      INSERT (email, password_hash, full_name, role),
      UPDATE (last_login_at)
    ON users TO ev_app_auth;

GRANT SELECT (staff_id, station_id)
    ON staff TO ev_app_auth;

GRANT SELECT (customer_id, balance),
      INSERT (customer_id, phone, balance)
    ON customers TO ev_app_auth;

-- ============================================================================
-- 2. ev_admin (full station, tariff, user, operational, and reporting access)
-- ============================================================================
GRANT SELECT, INSERT, UPDATE, DELETE ON
    users,
    customers,
    staff,
    stations,
    chargers,
    vehicles,
    reservations,
    sessions,
    maintenance_tasks,
    solar_panels,
    solar_production_logs,
    battery_storage,
    battery_logs
TO ev_admin;

-- Invoices and wallet transactions are append/read-only audit records
GRANT SELECT ON invoices TO ev_admin;
GRANT SELECT, INSERT ON balance_transactions TO ev_admin;

GRANT SELECT ON
    v_monthly_customer_revenue,
    v_station_daily_revenue,
    v_station_monthly_revenue,
    v_station_hourly_load,
    v_overdue_maintenance,
    v_charger_status_board,
    v_customer_outstanding
TO ev_admin;

-- ============================================================================
-- 3. ev_staff (daily operations — NO price changes, NO user admin, NO revenue views)
-- ============================================================================
-- Column-level restriction: staff cannot read `users.password_hash`
GRANT SELECT (user_id, email, full_name, role, is_active, created_at, last_login_at)
    ON users TO ev_staff;

GRANT SELECT ON customers, staff, stations, vehicles, invoices, balance_transactions TO ev_staff;

-- Column-level restriction: staff can ONLY update operational `status` on chargers (never `cost_per_kwh`)
GRANT SELECT, UPDATE (status) ON chargers TO ev_staff;

GRANT SELECT, INSERT, UPDATE ON reservations TO ev_staff;
GRANT SELECT, INSERT ON sessions TO ev_staff;

GRANT SELECT, UPDATE (status, started_at, completed_at, description)
    ON maintenance_tasks TO ev_staff;

GRANT SELECT, UPDATE (current_output_kw, status, last_maintenance_date)
    ON solar_panels TO ev_staff;
GRANT SELECT, INSERT ON solar_production_logs TO ev_staff;

GRANT SELECT, UPDATE (current_charge_kwh, status, updated_at)
    ON battery_storage TO ev_staff;
GRANT SELECT, INSERT ON battery_logs TO ev_staff;

-- Operational views ONLY (revenue views are withheld from staff)
GRANT SELECT ON
    v_station_hourly_load,
    v_overdue_maintenance,
    v_charger_status_board,
    v_customer_outstanding
TO ev_staff;

-- ============================================================================
-- 4. ev_customer (self-service portal; row isolation enforced by 09_rls.sql)
-- ============================================================================
GRANT SELECT (user_id, email, full_name, password_hash, role, is_active, created_at),
      UPDATE (full_name, password_hash)
    ON users TO ev_customer;

GRANT SELECT ON customers, stations, invoices, balance_transactions TO ev_customer;

-- Hide internal maintenance date columns from customers
GRANT SELECT (charger_id, station_id, code, model, connector_type, power_kw, cost_per_kwh, status)
    ON chargers TO ev_customer;

GRANT SELECT, INSERT, UPDATE, DELETE ON vehicles TO ev_customer;
GRANT SELECT, INSERT, UPDATE (status) ON reservations TO ev_customer;
GRANT SELECT, INSERT ON sessions TO ev_customer;

-- ============================================================================
-- 5. Stored Procedures & Functions EXECUTE privileges
-- ============================================================================
GRANT EXECUTE ON PROCEDURE calculate_session_cost(BIGINT) TO ev_admin, ev_staff;
GRANT EXECUTE ON PROCEDURE sp_finish_session(BIGINT, NUMERIC, NUMERIC, TIMESTAMPTZ)
    TO ev_admin, ev_staff, ev_customer;
GRANT EXECUTE ON FUNCTION fn_pay_session(BIGINT, BIGINT)
    TO ev_admin, ev_staff, ev_customer;
GRANT EXECUTE ON PROCEDURE sp_top_up_balance(BIGINT, NUMERIC, BIGINT, VARCHAR)
    TO ev_admin, ev_staff, ev_customer;
GRANT EXECUTE ON FUNCTION fn_available_chargers(BIGINT, TIMESTAMPTZ, TIMESTAMPTZ, BIGINT, NUMERIC)
    TO ev_admin, ev_staff, ev_customer;

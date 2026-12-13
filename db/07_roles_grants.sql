-- ============================================================================
-- 07_roles_grants.sql
-- Role-Based Access Control using GRANT and REVOKE (Lecture 8)
-- Roles (ev_admin, ev_staff, ev_customer, ev_app_*) are created by init_db.py
-- ============================================================================

GRANT ev_admin    TO ev_app_admin;
GRANT ev_staff    TO ev_app_staff;
GRANT ev_customer TO ev_app_customer;

-- Revoke default PUBLIC access first
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ev_app_auth, ev_admin, ev_staff, ev_customer;

GRANT USAGE ON SCHEMA public TO ev_app_auth, ev_admin, ev_staff, ev_customer;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ev_app_auth, ev_admin, ev_staff, ev_customer;

-- 1. Authentication Role (login, password change, and customer self-registration)
GRANT SELECT (user_id, email, full_name, password_hash, role, is_active),
      INSERT (email, password_hash, full_name, role),
      UPDATE (last_login_at, password_hash)
ON    users
TO    ev_app_auth;

GRANT SELECT (staff_id, station_id)
ON    staff
TO    ev_app_auth;

GRANT SELECT (customer_id, balance),
      INSERT (customer_id, phone, balance)
ON    customers
TO    ev_app_auth;

-- 2. Admin Role (full management and revenue reporting access)
GRANT SELECT, INSERT, UPDATE, DELETE
ON    users,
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
TO    ev_admin;

GRANT SELECT, INSERT, UPDATE ON invoices TO ev_admin;
GRANT SELECT, INSERT ON balance_transactions TO ev_admin;

GRANT SELECT
ON    v_monthly_customer_revenue,
      v_station_daily_revenue,
      v_station_monthly_revenue,
      v_station_hourly_load,
      v_overdue_maintenance,
      v_charger_status_board,
      v_customer_outstanding
TO    ev_admin;

-- 3. Staff Role (operations only — column-level GRANT blocks tariff edits and password_hash reads)
GRANT SELECT (user_id, email, full_name, role, is_active, created_at, last_login_at)
ON    users
TO    ev_staff;

GRANT SELECT ON staff, stations, vehicles TO ev_staff;
GRANT SELECT, UPDATE (balance) ON customers TO ev_staff;

-- Lecture 8 column-level privilege: STAFF may only update charger `status`, NOT `cost_per_kwh`
GRANT SELECT, UPDATE (status)
ON    chargers
TO    ev_staff;

GRANT SELECT, INSERT, UPDATE ON reservations, sessions, invoices TO ev_staff;
GRANT SELECT, INSERT ON balance_transactions TO ev_staff;

GRANT SELECT, UPDATE (status, started_at, completed_at, description)
ON    maintenance_tasks
TO    ev_staff;

GRANT SELECT, UPDATE (current_output_kw, status, last_maintenance_date)
ON    solar_panels
TO    ev_staff;

GRANT SELECT, INSERT ON solar_production_logs TO ev_staff;

GRANT SELECT, UPDATE (current_charge_kwh, status, updated_at)
ON    battery_storage
TO    ev_staff;

GRANT SELECT, INSERT ON battery_logs TO ev_staff;

-- Staff sees operational views ONLY (no revenue views)
GRANT SELECT
ON    v_station_hourly_load,
      v_overdue_maintenance,
      v_charger_status_board,
      v_customer_outstanding
TO    ev_staff;

-- 4. Customer Role (self-service operations; customer_id filtering applied in SQL WHERE clauses)
GRANT SELECT (user_id, email, full_name, role, is_active, created_at),
      UPDATE (full_name)
ON    users
TO    ev_customer;

GRANT SELECT, UPDATE (balance) ON customers TO ev_customer;
GRANT SELECT ON stations TO ev_customer;

GRANT SELECT (charger_id, station_id, code, model, connector_type, power_kw, cost_per_kwh, status),
      UPDATE (status)
ON    chargers
TO    ev_customer;

GRANT SELECT, INSERT, UPDATE, DELETE ON vehicles TO ev_customer;
GRANT SELECT, INSERT, UPDATE (status) ON reservations TO ev_customer;
GRANT SELECT, INSERT, UPDATE ON sessions, invoices TO ev_customer;
GRANT SELECT, INSERT ON balance_transactions TO ev_customer;

-- 5. Stored Procedure execution privilege
GRANT EXECUTE ON PROCEDURE calculate_session_cost(BIGINT)
TO    ev_admin, ev_staff, ev_customer;

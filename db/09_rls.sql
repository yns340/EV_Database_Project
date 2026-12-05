-- ============================================================================
-- 09_rls.sql
-- Row-Level Security (RLS) policies isolating customer-owned records
-- Uses session parameter `app.current_user_id` set by `backend/db.py`
-- ============================================================================

ALTER TABLE users                ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers            ENABLE ROW LEVEL SECURITY;
ALTER TABLE vehicles             ENABLE ROW LEVEL SECURITY;
ALTER TABLE reservations         ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions             ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices             ENABLE ROW LEVEL SECURITY;
ALTER TABLE balance_transactions ENABLE ROW LEVEL SECURITY;

-- 1. `users`: auth role for login/signup; admin & staff see rows allowed by column grants;
--    customers see & update only their own row (and cannot change their role).
DROP POLICY IF EXISTS p_users_auth_access ON users;
DROP POLICY IF EXISTS p_users_auth_select ON users;
DROP POLICY IF EXISTS p_users_auth_insert ON users;
DROP POLICY IF EXISTS p_users_auth_update ON users;

CREATE POLICY p_users_auth_select ON users
    FOR SELECT TO ev_app_auth
    USING (TRUE);

CREATE POLICY p_users_auth_insert ON users
    FOR INSERT TO ev_app_auth
    WITH CHECK (role = 'CUSTOMER');

-- Column-level GRANT in 08_roles_grants.sql restricts ev_app_auth UPDATE strictly to `last_login_at`
CREATE POLICY p_users_auth_update ON users
    FOR UPDATE TO ev_app_auth
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_users_admin_staff ON users;
CREATE POLICY p_users_admin_staff ON users
    FOR ALL TO ev_admin, ev_staff
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_users_customer_self ON users;
CREATE POLICY p_users_customer_self ON users
    FOR ALL TO ev_customer
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT)
    WITH CHECK (
        user_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT
        AND role = 'CUSTOMER'
    );

-- 2. `customers`
DROP POLICY IF EXISTS p_customers_auth_access ON customers;
CREATE POLICY p_customers_auth_access ON customers
    FOR ALL TO ev_app_auth
    USING (TRUE)
    WITH CHECK (balance = 0.00);

DROP POLICY IF EXISTS p_customers_admin_staff ON customers;
CREATE POLICY p_customers_admin_staff ON customers
    FOR ALL TO ev_admin, ev_staff
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_customers_self ON customers;
CREATE POLICY p_customers_self ON customers
    FOR SELECT TO ev_customer
    USING (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT);

-- 3. `vehicles`
DROP POLICY IF EXISTS p_vehicles_admin_staff ON vehicles;
CREATE POLICY p_vehicles_admin_staff ON vehicles
    FOR ALL TO ev_admin, ev_staff
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_vehicles_customer_own ON vehicles;
CREATE POLICY p_vehicles_customer_own ON vehicles
    FOR ALL TO ev_customer
    USING (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT)
    WITH CHECK (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT);

-- 4. `reservations`
DROP POLICY IF EXISTS p_reservations_admin_staff ON reservations;
CREATE POLICY p_reservations_admin_staff ON reservations
    FOR ALL TO ev_admin, ev_staff
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_reservations_customer_own ON reservations;
CREATE POLICY p_reservations_customer_own ON reservations
    FOR ALL TO ev_customer
    USING (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT)
    WITH CHECK (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT);

-- 5. `sessions`
DROP POLICY IF EXISTS p_sessions_admin_staff ON sessions;
CREATE POLICY p_sessions_admin_staff ON sessions
    FOR ALL TO ev_admin, ev_staff
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_sessions_customer_own ON sessions;
CREATE POLICY p_sessions_customer_own ON sessions
    FOR ALL TO ev_customer
    USING (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT)
    WITH CHECK (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT);

-- 6. `invoices`
DROP POLICY IF EXISTS p_invoices_admin_staff ON invoices;
CREATE POLICY p_invoices_admin_staff ON invoices
    FOR SELECT TO ev_admin, ev_staff
    USING (TRUE);

DROP POLICY IF EXISTS p_invoices_customer_own ON invoices;
CREATE POLICY p_invoices_customer_own ON invoices
    FOR SELECT TO ev_customer
    USING (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT);

-- 7. `balance_transactions`
DROP POLICY IF EXISTS p_balance_txn_admin_staff ON balance_transactions;
CREATE POLICY p_balance_txn_admin_staff ON balance_transactions
    FOR ALL TO ev_admin, ev_staff
    USING (TRUE)
    WITH CHECK (TRUE);

DROP POLICY IF EXISTS p_balance_txn_customer_own ON balance_transactions;
CREATE POLICY p_balance_txn_customer_own ON balance_transactions
    FOR SELECT TO ev_customer
    USING (customer_id = NULLIF(current_setting('app.current_user_id', true), '')::BIGINT);

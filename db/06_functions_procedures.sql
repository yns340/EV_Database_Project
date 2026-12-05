-- ============================================================================
-- 06_functions_procedures.sql
-- Stored procedures and SQL functions for session billing, wallet transactions,
-- and compatible available charger search (Decisions D-03, D-09)
-- ============================================================================

-- 1. Proposal Stored Procedure: compute total session cost from energy_kwh * tariff
CREATE OR REPLACE PROCEDURE calculate_session_cost(p_session_id BIGINT)
LANGUAGE plpgsql
AS $$
DECLARE
    v_start      TIMESTAMPTZ;
    v_end        TIMESTAMPTZ;
    v_energy_kwh NUMERIC(10, 3);
    v_tariff     NUMERIC(8, 4);
    v_total      NUMERIC(12, 2);
    v_duration   INTEGER;
BEGIN
    SELECT s.start_time,
           COALESCE(s.end_time, NOW()),
           s.energy_kwh,
           COALESCE(s.applied_tariff, ch.cost_per_kwh)
    INTO v_start, v_end, v_energy_kwh, v_tariff
    FROM sessions s
    JOIN chargers ch ON ch.charger_id = s.charger_id
    WHERE s.session_id = p_session_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Session % not found.', p_session_id;
    END IF;

    IF v_energy_kwh IS NULL THEN
        RAISE EXCEPTION 'energy_kwh must be set before calculating cost for session %.', p_session_id;
    END IF;

    IF v_end < v_start THEN
        RAISE EXCEPTION 'Session % end_time cannot precede start_time.', p_session_id;
    END IF;

    v_duration := GREATEST(0, ROUND(EXTRACT(EPOCH FROM (v_end - v_start)) / 60.0)::INTEGER);
    v_total := ROUND(v_energy_kwh * v_tariff, 2);

    UPDATE sessions
    SET end_time         = v_end,
        duration_minutes = v_duration,
        applied_tariff   = v_tariff,
        total_cost       = v_total
    WHERE session_id = p_session_id;
END;
$$;

-- 2. Step 1 of Session Completion (Decision D-09): close session, compute duration & cost,
--    which triggers invoice creation and releases the charger back to AVAILABLE.
CREATE OR REPLACE PROCEDURE sp_finish_session(
    p_session_id        BIGINT,
    p_energy_kwh        NUMERIC(10, 3),
    p_solar_battery_kwh NUMERIC(10, 3) DEFAULT 0.000,
    p_end_time          TIMESTAMPTZ DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_customer_id BIGINT;
    v_end_existing TIMESTAMPTZ;
    v_caller_role TEXT := NULLIF(current_setting('app.current_user_role', true), '');
    v_caller_id   BIGINT := NULLIF(current_setting('app.current_user_id', true), '')::BIGINT;
BEGIN
    IF p_energy_kwh IS NULL OR p_energy_kwh < 0 THEN
        RAISE EXCEPTION 'energy_kwh must be a non-negative number.';
    END IF;

    IF p_solar_battery_kwh IS NULL OR p_solar_battery_kwh < 0 OR p_solar_battery_kwh > p_energy_kwh THEN
        RAISE EXCEPTION 'solar_battery_kwh must be between 0 and energy_kwh.';
    END IF;

    SELECT customer_id, end_time
    INTO v_customer_id, v_end_existing
    FROM sessions
    WHERE session_id = p_session_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Session % not found.', p_session_id;
    END IF;

    IF v_caller_role = 'CUSTOMER' AND v_customer_id IS DISTINCT FROM v_caller_id THEN
        RAISE EXCEPTION 'Customers can only finish their own sessions.';
    END IF;

    IF v_end_existing IS NOT NULL THEN
        RAISE EXCEPTION 'Session % is already finished.', p_session_id;
    END IF;

    UPDATE sessions
    SET energy_kwh        = p_energy_kwh,
        solar_battery_kwh = p_solar_battery_kwh,
        end_time          = COALESCE(p_end_time, NOW())
    WHERE session_id = p_session_id;

    CALL calculate_session_cost(p_session_id);
END;
$$;

-- 3. Step 2 of Session Completion (Decision D-09): atomic wallet payment with row locking.
--    Returns TRUE if PAID; marks session as FAILED and returns FALSE if balance is insufficient
--    (so the closed session and invoice are preserved rather than rolled back).
CREATE OR REPLACE FUNCTION fn_pay_session(
    p_session_id BIGINT,
    p_by_user    BIGINT DEFAULT NULL
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_customer_id    BIGINT;
    v_end_time       TIMESTAMPTZ;
    v_total_cost     NUMERIC(12, 2);
    v_payment_status VARCHAR(20);
    v_balance        NUMERIC(12, 2);
    v_new_balance    NUMERIC(12, 2);
    v_caller_role    TEXT := NULLIF(current_setting('app.current_user_role', true), '');
    v_caller_id      BIGINT := NULLIF(current_setting('app.current_user_id', true), '')::BIGINT;
    v_actor_id       BIGINT := COALESCE(p_by_user, v_caller_id);
BEGIN
    SELECT customer_id, end_time, total_cost, payment_status
    INTO v_customer_id, v_end_time, v_total_cost, v_payment_status
    FROM sessions
    WHERE session_id = p_session_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Session % not found.', p_session_id;
    END IF;

    IF v_caller_role = 'CUSTOMER' AND v_customer_id IS DISTINCT FROM v_caller_id THEN
        RAISE EXCEPTION 'Customers can only pay for their own sessions.';
    END IF;

    IF v_end_time IS NULL OR v_total_cost IS NULL THEN
        RAISE EXCEPTION 'Session % must be finished before payment.', p_session_id;
    END IF;

    IF v_payment_status = 'PAID' THEN
        RETURN TRUE;
    END IF;

    IF v_total_cost = 0 THEN
        UPDATE sessions SET payment_status = 'PAID' WHERE session_id = p_session_id;
        RETURN TRUE;
    END IF;

    SELECT balance
    INTO v_balance
    FROM customers
    WHERE customer_id = v_customer_id
    FOR UPDATE;

    IF v_balance < v_total_cost THEN
        UPDATE sessions
        SET payment_status = 'FAILED'
        WHERE session_id = p_session_id;
        RETURN FALSE;
    END IF;

    v_new_balance := v_balance - v_total_cost;

    UPDATE customers
    SET balance = v_new_balance
    WHERE customer_id = v_customer_id;

    INSERT INTO balance_transactions (
        customer_id, session_id, txn_type, amount, balance_after, note, created_by
    )
    VALUES (
        v_customer_id,
        p_session_id,
        'SESSION_PAYMENT',
        v_total_cost,
        v_new_balance,
        'Charging session #' || p_session_id,
        v_actor_id
    );

    UPDATE sessions
    SET payment_status = 'PAID'
    WHERE session_id = p_session_id;

    RETURN TRUE;
END;
$$;

-- 4. Wallet Top-Up Procedure with audit trail
CREATE OR REPLACE PROCEDURE sp_top_up_balance(
    p_customer_id BIGINT,
    p_amount      NUMERIC(12, 2),
    p_by_user     BIGINT DEFAULT NULL,
    p_note        VARCHAR(200) DEFAULT 'Wallet top-up'
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_new_balance NUMERIC(12, 2);
    v_caller_role TEXT := NULLIF(current_setting('app.current_user_role', true), '');
    v_caller_id   BIGINT := NULLIF(current_setting('app.current_user_id', true), '')::BIGINT;
    v_actor_id    BIGINT := COALESCE(p_by_user, v_caller_id);
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 THEN
        RAISE EXCEPTION 'Top-up amount must be greater than zero.';
    END IF;

    IF v_caller_role = 'CUSTOMER' AND p_customer_id IS DISTINCT FROM v_caller_id THEN
        RAISE EXCEPTION 'Customers can only top up their own wallet.';
    END IF;

    UPDATE customers
    SET balance = balance + p_amount
    WHERE customer_id = p_customer_id
    RETURNING balance INTO v_new_balance;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Customer % not found.', p_customer_id;
    END IF;

    INSERT INTO balance_transactions (
        customer_id, session_id, txn_type, amount, balance_after, note, created_by
    )
    VALUES (
        p_customer_id, NULL, 'TOP_UP', p_amount, v_new_balance, p_note, v_actor_id
    );
END;
$$;

-- 5. Find free chargers compatible with a specific vehicle in a requested time window
--    (Proposal DQL requirement R13)
CREATE OR REPLACE FUNCTION fn_available_chargers(
    p_vehicle_id BIGINT,
    p_start      TIMESTAMPTZ DEFAULT NOW(),
    p_end        TIMESTAMPTZ DEFAULT (NOW() + INTERVAL '1 hour'),
    p_station_id BIGINT DEFAULT NULL,
    p_max_price  NUMERIC(8, 4) DEFAULT NULL
)
RETURNS TABLE (
    charger_id     BIGINT,
    charger_code   VARCHAR(30),
    station_id     BIGINT,
    station_name   VARCHAR(100),
    city           VARCHAR(60),
    model          VARCHAR(100),
    connector_type VARCHAR(20),
    power_kw       NUMERIC(6, 2),
    cost_per_kwh   NUMERIC(8, 4),
    status         VARCHAR(20)
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_connector   VARCHAR(20);
    v_owner_id    BIGINT;
    v_caller_role TEXT := NULLIF(current_setting('app.current_user_role', true), '');
    v_caller_id   BIGINT := NULLIF(current_setting('app.current_user_id', true), '')::BIGINT;
BEGIN
    IF p_end <= p_start THEN
        RAISE EXCEPTION 'End time must be after start time.';
    END IF;

    SELECT v.connector_type, v.customer_id
    INTO v_connector, v_owner_id
    FROM vehicles v
    WHERE v.vehicle_id = p_vehicle_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Vehicle % not found.', p_vehicle_id;
    END IF;

    IF v_caller_role = 'CUSTOMER' AND v_owner_id IS DISTINCT FROM v_caller_id THEN
        RAISE EXCEPTION 'Customers can only search compatible chargers for their own vehicles.';
    END IF;

    RETURN QUERY
    SELECT
        ch.charger_id,
        ch.code,
        st.station_id,
        st.name,
        st.city,
        ch.model,
        ch.connector_type,
        ch.power_kw,
        ch.cost_per_kwh,
        ch.status
    FROM chargers ch
    JOIN stations st ON st.station_id = ch.station_id
    WHERE st.status = 'ACTIVE'
      AND ch.connector_type = v_connector
      AND ch.status NOT IN ('MAINTENANCE', 'OUT_OF_SERVICE')
      AND (p_station_id IS NULL OR ch.station_id = p_station_id)
      AND (p_max_price IS NULL OR ch.cost_per_kwh <= p_max_price)
      -- If starting immediately (within 5 minutes), charger must be AVAILABLE with no open session
      AND (
          p_start > NOW() + INTERVAL '5 minutes'
          OR (
              ch.status = 'AVAILABLE'
              AND NOT EXISTS (
                  SELECT 1
                  FROM sessions s
                  WHERE s.charger_id = ch.charger_id
                    AND s.end_time IS NULL
              )
          )
      )
      -- Must not conflict with any confirmed reservation on that charger
      AND NOT EXISTS (
          SELECT 1
          FROM reservations r
          WHERE r.charger_id = ch.charger_id
              AND r.status = 'CONFIRMED'
              AND tstzrange(r.reserved_start, r.reserved_end, '[)')
                  && tstzrange(p_start, p_end, '[)')
      )
    ORDER BY ch.cost_per_kwh ASC, ch.power_kw DESC;
END;
$$;

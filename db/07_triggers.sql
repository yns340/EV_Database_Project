-- ============================================================================
-- 07_triggers.sql
-- Database triggers for session validation, automatic invoice generation,
-- charger status transitions, and maintenance completion dates
-- ============================================================================

-- 1. Validate ownership, connector compatibility, charger availability, and minimum balance
CREATE OR REPLACE FUNCTION fn_validate_session_start()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_vehicle_owner     BIGINT;
    v_vehicle_connector VARCHAR(20);
    v_charger_connector VARCHAR(20);
    v_charger_status    VARCHAR(20);
    v_charger_tariff    NUMERIC(8, 4);
    v_customer_balance  NUMERIC(12, 2);
    v_min_balance       NUMERIC(12, 2);
    v_res_customer      BIGINT;
    v_res_charger       BIGINT;
    v_res_status        VARCHAR(20);
BEGIN
    SELECT customer_id, connector_type
    INTO v_vehicle_owner, v_vehicle_connector
    FROM vehicles
    WHERE vehicle_id = NEW.vehicle_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Vehicle % does not exist.', NEW.vehicle_id;
    END IF;

    IF v_vehicle_owner <> NEW.customer_id THEN
        RAISE EXCEPTION 'Vehicle % does not belong to customer %.', NEW.vehicle_id, NEW.customer_id;
    END IF;

    SELECT connector_type, status, cost_per_kwh
    INTO v_charger_connector, v_charger_status, v_charger_tariff
    FROM chargers
    WHERE charger_id = NEW.charger_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Charger % does not exist.', NEW.charger_id;
    END IF;

    IF v_vehicle_connector <> v_charger_connector THEN
        RAISE EXCEPTION 'Connector mismatch: vehicle uses %, charger provides %.',
            v_vehicle_connector, v_charger_connector;
    END IF;

    -- Snapshot current tariff if not explicitly supplied
    NEW.applied_tariff := COALESCE(NEW.applied_tariff, v_charger_tariff);

    -- Live session checks (when opening an active session with end_time IS NULL)
    IF NEW.end_time IS NULL THEN
        IF v_charger_status <> 'AVAILABLE' THEN
            RAISE EXCEPTION 'Charger % is currently % and cannot start a session.',
                NEW.charger_id, v_charger_status;
        END IF;

        v_min_balance := COALESCE(
            NULLIF(current_setting('app.min_session_balance', true), '')::NUMERIC,
            100.00
        );

        SELECT balance
        INTO v_customer_balance
        FROM customers
        WHERE customer_id = NEW.customer_id;

        IF v_customer_balance < v_min_balance THEN
            RAISE EXCEPTION 'Minimum wallet balance of % TRY is required to start a session (current: % TRY).',
                v_min_balance, v_customer_balance;
        END IF;

        IF NEW.reservation_id IS NOT NULL THEN
            SELECT customer_id, charger_id, status
            INTO v_res_customer, v_res_charger, v_res_status
            FROM reservations
            WHERE reservation_id = NEW.reservation_id;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Reservation % does not exist.', NEW.reservation_id;
            END IF;

            IF v_res_customer <> NEW.customer_id OR v_res_charger <> NEW.charger_id THEN
                RAISE EXCEPTION 'Reservation % does not match customer/charger.', NEW.reservation_id;
            END IF;

            IF v_res_status <> 'CONFIRMED' THEN
                RAISE EXCEPTION 'Reservation % has status % (expected CONFIRMED).',
                    NEW.reservation_id, v_res_status;
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_session_start ON sessions;
CREATE TRIGGER trg_validate_session_start
BEFORE INSERT ON sessions
FOR EACH ROW
EXECUTE FUNCTION fn_validate_session_start();

-- 2. Automatically generate or update invoice when session finishes (Proposal Trigger requirement)
CREATE OR REPLACE FUNCTION fn_create_invoice_on_session_finish()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_inv_no VARCHAR(30);
BEGIN
    IF NEW.end_time IS NOT NULL AND NEW.total_cost IS NOT NULL THEN
        v_inv_no := 'INV-'
            || EXTRACT(YEAR FROM NEW.end_time)::INTEGER::TEXT
            || '-'
            || LPAD(NEW.session_id::TEXT, 6, '0');

        INSERT INTO invoices (session_id, customer_id, amount, invoice_no, issued_at)
        VALUES (NEW.session_id, NEW.customer_id, NEW.total_cost, v_inv_no, COALESCE(NEW.end_time, NOW()))
        ON CONFLICT (session_id)
        DO UPDATE SET
            amount     = EXCLUDED.amount,
            invoice_no = COALESCE(invoices.invoice_no, EXCLUDED.invoice_no),
            issued_at  = NOW();
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_create_invoice ON sessions;
CREATE TRIGGER trg_create_invoice
AFTER INSERT OR UPDATE OF end_time, total_cost ON sessions
FOR EACH ROW
EXECUTE FUNCTION fn_create_invoice_on_session_finish();

-- 3. Synchronize charger status (OCCUPIED <-> AVAILABLE) and linked reservation status
CREATE OR REPLACE FUNCTION fn_sync_charger_on_session()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.end_time IS NULL THEN
        UPDATE chargers
        SET status = 'OCCUPIED'
        WHERE charger_id = NEW.charger_id;

        IF NEW.reservation_id IS NOT NULL THEN
            UPDATE reservations
            SET status = 'COMPLETED'
            WHERE reservation_id = NEW.reservation_id
              AND status = 'CONFIRMED';
        END IF;

    ELSIF TG_OP = 'UPDATE' AND OLD.end_time IS NULL AND NEW.end_time IS NOT NULL THEN
        UPDATE chargers
        SET status = CASE
            WHEN EXISTS (
                SELECT 1
                FROM maintenance_tasks mt
                WHERE mt.charger_id = NEW.charger_id
                  AND mt.status = 'IN_PROGRESS'
            ) THEN 'MAINTENANCE'
            ELSE 'AVAILABLE'
        END
        WHERE charger_id = NEW.charger_id
          AND status = 'OCCUPIED';

        IF NEW.reservation_id IS NOT NULL THEN
            UPDATE reservations
            SET status = 'COMPLETED'
            WHERE reservation_id = NEW.reservation_id
              AND status = 'CONFIRMED';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_charger_status_on_session ON sessions;
CREATE TRIGGER trg_charger_status_on_session
AFTER INSERT OR UPDATE OF end_time ON sessions
FOR EACH ROW
EXECUTE FUNCTION fn_sync_charger_on_session();

-- 4. Synchronize charger status and next_maintenance_date when maintenance tasks change state
CREATE OR REPLACE FUNCTION fn_sync_charger_on_maintenance()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_done_date DATE;
BEGIN
    IF NEW.status = 'IN_PROGRESS' THEN
        UPDATE chargers
        SET status = 'MAINTENANCE'
        WHERE charger_id = NEW.charger_id;

    ELSIF NEW.status = 'DONE' AND (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'DONE') THEN
        v_done_date := COALESCE((NEW.completed_at AT TIME ZONE 'UTC')::DATE, CURRENT_DATE);

        UPDATE chargers
        SET status                = 'AVAILABLE',
            last_maintenance_date = v_done_date,
            next_maintenance_date = v_done_date + maintenance_interval_days
        WHERE charger_id = NEW.charger_id;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_maintenance_status ON maintenance_tasks;
CREATE TRIGGER trg_maintenance_status
AFTER INSERT OR UPDATE OF status ON maintenance_tasks
FOR EACH ROW
EXECUTE FUNCTION fn_sync_charger_on_maintenance();

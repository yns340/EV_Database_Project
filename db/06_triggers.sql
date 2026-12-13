-- ============================================================================
-- 06_triggers.sql
-- Simple triggers for automatic invoice creation and charger status updates
-- (Project Proposal DML Trigger requirement)
-- ============================================================================

-- 1. Create or update invoice automatically when a session finishes
CREATE OR REPLACE FUNCTION fn_create_invoice_on_session_finish()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_inv_no VARCHAR(30);
    v_count  INTEGER;
BEGIN
    IF NEW.end_time IS NOT NULL AND NEW.total_cost IS NOT NULL THEN
        v_inv_no := 'INV-' || TO_CHAR(NEW.end_time, 'YYYY') || '-' || LPAD(CAST(NEW.session_id AS TEXT), 6, '0');

        SELECT COUNT(*)
        INTO   v_count
        FROM   invoices
        WHERE  session_id = NEW.session_id;

        IF v_count = 0 THEN
            INSERT INTO invoices (session_id, customer_id, amount, invoice_no, issued_at)
            VALUES (NEW.session_id, NEW.customer_id, NEW.total_cost, v_inv_no, NEW.end_time);
        ELSE
            UPDATE invoices
            SET    amount    = NEW.total_cost,
                   issued_at = CURRENT_TIMESTAMP
            WHERE  session_id = NEW.session_id;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_create_invoice ON sessions;
CREATE TRIGGER trg_create_invoice
AFTER INSERT OR UPDATE OF end_time, total_cost ON sessions
FOR EACH ROW
EXECUTE FUNCTION fn_create_invoice_on_session_finish();

-- 2. Update charger status (OCCUPIED / AVAILABLE) and reservation status on session start/end
CREATE OR REPLACE FUNCTION fn_sync_charger_on_session()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' AND NEW.end_time IS NULL THEN
        UPDATE chargers
        SET    status = 'OCCUPIED'
        WHERE  charger_id = NEW.charger_id;

        IF NEW.reservation_id IS NOT NULL THEN
            UPDATE reservations
            SET    status = 'COMPLETED'
            WHERE  reservation_id = NEW.reservation_id
            AND    status = 'CONFIRMED';
        END IF;

    ELSIF TG_OP = 'UPDATE' AND OLD.end_time IS NULL AND NEW.end_time IS NOT NULL THEN
        UPDATE chargers
        SET    status = 'AVAILABLE'
        WHERE  charger_id = NEW.charger_id
        AND    status = 'OCCUPIED';

        IF NEW.reservation_id IS NOT NULL THEN
            UPDATE reservations
            SET    status = 'COMPLETED'
            WHERE  reservation_id = NEW.reservation_id
            AND    status = 'CONFIRMED';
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

-- 3. Update charger status and next maintenance date when a maintenance task changes status
CREATE OR REPLACE FUNCTION fn_sync_charger_on_maintenance()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.status = 'IN_PROGRESS' THEN
        UPDATE chargers
        SET    status = 'MAINTENANCE'
        WHERE  charger_id = NEW.charger_id;

    ELSIF NEW.status = 'DONE' AND (TG_OP = 'INSERT' OR OLD.status <> 'DONE') THEN
        UPDATE chargers
        SET    status                = 'AVAILABLE',
               last_maintenance_date = CURRENT_DATE,
               next_maintenance_date = CURRENT_DATE + maintenance_interval_days
        WHERE  charger_id = NEW.charger_id;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_maintenance_status ON maintenance_tasks;
CREATE TRIGGER trg_maintenance_status
AFTER INSERT OR UPDATE OF status ON maintenance_tasks
FOR EACH ROW
EXECUTE FUNCTION fn_sync_charger_on_maintenance();

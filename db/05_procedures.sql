-- ============================================================================
-- 05_procedures.sql
-- Stored procedure for calculating session cost from energy_kwh * tariff
-- (Project Proposal DML requirement)
-- ============================================================================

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
           COALESCE(s.end_time, CURRENT_TIMESTAMP),
           s.energy_kwh,
           COALESCE(s.applied_tariff, ch.cost_per_kwh)
    INTO   v_start, v_end, v_energy_kwh, v_tariff
    FROM   sessions s
    JOIN   chargers ch ON (ch.charger_id = s.charger_id)
    WHERE  s.session_id = p_session_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Session % not found.', p_session_id;
    END IF;

    IF v_energy_kwh IS NULL THEN
        RAISE EXCEPTION 'energy_kwh must be set before calculating cost for session %.', p_session_id;
    END IF;

    v_duration := ROUND(EXTRACT(EPOCH FROM (v_end - v_start)) / 60.0);
    IF v_duration < 0 THEN
        v_duration := 0;
    END IF;

    v_total := ROUND(v_energy_kwh * v_tariff, 2);

    UPDATE sessions
    SET    end_time         = v_end,
           duration_minutes = v_duration,
           applied_tariff   = v_tariff,
           total_cost       = v_total
    WHERE  session_id = p_session_id;
END;
$$;

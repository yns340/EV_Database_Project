-- ============================================================================
-- 04_views.sql
-- Reporting and operational views using standard JOIN, GROUP BY, TO_CHAR,
-- COALESCE, ROUND, and scalar subqueries (Lectures 4, 5, 6, 7)
-- ============================================================================

-- 1. Monthly revenue per customer (Proposal View requirement)
CREATE OR REPLACE VIEW v_monthly_customer_revenue AS
SELECT
    u.user_id                       AS customer_id,
    u.full_name,
    u.email,
    TO_CHAR(s.start_time, 'YYYY-MM') AS revenue_month,
    COUNT(s.session_id)             AS session_count,
    COALESCE(SUM(s.energy_kwh), 0)  AS total_kwh,
    COALESCE(SUM(s.total_cost), 0)  AS total_revenue
FROM   users u
JOIN   customers c ON (c.customer_id = u.user_id)
JOIN   sessions s  ON (s.customer_id = c.customer_id)
WHERE  s.payment_status = 'PAID'
GROUP BY u.user_id, u.full_name, u.email, TO_CHAR(s.start_time, 'YYYY-MM');

-- 2. Daily station revenue (Proposal DQL requirement)
CREATE OR REPLACE VIEW v_station_daily_revenue AS
SELECT
    st.station_id,
    st.name                               AS station_name,
    st.city,
    CAST(s.start_time AS DATE)            AS revenue_date,
    COUNT(s.session_id)                   AS session_count,
    COALESCE(SUM(s.energy_kwh), 0)        AS total_kwh,
    COALESCE(SUM(s.solar_battery_kwh), 0) AS renewable_kwh,
    COALESCE(SUM(s.total_cost), 0)        AS total_revenue
FROM   stations st
JOIN   chargers ch ON (ch.station_id = st.station_id)
JOIN   sessions s  ON (s.charger_id = ch.charger_id)
WHERE  s.payment_status = 'PAID'
GROUP BY st.station_id, st.name, st.city, CAST(s.start_time AS DATE);

-- 3. Monthly station revenue (Proposal DQL requirement)
CREATE OR REPLACE VIEW v_station_monthly_revenue AS
SELECT
    st.station_id,
    st.name                               AS station_name,
    st.city,
    TO_CHAR(s.start_time, 'YYYY-MM')      AS revenue_month,
    COUNT(s.session_id)                   AS session_count,
    COALESCE(SUM(s.energy_kwh), 0)        AS total_kwh,
    COALESCE(SUM(s.solar_battery_kwh), 0) AS renewable_kwh,
    COALESCE(SUM(s.total_cost), 0)        AS total_revenue
FROM   stations st
JOIN   chargers ch ON (ch.station_id = st.station_id)
JOIN   sessions s  ON (s.charger_id = ch.charger_id)
WHERE  s.payment_status = 'PAID'
GROUP BY st.station_id, st.name, st.city, TO_CHAR(s.start_time, 'YYYY-MM');

-- 4. Station busiest hours by day of week and hour (Proposal DQL requirement)
CREATE OR REPLACE VIEW v_station_hourly_load AS
SELECT
    st.station_id,
    st.name                                         AS station_name,
    st.city,
    CAST(TO_CHAR(s.start_time, 'ID') AS INTEGER)    AS iso_day_of_week,
    CAST(TO_CHAR(s.start_time, 'HH24') AS INTEGER)  AS hour_of_day,
    COUNT(s.session_id)                             AS session_count,
    ROUND(AVG(s.duration_minutes), 1)               AS avg_duration_minutes,
    COALESCE(SUM(s.energy_kwh), 0)                  AS total_kwh
FROM   stations st
JOIN   chargers ch ON (ch.station_id = st.station_id)
JOIN   sessions s  ON (s.charger_id = ch.charger_id)
GROUP BY
    st.station_id,
    st.name,
    st.city,
    CAST(TO_CHAR(s.start_time, 'ID') AS INTEGER),
    CAST(TO_CHAR(s.start_time, 'HH24') AS INTEGER);

-- 5. Overdue maintenance tasks (Proposal DQL requirement)
CREATE OR REPLACE VIEW v_overdue_maintenance AS
SELECT
    mt.task_id,
    st.station_id,
    st.name                            AS station_name,
    ch.charger_id,
    ch.code                            AS charger_code,
    ch.model                           AS charger_model,
    mt.task_type,
    mt.scheduled_date                  AS due_date,
    (CURRENT_DATE - mt.scheduled_date) AS days_overdue,
    mt.status                          AS task_status,
    mt.assigned_staff_id,
    su.full_name                       AS assigned_staff_name,
    mt.description
FROM   maintenance_tasks mt
JOIN   chargers ch  ON (ch.charger_id = mt.charger_id)
JOIN   stations st  ON (st.station_id = ch.station_id)
LEFT JOIN users su  ON (su.user_id = mt.assigned_staff_id)
WHERE  mt.status IN ('SCHEDULED', 'IN_PROGRESS')
AND    mt.scheduled_date < CURRENT_DATE;

-- 6. Live charger status board for Staff & Admin
CREATE OR REPLACE VIEW v_charger_status_board AS
SELECT
    ch.charger_id,
    ch.code                AS charger_code,
    st.station_id,
    st.name                AS station_name,
    st.city,
    ch.model,
    ch.connector_type,
    ch.power_kw,
    ch.cost_per_kwh,
    ch.status,
    ch.next_maintenance_date,
    active_s.session_id    AS active_session_id,
    active_v.license_plate AS active_vehicle_plate,
    active_s.start_time    AS active_session_start,
    (
        SELECT MIN(r.reserved_start)
        FROM   reservations r
        WHERE  r.charger_id = ch.charger_id
        AND    r.status = 'CONFIRMED'
        AND    r.reserved_end > CURRENT_TIMESTAMP
    )                      AS next_reservation_start
FROM   chargers ch
JOIN   stations st          ON (st.station_id = ch.station_id)
LEFT JOIN sessions active_s ON (ch.charger_id = active_s.charger_id AND active_s.end_time IS NULL)
LEFT JOIN vehicles active_v ON (active_v.vehicle_id = active_s.vehicle_id);

-- 7. Unpaid (`FAILED`) closed sessions
CREATE OR REPLACE VIEW v_customer_outstanding AS
SELECT
    s.session_id,
    u.user_id      AS customer_id,
    u.full_name,
    u.email,
    c.balance      AS current_balance,
    s.end_time,
    s.energy_kwh,
    s.total_cost,
    inv.invoice_no
FROM   sessions s
JOIN   customers c     ON (c.customer_id = s.customer_id)
JOIN   users u         ON (u.user_id = c.customer_id)
LEFT JOIN invoices inv ON (inv.session_id = s.session_id)
WHERE  s.payment_status = 'FAILED';

-- ============================================================
-- 1. ANA TABLOLAR (DDL)
-- ============================================================

CREATE TABLE IF NOT EXISTS customers (
    customer_id   BIGSERIAL PRIMARY KEY,
    full_name     VARCHAR(120) NOT NULL,
    email         VARCHAR(150) NOT NULL UNIQUE,
    phone         VARCHAR(30),
    password_hash TEXT NOT NULL,
    balance       NUMERIC(12, 2) NOT NULL DEFAULT 0.00 CHECK (balance >= 0),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id           BIGSERIAL PRIMARY KEY,
    customer_id          BIGINT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    license_plate        VARCHAR(20) NOT NULL UNIQUE,
    model                VARCHAR(100) NOT NULL,
    battery_capacity_kwh NUMERIC(6, 2) NOT NULL CHECK (battery_capacity_kwh > 0),
    connector_type       VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS chargers (
    charger_id            BIGSERIAL PRIMARY KEY,
    location              VARCHAR(150) NOT NULL,
    model                 VARCHAR(100) NOT NULL,
    connector_type        VARCHAR(30) NOT NULL,
    power_kw              NUMERIC(6, 2) NOT NULL CHECK (power_kw > 0),
    cost_per_kwh          NUMERIC(8, 4) NOT NULL CHECK (cost_per_kwh >= 0),
    status                VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE'
                          CHECK (status IN ('AVAILABLE', 'OCCUPIED', 'MAINTENANCE', 'OUT_OF_SERVICE')),
    last_maintenance_date DATE,
    next_maintenance_date DATE
);

CREATE TABLE IF NOT EXISTS reservations (
    reservation_id BIGSERIAL PRIMARY KEY,
    customer_id    BIGINT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    vehicle_id     BIGINT NOT NULL REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    charger_id     BIGINT NOT NULL REFERENCES chargers(charger_id) ON DELETE CASCADE,
    reserved_start TIMESTAMPTZ NOT NULL,
    reserved_end   TIMESTAMPTZ NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED'
                   CHECK (status IN ('CONFIRMED', 'CANCELLED', 'COMPLETED')),
    CHECK (reserved_end > reserved_start)
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id       BIGSERIAL PRIMARY KEY,
    reservation_id   BIGINT UNIQUE REFERENCES reservations(reservation_id) ON DELETE SET NULL,
    customer_id      BIGINT NOT NULL REFERENCES customers(customer_id),
    vehicle_id       BIGINT NOT NULL REFERENCES vehicles(vehicle_id),
    charger_id       BIGINT NOT NULL REFERENCES chargers(charger_id),
    start_time       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    end_time         TIMESTAMPTZ,
    duration_minutes INTEGER CHECK (duration_minutes >= 0),
    energy_kwh       NUMERIC(10, 3) CHECK (energy_kwh >= 0),
    applied_tariff   NUMERIC(8, 4) CHECK (applied_tariff >= 0),
    total_cost       NUMERIC(12, 2) CHECK (total_cost >= 0),
    payment_status   VARCHAR(20) NOT NULL DEFAULT 'PENDING'
                     CHECK (payment_status IN ('PENDING', 'PAID', 'FAILED'))
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id  BIGSERIAL PRIMARY KEY,
    session_id  BIGINT NOT NULL UNIQUE REFERENCES sessions(session_id) ON DELETE CASCADE,
    customer_id BIGINT NOT NULL REFERENCES customers(customer_id),
    amount      NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    issued_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- 2. ENERJI TABLOLARI (SOLAR PANEL & BATTERY STORAGE)
-- ============================================================

CREATE TABLE IF NOT EXISTS solar_panels (
    panel_id              BIGSERIAL PRIMARY KEY,
    location              VARCHAR(150) NOT NULL,
    capacity_kw           NUMERIC(8, 2) NOT NULL CHECK (capacity_kw > 0),
    current_output_kw     NUMERIC(8, 2) NOT NULL DEFAULT 0.00 CHECK (current_output_kw >= 0),
    status                VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                          CHECK (status IN ('ACTIVE', 'MAINTENANCE', 'OFFLINE')),
    last_maintenance_date DATE
);

CREATE TABLE IF NOT EXISTS battery_storage (
    battery_id         BIGSERIAL PRIMARY KEY,
    location           VARCHAR(150) NOT NULL,
    capacity_kwh       NUMERIC(10, 2) NOT NULL CHECK (capacity_kwh > 0),
    current_charge_kwh NUMERIC(10, 2) NOT NULL DEFAULT 0.00 CHECK (current_charge_kwh >= 0),
    status             VARCHAR(20) NOT NULL DEFAULT 'IDLE'
                       CHECK (status IN ('CHARGING', 'DISCHARGING', 'IDLE', 'MAINTENANCE')),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (current_charge_kwh <= capacity_kwh)
);

-- ============================================================
-- 3. ALTER TABLE ORNEGI (GELISTIRME SURECI SEMA GUNCELLEMESI)
-- ============================================================

ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS solar_battery_kwh NUMERIC(10, 3) DEFAULT 0.000
    CHECK (solar_battery_kwh >= 0);

-- ============================================================
-- 4. INDEX TANIMLARI
-- ============================================================

-- Proposal'daki ana gereksinim: session tarihleri Uzerinde hizlandirma
CREATE INDEX IF NOT EXISTS idx_sessions_start_time
    ON sessions (start_time);

-- Sık kullanilan JOIN ve filtre sorgulari icin destekleyici indeksler
CREATE INDEX IF NOT EXISTS idx_sessions_customer_id
    ON sessions (customer_id);

CREATE INDEX IF NOT EXISTS idx_chargers_connector_status
    ON chargers (connector_type, status);

-- ============================================================
-- 5. VIEW: AYLIK GELIR RAPORU (KULLANICI BAZLI)
-- ============================================================

CREATE OR REPLACE VIEW v_monthly_customer_revenue AS
SELECT
    c.customer_id,
    c.full_name,
    DATE_TRUNC('month', s.start_time) AS revenue_month,
    COUNT(s.session_id)               AS session_count,
    COALESCE(SUM(s.energy_kwh), 0)    AS total_kwh,
    COALESCE(SUM(s.total_cost), 0)    AS total_revenue
FROM customers c
JOIN sessions s ON s.customer_id = c.customer_id
WHERE s.payment_status = 'PAID'
GROUP BY c.customer_id, c.full_name, DATE_TRUNC('month', s.start_time);

-- ============================================================
-- 6. STORED PROCEDURE: SEANS MALIYETI HESAPLAMA
-- ============================================================

CREATE OR REPLACE PROCEDURE calculate_session_cost(p_session_id BIGINT)
LANGUAGE plpgsql
AS $$
DECLARE
    v_energy_kwh NUMERIC(10, 3);
    v_tariff     NUMERIC(8, 4);
    v_total      NUMERIC(12, 2);
BEGIN
    SELECT s.energy_kwh, COALESCE(s.applied_tariff, ch.cost_per_kwh)
    INTO v_energy_kwh, v_tariff
    FROM sessions s
    JOIN chargers ch ON ch.charger_id = s.charger_id
    WHERE s.session_id = p_session_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Session % bulunamadi.', p_session_id;
    END IF;

    IF v_energy_kwh IS NULL THEN
        RAISE EXCEPTION 'Session % icin energy_kwh degeri bos.', p_session_id;
    END IF;

    v_total := ROUND(v_energy_kwh * v_tariff, 2);

    UPDATE sessions
    SET applied_tariff = v_tariff,
        total_cost     = v_total,
        end_time       = COALESCE(end_time, NOW())
    WHERE session_id = p_session_id;
END;
$$;

-- ============================================================
-- 7. TRIGGER: SEANS BITINCE OTOMATIK FATURA OLUSTURMA
-- ============================================================

CREATE OR REPLACE FUNCTION fn_create_invoice_on_session_finish()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.end_time IS NOT NULL AND NEW.total_cost IS NOT NULL THEN
        INSERT INTO invoices (session_id, customer_id, amount)
        VALUES (NEW.session_id, NEW.customer_id, NEW.total_cost)
        ON CONFLICT (session_id)
        DO UPDATE SET amount = EXCLUDED.amount, issued_at = NOW();
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_create_invoice ON sessions;

CREATE TRIGGER trg_create_invoice
AFTER UPDATE OF end_time, total_cost ON sessions
FOR EACH ROW
EXECUTE FUNCTION fn_create_invoice_on_session_finish();
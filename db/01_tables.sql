-- ============================================================================
-- 01_tables.sql
-- Core database tables using standard SQL constraints (PRIMARY KEY,
-- FOREIGN KEY, UNIQUE, NOT NULL, DEFAULT, CHECK)
-- ============================================================================

-- 1. Users, Stations, Customers, and Staff
CREATE TABLE IF NOT EXISTS users (
    user_id       BIGSERIAL PRIMARY KEY,
    email         VARCHAR(150) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name     VARCHAR(120) NOT NULL,
    role          VARCHAR(20) NOT NULL
                  CHECK (role IN ('ADMIN', 'STAFF', 'CUSTOMER')),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS stations (
    station_id BIGSERIAL PRIMARY KEY,
    name       VARCHAR(100) NOT NULL UNIQUE,
    city       VARCHAR(60) NOT NULL,
    address    VARCHAR(200),
    status     VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
               CHECK (status IN ('ACTIVE', 'INACTIVE')),
    opened_at  DATE DEFAULT CURRENT_DATE
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    phone       VARCHAR(30),
    balance     NUMERIC(12, 2) NOT NULL DEFAULT 0.00
                CHECK (balance >= 0)
);

CREATE TABLE IF NOT EXISTS staff (
    staff_id   BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    station_id BIGINT REFERENCES stations(station_id) ON DELETE SET NULL,
    job_title  VARCHAR(60) NOT NULL DEFAULT 'Operator',
    hire_date  DATE NOT NULL DEFAULT CURRENT_DATE
);

-- 2. Chargers and Customer Vehicles
CREATE TABLE IF NOT EXISTS chargers (
    charger_id            BIGSERIAL PRIMARY KEY,
    station_id            BIGINT NOT NULL REFERENCES stations(station_id),
    code                  VARCHAR(30) NOT NULL UNIQUE,
    model                 VARCHAR(100) NOT NULL,
    connector_type        VARCHAR(20) NOT NULL
                          CHECK (connector_type IN ('TYPE2', 'CCS2', 'CHADEMO', 'GBT')),
    power_kw              NUMERIC(6, 2) NOT NULL CHECK (power_kw > 0),
    cost_per_kwh          NUMERIC(8, 4) NOT NULL CHECK (cost_per_kwh >= 0),
    status                VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE'
                          CHECK (status IN ('AVAILABLE', 'OCCUPIED', 'MAINTENANCE', 'OUT_OF_SERVICE')),
    last_maintenance_date DATE,
    next_maintenance_date DATE,
    CHECK (
        next_maintenance_date IS NULL
        OR last_maintenance_date IS NULL
        OR next_maintenance_date >= last_maintenance_date
    )
);

CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id           BIGSERIAL PRIMARY KEY,
    customer_id          BIGINT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    license_plate        VARCHAR(20) NOT NULL UNIQUE,
    model                VARCHAR(100) NOT NULL,
    battery_capacity_kwh NUMERIC(6, 2) NOT NULL CHECK (battery_capacity_kwh > 0),
    connector_type       VARCHAR(20) NOT NULL
                         CHECK (connector_type IN ('TYPE2', 'CCS2', 'CHADEMO', 'GBT'))
);

-- 3. Reservations, Charging Sessions, Invoices, and Wallet Transactions
CREATE TABLE IF NOT EXISTS reservations (
    reservation_id BIGSERIAL PRIMARY KEY,
    customer_id    BIGINT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    vehicle_id     BIGINT NOT NULL REFERENCES vehicles(vehicle_id) ON DELETE CASCADE,
    charger_id     BIGINT NOT NULL REFERENCES chargers(charger_id) ON DELETE CASCADE,
    reserved_start TIMESTAMPTZ NOT NULL,
    reserved_end   TIMESTAMPTZ NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED'
                   CHECK (status IN ('CONFIRMED', 'CANCELLED', 'COMPLETED', 'NO_SHOW')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (reserved_end > reserved_start)
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id       BIGSERIAL PRIMARY KEY,
    reservation_id   BIGINT UNIQUE REFERENCES reservations(reservation_id) ON DELETE SET NULL,
    customer_id      BIGINT NOT NULL REFERENCES customers(customer_id),
    vehicle_id       BIGINT NOT NULL REFERENCES vehicles(vehicle_id),
    charger_id       BIGINT NOT NULL REFERENCES chargers(charger_id),
    start_time       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_time         TIMESTAMPTZ,
    duration_minutes INTEGER CHECK (duration_minutes >= 0),
    energy_kwh       NUMERIC(10, 3) CHECK (energy_kwh >= 0),
    applied_tariff   NUMERIC(8, 4) CHECK (applied_tariff >= 0),
    total_cost       NUMERIC(12, 2) CHECK (total_cost >= 0),
    payment_status   VARCHAR(20) NOT NULL DEFAULT 'PENDING'
                     CHECK (payment_status IN ('PENDING', 'PAID', 'FAILED')),
    CHECK (end_time IS NULL OR end_time >= start_time)
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id  BIGSERIAL PRIMARY KEY,
    session_id  BIGINT NOT NULL UNIQUE REFERENCES sessions(session_id) ON DELETE CASCADE,
    customer_id BIGINT NOT NULL REFERENCES customers(customer_id),
    amount      NUMERIC(12, 2) NOT NULL CHECK (amount >= 0),
    issued_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS balance_transactions (
    txn_id        BIGSERIAL PRIMARY KEY,
    customer_id   BIGINT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    session_id    BIGINT REFERENCES sessions(session_id) ON DELETE SET NULL,
    txn_type      VARCHAR(20) NOT NULL
                  CHECK (txn_type IN ('TOP_UP', 'SESSION_PAYMENT', 'REFUND', 'ADJUSTMENT')),
    amount        NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    balance_after NUMERIC(12, 2) NOT NULL CHECK (balance_after >= 0),
    note          VARCHAR(200),
    created_by    BIGINT REFERENCES users(user_id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. Maintenance Tasks
CREATE TABLE IF NOT EXISTS maintenance_tasks (
    task_id           BIGSERIAL PRIMARY KEY,
    charger_id        BIGINT NOT NULL REFERENCES chargers(charger_id) ON DELETE CASCADE,
    assigned_staff_id BIGINT REFERENCES staff(staff_id) ON DELETE SET NULL,
    created_by        BIGINT REFERENCES users(user_id) ON DELETE SET NULL,
    task_type         VARCHAR(20) NOT NULL
                      CHECK (task_type IN ('ROUTINE', 'REPAIR', 'INSPECTION')),
    description       TEXT,
    scheduled_date    DATE NOT NULL,
    started_at        TIMESTAMPTZ,
    completed_at      TIMESTAMPTZ,
    status            VARCHAR(20) NOT NULL DEFAULT 'SCHEDULED'
                      CHECK (status IN ('SCHEDULED', 'IN_PROGRESS', 'DONE', 'CANCELLED')),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (status <> 'DONE' OR completed_at IS NOT NULL)
);

-- 5. Solar Panels, Battery Storage, and Telemetry Logs
CREATE TABLE IF NOT EXISTS solar_panels (
    panel_id              BIGSERIAL PRIMARY KEY,
    station_id            BIGINT NOT NULL REFERENCES stations(station_id) ON DELETE CASCADE,
    code                  VARCHAR(30) NOT NULL UNIQUE,
    capacity_kw           NUMERIC(8, 2) NOT NULL CHECK (capacity_kw > 0),
    current_output_kw     NUMERIC(8, 2) NOT NULL DEFAULT 0.00 CHECK (current_output_kw >= 0),
    status                VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                          CHECK (status IN ('ACTIVE', 'MAINTENANCE', 'OFFLINE')),
    installed_at          DATE DEFAULT CURRENT_DATE,
    last_maintenance_date DATE,
    CHECK (current_output_kw <= capacity_kw)
);

CREATE TABLE IF NOT EXISTS solar_production_logs (
    log_id      BIGSERIAL PRIMARY KEY,
    panel_id    BIGINT NOT NULL REFERENCES solar_panels(panel_id) ON DELETE CASCADE,
    recorded_at TIMESTAMPTZ NOT NULL,
    output_kw   NUMERIC(8, 2) NOT NULL CHECK (output_kw >= 0),
    energy_kwh  NUMERIC(10, 3) NOT NULL CHECK (energy_kwh >= 0),
    UNIQUE (panel_id, recorded_at)
);

CREATE TABLE IF NOT EXISTS battery_storage (
    battery_id         BIGSERIAL PRIMARY KEY,
    station_id         BIGINT NOT NULL REFERENCES stations(station_id) ON DELETE CASCADE,
    code               VARCHAR(30) NOT NULL UNIQUE,
    capacity_kwh       NUMERIC(10, 2) NOT NULL CHECK (capacity_kwh > 0),
    current_charge_kwh NUMERIC(10, 2) NOT NULL DEFAULT 0.00 CHECK (current_charge_kwh >= 0),
    status             VARCHAR(20) NOT NULL DEFAULT 'IDLE'
                       CHECK (status IN ('CHARGING', 'DISCHARGING', 'IDLE', 'MAINTENANCE')),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (current_charge_kwh <= capacity_kwh)
);

CREATE TABLE IF NOT EXISTS battery_logs (
    log_id           BIGSERIAL PRIMARY KEY,
    battery_id       BIGINT NOT NULL REFERENCES battery_storage(battery_id) ON DELETE CASCADE,
    recorded_at      TIMESTAMPTZ NOT NULL,
    charge_level_kwh NUMERIC(10, 2) NOT NULL CHECK (charge_level_kwh >= 0),
    status           VARCHAR(20) NOT NULL
                     CHECK (status IN ('CHARGING', 'DISCHARGING', 'IDLE', 'MAINTENANCE')),
    UNIQUE (battery_id, recorded_at)
);

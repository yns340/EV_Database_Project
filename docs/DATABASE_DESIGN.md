# Target Database Design (Schema v2)

> This document is the **contract** between the database, backend and GUI work.
> Table and column names here should be frozen by **Milestone M1 (8 Dec)**. Any later change → PR that also updates this file.
> Owner: **Yunus** (reviewers: Berke, Sude).

---

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    USERS ||--o| CUSTOMERS : "is a"
    USERS ||--o| STAFF : "is a"
    STATIONS ||--o{ STAFF : "employs"
    STATIONS ||--o{ CHARGERS : "has"
    STATIONS ||--o{ SOLAR_PANELS : "has"
    STATIONS ||--o{ BATTERY_STORAGE : "has"
    CUSTOMERS ||--o{ VEHICLES : "owns"
    CUSTOMERS ||--o{ RESERVATIONS : "makes"
    VEHICLES ||--o{ RESERVATIONS : "reserved for"
    CHARGERS ||--o{ RESERVATIONS : "booked on"
    CUSTOMERS ||--o{ SESSIONS : "charges"
    VEHICLES ||--o{ SESSIONS : "charged in"
    CHARGERS ||--o{ SESSIONS : "hosts"
    RESERVATIONS |o--o| SESSIONS : "fulfilled by"
    SESSIONS ||--o| INVOICES : "generates"
    CUSTOMERS ||--o{ BALANCE_TRANSACTIONS : "has"
    SESSIONS |o--o{ BALANCE_TRANSACTIONS : "paid by"
    CHARGERS ||--o{ MAINTENANCE_TASKS : "requires"
    STAFF |o--o{ MAINTENANCE_TASKS : "assigned to"
    SOLAR_PANELS ||--o{ SOLAR_PRODUCTION_LOGS : "records"
    BATTERY_STORAGE ||--o{ BATTERY_LOGS : "records"
```

Legend: **new in v2** = `users`, `staff`, `stations`, `maintenance_tasks`, `balance_transactions`, `solar_production_logs`, `battery_logs`.

---

## 2. Tables

Common conventions: `BIGINT GENERATED ALWAYS AS IDENTITY` (or `BIGSERIAL`) primary keys, `TIMESTAMPTZ` for all timestamps, `NUMERIC` for money/energy, status columns restricted with `CHECK`, snake_case plural table names.

Allowed connector values (shared by `vehicles` and `chargers`):
`'TYPE2', 'CCS2', 'CHADEMO', 'GBT'`

### 2.1 Identity & roles

**`users`** — supertype for everyone who can log in

| Column | Type | Constraints |
|---|---|---|
| user_id | BIGINT | PK |
| email | VARCHAR(150) | NOT NULL, unique on `LOWER(email)` |
| password_hash | TEXT | NOT NULL (bcrypt) |
| full_name | VARCHAR(120) | NOT NULL |
| role | VARCHAR(20) | NOT NULL, CHECK IN (`ADMIN`,`STAFF`,`CUSTOMER`) |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |
| last_login_at | TIMESTAMPTZ | |

**`customers`** — 1:1 subtype of `users`

| Column | Type | Constraints |
|---|---|---|
| customer_id | BIGINT | PK, FK → users(user_id) ON DELETE CASCADE |
| phone | VARCHAR(30) | |
| balance | NUMERIC(12,2) | NOT NULL DEFAULT 0, CHECK ≥ 0 |

**`staff`** — 1:1 subtype of `users`

| Column | Type | Constraints |
|---|---|---|
| staff_id | BIGINT | PK, FK → users(user_id) ON DELETE CASCADE |
| station_id | BIGINT | FK → stations, NULL allowed (admins / HQ staff) |
| job_title | VARCHAR(60) | e.g. Technician, Operator |
| hire_date | DATE | NOT NULL |

### 2.2 Infrastructure

**`stations`**

| Column | Type | Constraints |
|---|---|---|
| station_id | BIGINT | PK |
| name | VARCHAR(100) | NOT NULL UNIQUE |
| city | VARCHAR(60) | NOT NULL |
| address | VARCHAR(200) | |
| status | VARCHAR(20) | CHECK IN (`ACTIVE`,`INACTIVE`) |
| opened_at | DATE | |

**`chargers`** (changed: `location` → `station_id`)

| Column | Type | Constraints |
|---|---|---|
| charger_id | BIGINT | PK |
| station_id | BIGINT | NOT NULL FK → stations |
| code | VARCHAR(30) | NOT NULL UNIQUE (e.g. `ANK1-C03`) |
| model | VARCHAR(100) | NOT NULL |
| connector_type | VARCHAR(20) | NOT NULL, CHECK IN connector list |
| power_kw | NUMERIC(6,2) | CHECK > 0 |
| cost_per_kwh | NUMERIC(8,4) | CHECK ≥ 0 |
| status | VARCHAR(20) | CHECK IN (`AVAILABLE`,`OCCUPIED`,`MAINTENANCE`,`OUT_OF_SERVICE`) |
| maintenance_interval_days | INTEGER | DEFAULT 90, CHECK > 0 |
| last_maintenance_date | DATE | |
| next_maintenance_date | DATE | CHECK ≥ last_maintenance_date |

**`solar_panels`** (changed: `location` → `station_id`)
`panel_id` PK · `station_id` FK · `capacity_kw` · `status` (`ACTIVE`,`MAINTENANCE`,`OFFLINE`) · `installed_at` · `last_maintenance_date`

**`solar_production_logs`** (new)
`log_id` PK · `panel_id` FK · `recorded_at` TIMESTAMPTZ · `output_kw` · `energy_kwh` (≥ 0) · UNIQUE(`panel_id`,`recorded_at`)

**`battery_storage`** (changed: `location` → `station_id`)
`battery_id` PK · `station_id` FK · `capacity_kwh` · `current_charge_kwh` (0 ≤ x ≤ capacity) · `status` · `updated_at`

**`battery_logs`** (new)
`log_id` PK · `battery_id` FK · `recorded_at` · `charge_level_kwh` · `status` · UNIQUE(`battery_id`,`recorded_at`)

### 2.3 Customer side

**`vehicles`** — unchanged except `connector_type` CHECK; `customer_id` FK → customers.

**`reservations`**

| Column | Type | Constraints |
|---|---|---|
| reservation_id | BIGINT | PK |
| customer_id, vehicle_id, charger_id | BIGINT | FKs |
| reserved_start, reserved_end | TIMESTAMPTZ | CHECK end > start, max duration (e.g. ≤ 4 h) |
| status | VARCHAR(20) | CHECK IN (`CONFIRMED`,`CANCELLED`,`COMPLETED`,`NO_SHOW`) |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |
| — | — | `EXCLUDE USING gist (charger_id WITH =, tstzrange(reserved_start, reserved_end, '[)') WITH &&) WHERE (status = 'CONFIRMED')` |

**`sessions`** — mostly unchanged

| Change | Detail |
|---|---|
| Partial unique index | Only one open session per charger: `UNIQUE (charger_id) WHERE end_time IS NULL`; same for `vehicle_id`. |
| `duration_minutes` | Computed from `end_time - start_time` inside the finish procedure (not passed from Python). |
| CHECK | `end_time IS NULL OR end_time >= start_time` |
| `customer_id` | Kept although derivable from `vehicle_id` → **documented intentional denormalization** (fast revenue queries, keeps history if a vehicle is transferred). |

**`invoices`** — unchanged (+ optional `invoice_no` like `INV-2026-000123`).

**`balance_transactions`** (new)

| Column | Type | Constraints |
|---|---|---|
| txn_id | BIGINT | PK |
| customer_id | BIGINT | NOT NULL FK |
| session_id | BIGINT | FK, NULL for top-ups |
| txn_type | VARCHAR(20) | CHECK IN (`TOP_UP`,`SESSION_PAYMENT`,`REFUND`,`ADJUSTMENT`) |
| amount | NUMERIC(12,2) | CHECK > 0 |
| balance_after | NUMERIC(12,2) | CHECK ≥ 0 |
| created_by | BIGINT | FK → users (who performed it) |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 2.4 Operations

**`maintenance_tasks`** (new)

| Column | Type | Constraints |
|---|---|---|
| task_id | BIGINT | PK |
| charger_id | BIGINT | NOT NULL FK |
| assigned_staff_id | BIGINT | FK → staff, NULL = unassigned |
| created_by | BIGINT | FK → users |
| task_type | VARCHAR(20) | CHECK IN (`ROUTINE`,`REPAIR`,`INSPECTION`) |
| description | TEXT | |
| scheduled_date | DATE | NOT NULL |
| started_at, completed_at | TIMESTAMPTZ | |
| status | VARCHAR(20) | CHECK IN (`SCHEDULED`,`IN_PROGRESS`,`DONE`,`CANCELLED`) |
| — | — | CHECK (`status <> 'DONE'` OR `completed_at IS NOT NULL`) |

**Overdue** = `status IN ('SCHEDULED','IN_PROGRESS') AND scheduled_date < CURRENT_DATE`.

---

## 3. ALTER TABLE demonstrations (`03_alter.sql`)

Proposal promises ALTER TABLE usage during development. Keep real, meaningful examples, e.g.:
- `ALTER TABLE sessions ADD COLUMN solar_battery_kwh ...` (existing)
- `ALTER TABLE chargers ADD COLUMN maintenance_interval_days ...`
- `ALTER TABLE invoices ADD COLUMN invoice_no ...`

---

## 4. Indexes (`04_indexes.sql`)

| Index | Purpose |
|---|---|
| `sessions(start_time)` | **Proposal requirement** — date-range revenue / busiest-hour queries |
| `sessions(charger_id, start_time)` | Per-charger / per-station history |
| `sessions(customer_id)` | Customer history, joins |
| `UNIQUE sessions(charger_id) WHERE end_time IS NULL` | One active session per charger |
| `chargers(connector_type, status)` | Free compatible charger search |
| `UNIQUE users(LOWER(email))` | Case-insensitive login |
| `maintenance_tasks(scheduled_date) WHERE status IN ('SCHEDULED','IN_PROGRESS')` | Overdue list (partial index) |
| `solar_production_logs(panel_id, recorded_at)`, `battery_logs(battery_id, recorded_at)` | Time-series charts |
| GiST index created by the reservation `EXCLUDE` constraint | Overlap check |
| *(could-have)* `pg_trgm` GIN on `users.full_name`, `vehicles.license_plate` | Fast `ILIKE '%...%'` search |

Report deliverable: one `EXPLAIN ANALYZE` before/after screenshot for `idx_sessions_start_time` on the seeded data.

---

## 5. Views (`05_views.sql`)

| View | Used by | Content |
|---|---|---|
| `v_monthly_customer_revenue` | Admin reports | existing |
| `v_station_daily_revenue` | Admin reports | station × day: sessions, kWh, revenue |
| `v_station_monthly_revenue` | Admin reports | station × month |
| `v_station_hourly_load` | Admin/Staff | station × day-of-week × hour: session count, avg duration → **busiest hours heatmap** |
| `v_overdue_maintenance` | Staff/Admin | overdue tasks + chargers past `next_maintenance_date` |
| `v_charger_status_board` | Staff | every charger with station, status, active session, next reservation |
| `v_customer_outstanding` | Staff/Admin | sessions with `payment_status = 'FAILED'` |

---

## 6. Functions & Procedures (`06_functions_procedures.sql`)

| Name | Kind | Purpose |
|---|---|---|
| `calculate_session_cost(p_session_id)` | PROCEDURE | existing — `energy_kwh × applied_tariff` |
| `sp_finish_session(p_session_id, p_energy_kwh, p_solar_battery_kwh)` | PROCEDURE | sets `end_time`, computes duration, calls cost procedure (invoice + charger status via triggers) |
| `fn_pay_session(p_session_id, p_by_user)` | FUNCTION → BOOLEAN | locks customer row (`FOR UPDATE`), deducts balance, writes `balance_transactions`, sets `PAID`; returns FALSE and sets `FAILED` if insufficient |
| `sp_top_up_balance(p_customer_id, p_amount, p_by_user)` | PROCEDURE | increases balance + writes `balance_transactions` |
| `fn_available_chargers(p_vehicle_id, p_start, p_end, p_station_id DEFAULT NULL)` | FUNCTION → TABLE | compatible connector, not in maintenance, no overlapping confirmed reservation, no open session — **proposal DQL requirement** |

## 7. Triggers (`07_triggers.sql`)

| Trigger | Event | Action |
|---|---|---|
| `trg_create_invoice` | AFTER UPDATE OF end_time, total_cost ON sessions | existing — upsert invoice |
| `trg_validate_session_start` | BEFORE INSERT ON sessions | vehicle belongs to customer, connector matches, charger `AVAILABLE` (or reserved by this customer), minimum balance → otherwise `RAISE EXCEPTION` |
| `trg_charger_status_on_session` | AFTER INSERT / UPDATE OF end_time ON sessions | charger → `OCCUPIED` / `AVAILABLE`; linked reservation → `COMPLETED` |
| `trg_maintenance_status` | AFTER UPDATE OF status ON maintenance_tasks | `IN_PROGRESS` → charger `MAINTENANCE`; `DONE` → charger `AVAILABLE`, `last_maintenance_date = completed date`, `next_maintenance_date = + interval` |

## 8. Roles, Grants, RLS (`08_roles_grants.sql`, `09_rls.sql`)

See `RBAC_AND_SEARCH.md`.

---

## 9. Seed data targets (`scripts/seed.py`)

Dashboards are only convincing with realistic volume:

| Entity | Count |
|---|---|
| Stations | 3–4 (e.g. Ankara, İstanbul, İzmir) |
| Chargers | ~15 (mixed connectors / power) |
| Users | 1–2 admins, 5 staff, ~60 customers |
| Vehicles | ~80 (real EV models + battery sizes) |
| Sessions | ~1,500 over the last 90 days with realistic peak hours (08–10, 17–20) |
| Reservations | ~300 (some cancelled / no-show) |
| Maintenance tasks | ~40 (some overdue on purpose) |
| Energy logs | hourly for 30 days per panel / battery |

Fixed demo logins (documented in README): `admin@ev.local`, `staff@ev.local`, `customer@ev.local`.

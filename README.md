# Electric Vehicle (EV) Charging Station Management System

**Course:** CENG454 — Database Applications (2026–2027 Fall) · **Group G24**  
**Team Members:**
- **Yunus Recepoğlu** (`23118080019`) — Database Design, DDL, Views, Indexes, Triggers, Stored Procedures, PostgreSQL RBAC & RLS
- **Berke Kocakavak** (`23118080059`) — Backend Services, DML Operations, Transactions, Dynamic SQL Search Builders & Tooling
- **Sude Nur Özmen** (`22118080052`) — Streamlit Multipage GUI, Analytical DQL Queries & Dashboards

A full-stack **PostgreSQL 19 + Python (`psycopg` v3, `bcrypt`) + Streamlit** management platform for multi-station EV charging networks, featuring **two-layer Role-Based Access Control (Application + PostgreSQL `GRANT`/`REVOKE` + Row-Level Security)**, **parameterized SQL search & filtering**, **GiST reservation overlap prevention**, **automated trigger-based invoicing**, **two-step atomic wallet transactions**, and **station solar/battery telemetry**.

---

## 1. Repository Structure

```text
EV_Database_Project/
├── db/                              # Numbered PostgreSQL 19 DDL/DML/RBAC scripts (executed in order)
│   ├── 01_extensions.sql            # btree_gist (overlap exclusion) & pg_trgm (ILIKE search)
│   ├── 02_tables.sql                # 14 normalized tables (3NF) + GiST reservation constraint
│   ├── 03_alter.sql                 # Explicit ALTER TABLE schema evolution statements
│   ├── 04_indexes.sql               # B-Tree, partial active-session unique, and GIN trigram indexes
│   ├── 05_views.sql                 # 7 revenue, peak-hour, overdue-maintenance & status views
│   ├── 06_functions_procedures.sql  # Cost calculation, finish/pay procedures, compatible charger search
│   ├── 07_triggers.sql              # Session validation, invoice creation, charger & maintenance sync
│   ├── 08_roles_grants.sql          # PostgreSQL roles (ev_admin, ev_staff, ev_customer) & column GRANTs
│   └── 09_rls.sql                   # Row-Level Security isolating customer-owned records
├── backend/
│   ├── db.py                        # Role-aware DB connections + per-transaction RLS context
│   ├── models.py                    # Domain enums, CurrentUser, PageResult
│   ├── security.py                  # bcrypt password hashing & service-level RBAC guards
│   ├── queries/
│   │   ├── builder.py               # Safe dynamic WHERE / ILIKE / ORDER BY / LIMIT-OFFSET SQL builder
│   │   └── report_queries.py        # Analytical DQL queries + live EXPLAIN ANALYZE runner
│   └── services/                    # Auth, User, Station, Charger, Vehicle, Reservation,
│                                    # Session, Payment, Maintenance, and Energy services
├── app/
│   ├── main.py                      # Streamlit entry point & role-segmented st.navigation()
│   ├── auth_guard.py                # Page-level RBAC enforcement
│   ├── components/filters.py        # Reusable SQL pagination & Admin SQL Inspector
│   └── pages/                       # Role-specific pages (admin/, staff/, customer/, shared/)
├── scripts/
│   ├── init_db.py                   # Creates DB (if missing), runs db/*.sql, syncs role passwords
│   ├── seed.py                      # Populates stations, chargers, 1,200+ sessions & demo accounts
│   └── start_local_pg.py            # Windows helper to init/start UTF-8 PostgreSQL 19 locally
├── tests/                           # Unit & live PostgreSQL 19 end-to-end RBAC/RLS/GiST tests
├── docs/                            # Architecture decisions, ER design, RBAC/search spec & roadmap
├── requirements.txt
└── .env.example
```

---

## 2. Clean Setup & Installation Guide

### Step 1: PostgreSQL 19
Install **PostgreSQL 19**:
- **Windows:** Download from the [EDB PostgreSQL Downloads](https://www.enterprisedb.com/downloads/postgres-postgresql-downloads) page.  
  *(Note for Turkish Windows 11 systems: if the EDB installer leaves `data/` uninitialized due to the `Turkish_Türkiye` locale bug, simply run `python scripts/start_local_pg.py` after Step 3 — it initializes a clean UTF-8 cluster under `%LOCALAPPDATA%\PostgreSQL19\data` and starts PostgreSQL on `127.0.0.1:5432`.)*
- **macOS:** Install **Postgres.app (PostgreSQL 19)** from [postgresapp.com](https://postgresapp.com) and click **Initialize / Start**.

### Step 2: Python Virtual Environment
```powershell
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Step 3: Environment Variables (`.env`)
Copy `.env.example` to `.env` and set your PostgreSQL superuser/owner password (`DB_PASSWORD`) and local role passwords:
```powershell
# Windows
Copy-Item .env.example .env
```
```bash
# macOS / Linux
cp .env.example .env
```
Ensure `DB_USE_ROLE_ACCOUNTS=true` in `.env` so the application connects using dedicated PostgreSQL roles (`ev_app_auth`, `ev_app_admin`, `ev_app_staff`, `ev_app_customer`).

### Step 4: Initialize Schema & Load Demo Dataset
```bash
# 1. Create `ev_charging` (if missing), reset schema, apply db/01..09_*.sql, and sync role passwords:
python scripts/init_db.py --reset

# 2. Populate realistic stations, chargers, vehicles, 1,200 sessions, overdue tasks & energy logs:
python scripts/seed.py
```
*(Tip: Running `python scripts/init_db.py --reset` without `seed.py` leaves an empty, production-clean schema.)*

### Step 5: Launch the Application
```bash
streamlit run app/main.py
```
Open **http://localhost:8501** in your browser.

---

## 3. Demo Accounts & Role-Based Access Control (RBAC)

When `scripts/seed.py` is executed, the following accounts are available:

| Role | Email | Password | PostgreSQL Login Role | Key Capabilities & Restrictions |
|---|---|---|---|---|
| **ADMIN** | `admin@ev.local` | `Admin123!` | `ev_app_admin` | Full control: stations & chargers CRUD, tariff (`cost_per_kwh`) updates, `STAFF`/`ADMIN` account creation, daily/monthly revenue reports, busiest-hours heatmap, live `EXPLAIN ANALYZE`, and SQL query inspector. |
| **STAFF** | `staff@ev.local` | `Staff123!` | `ev_app_staff` | Station operations: live charger status board, start/finish sessions, reservations, customer lookup, cash-desk wallet top-ups, assigned maintenance updates, solar/battery logs. **Blocked in UI, Python services, and PostgreSQL `GRANT`s** from altering `cost_per_kwh`, reading `password_hash`, or viewing revenue views. |
| **CUSTOMER** | `customer@ev.local` | `Customer123!` | `ev_app_customer` | Self-service: register EVs, search compatible free chargers (`fn_available_chargers`), book non-overlapping reservations, start/stop charging, top up wallet, view auto-generated invoices. **Isolated by PostgreSQL Row-Level Security (`09_rls.sql`)** to own rows only. |

---

## 4. SQL Search & Filtering Architecture

All list screens execute filtering, sorting, and pagination **inside PostgreSQL** via [backend/queries/builder.py](backend/queries/builder.py):
- **Parameterized predicates only:** user inputs are bound as query parameters (`%(p_1)s`), with `ILIKE` wildcards escaped.
- **Whitelisted sorting:** `ORDER BY` columns are validated against per-screen whitelists (`psycopg.sql`).
- **Windowed pagination:** `COUNT(*) OVER ()` returns total matching rows alongside `LIMIT` / `OFFSET` slices.
- **Admin SQL Inspector:** `ADMIN` users can expand *"Executed SQL Query"* on search screens during live demonstrations to inspect the exact SQL statement sent to PostgreSQL.

---

## 5. Requirements Traceability

| ID | Requirement | Source | Implementation |
|---|---|---|---|
| **R1** | Core tables (`users`, `customers`, `staff`, `stations`, `vehicles`, `chargers`, `reservations`, `sessions`, `invoices`, `balance_transactions`, `maintenance_tasks`) | Proposal DDL | `db/02_tables.sql` |
| **R2** | Renewable energy tables (`solar_panels`, `battery_storage` + telemetry logs) | Proposal DDL | `db/02_tables.sql`, `backend/services/energy_service.py` |
| **R3** | `ALTER TABLE` schema updates during development | Proposal DDL | `db/03_alter.sql` |
| **R4** | Monthly revenue SQL Views | Proposal DDL | `db/05_views.sql` (`v_monthly_customer_revenue`, `v_station_monthly_revenue`) |
| **R5** | Session date B-Tree index (`idx_sessions_start_time`) + planner proof | Proposal DDL | `db/04_indexes.sql`, `app/pages/admin/overview.py` (`EXPLAIN ANALYZE`) |
| **R6** | Insert users, vehicles, and overlap-safe reservations (`EXCLUDE USING gist`) | Proposal DML | `db/02_tables.sql`, `auth_service.py`, `vehicle_service.py`, `reservation_service.py` |
| **R7** | Update session duration, kWh, and cost on completion | Proposal DML | `db/06_functions_procedures.sql` (`sp_finish_session`) |
| **R8** | Trigger automatically creates invoice when session finishes | Proposal DML | `db/07_triggers.sql` (`trg_create_invoice`) |
| **R9** | Stored procedure calculates session cost from tariff × kWh | Proposal DML | `db/06_functions_procedures.sql` (`calculate_session_cost`) |
| **R10** | Atomic wallet payment transaction with row locking (`FOR UPDATE`) | Proposal DML | `db/06_functions_procedures.sql` (`fn_pay_session`), `payment_service.py` |
| **R11** | Daily and monthly station revenue DQL queries | Proposal DQL | `db/05_views.sql`, `backend/queries/report_queries.py` |
| **R12** | Busiest hours of stations DQL query & heatmap | Proposal DQL | `v_station_hourly_load`, `app/pages/admin/overview.py` |
| **R13** | Find free chargers compatible with a specific vehicle | Proposal DQL | `fn_available_chargers` (`db/06_functions_procedures.sql`), `portal.py` |
| **R14** | List overdue maintenance tasks | Proposal DQL | `v_overdue_maintenance` (`db/05_views.sql`), `maintenance.py` |
| **R15** | **RBAC with clearly defined `ADMIN` and `STAFF` roles** | **Instructor Feedback** | `db/08_roles_grants.sql`, `db/09_rls.sql`, `backend/security.py`, `app/main.py` |
| **R16** | **Search & filtering functionality using SQL queries** | **Instructor Feedback** | `backend/queries/builder.py`, `db/04_indexes.sql` (`pg_trgm`), all list pages |
| **R17** | Streamlit graphical user interface | Proposal Tech | `app/` |

---

## 6. Running Automated Tests

With PostgreSQL 19 running and seeded:
```bash
pytest -v
```
`tests/test_live_db.py` verifies three-role authentication, PostgreSQL-enforced `InsufficientPrivilege` when `ev_app_staff` attempts tariff edits or revenue view reads, RLS customer isolation, GiST reservation overlap rejection, automatic trigger invoice creation, and the two-step `FAILED → TOP_UP → PAID` session settlement flow.

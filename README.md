# Electric Vehicle (EV) Charging Station Management System

**Course:** CENG454 — Database Applications (2026–2027 Fall) · **Group G24**  
**Team Members:**
- **Yunus Recepoğlu** (`23118080019`) — Database Design, DDL, Views, Indexes, Triggers, Stored Procedure & PostgreSQL RBAC (`GRANT`/`REVOKE`)
- **Berke Kocakavak** (`23118080059`) — Backend Services, DML Operations, Transactions (`FOR UPDATE`), Parameterized SQL Search Builders & Tooling
- **Sude Nur Özmen** (`22118080052`) — Streamlit Multipage GUI, Analytical DQL Queries, Data Dictionary Inspector & Dashboards

A full-stack **PostgreSQL 19 + Python (`psycopg` v3, `bcrypt`) + Streamlit** management platform for multi-station EV charging networks, featuring **two-layer Role-Based Access Control (Application + PostgreSQL table/column `GRANT`/`REVOKE`)**, **parameterized SQL search & filtering (`UPPER(...) LIKE UPPER(...)`, `IN`, `BETWEEN`, `ORDER BY`)**, **transaction-locked reservation overlap checks (`SELECT ... FOR UPDATE`)**, **automated trigger-based invoicing**, **two-step atomic wallet payments**, and **station solar/battery telemetry**.

---

## 1. Repository Structure

```text
EV_Database_Project/
├── db/                              # Numbered PostgreSQL 19 SQL scripts (executed in order)
│   ├── 01_tables.sql                # 14 normalized tables (3NF) + PK / FK / UNIQUE / CHECK constraints
│   ├── 02_alter.sql                 # Explicit ALTER TABLE ... ADD COLUMN statements
│   ├── 03_indexes.sql               # B-Tree and function-based UPPER/LOWER indexes
│   ├── 04_views.sql                 # 7 revenue, peak-hour, overdue-maintenance & status views
│   ├── 05_procedures.sql            # calculate_session_cost stored procedure
│   ├── 06_triggers.sql              # Invoice auto-creation and charger/maintenance status triggers
│   ├── 07_roles_grants.sql          # PostgreSQL roles (ev_admin, ev_staff, ev_customer) & column GRANTs
│   └── 08_comments.sql              # COMMENT ON TABLE / COLUMN metadata for Data Dictionary queries
├── backend/
│   ├── db.py                        # Role-aware DB connections & transaction context manager
│   ├── models.py                    # Domain enums, CurrentUser, PageResult
│   ├── security.py                  # bcrypt password hashing & service-level RBAC guards
│   ├── queries/
│   │   ├── builder.py               # Parameterized WHERE / LIKE / IN / ORDER BY / pagination SQL builder
│   │   └── report_queries.py        # Analytical DQL queries & Data Dictionary metadata inspector
│   └── services/                    # Auth, User, Station, Charger, Vehicle, Reservation,
│                                    # Session, Payment, Maintenance, and Energy services
├── app/
│   ├── main.py                      # Streamlit entry point & role-segmented st.navigation()
│   ├── auth_guard.py                # Page-level RBAC enforcement
│   ├── components/filters.py        # Reusable SQL pagination & Admin SQL Inspector
│   └── pages/                       # Role-specific pages (admin/, staff/, customer/, shared/)
├── scripts/
│   ├── init_db.py                   # Creates DB & roles (if missing), runs db/*.sql, syncs passwords
│   ├── seed.py                      # Populates stations, chargers, 1,200+ sessions & demo accounts
│   └── start_local_pg.py            # Windows helper to init/start UTF-8 PostgreSQL 19 locally
├── tests/                           # Unit & live PostgreSQL 19 end-to-end RBAC/transaction tests
├── docs/                            # Architecture decisions, ER design, RBAC/search spec & roadmap
├── requirements.txt
└── .env.example
```

---

## 2. Clean Setup & Installation Guide

### Step 1: PostgreSQL 19
Install **PostgreSQL 19**:
- **Windows:** Download from [EDB PostgreSQL Downloads](https://www.enterprisedb.com/downloads/postgres-postgresql-downloads).  
  *(Note for Turkish Windows 11 systems: if the EDB installer leaves `data/` uninitialized due to the `Turkish_Türkiye` locale bug, run `python scripts/start_local_pg.py` after Step 3 to initialize a UTF-8 cluster under `%LOCALAPPDATA%\PostgreSQL19\data` and start PostgreSQL on `127.0.0.1:5432`.)*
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
Copy `.env.example` to `.env` and fill in your local PostgreSQL owner password (`DB_PASSWORD`) and role passwords:
```powershell
Copy-Item .env.example .env   # Windows
# cp .env.example .env        # macOS / Linux
```

### Step 4: Initialize Schema & Load Demo Dataset
```bash
# 1. Create `ev_charging` (if missing), reset schema, apply db/01..08_*.sql, and sync role passwords:
python scripts/init_db.py --reset

# 2. Populate realistic stations, chargers, vehicles, 1,200 sessions, overdue tasks & energy logs:
python scripts/seed.py
```

### Step 5: Launch the Application
```bash
streamlit run app/main.py
```
Open **http://localhost:8501** in your browser.

---

## 3. Demo Accounts & Role-Based Access Control (RBAC)

| Role | Email | Password | PostgreSQL Login Role | Key Capabilities & Restrictions |
|---|---|---|---|---|
| **ADMIN** | `admin@ev.local` | `Admin123!` | `ev_app_admin` | Full control: stations & chargers CRUD, tariff (`cost_per_kwh`) updates, `STAFF`/`ADMIN` account creation, daily/monthly revenue reports, busiest-hours heatmap, Data Dictionary viewer, and SQL query inspector. |
| **STAFF** | `staff@ev.local` | `Staff123!` | `ev_app_staff` | Station operations: live charger status board, start/finish sessions, reservations, customer lookup, cash-desk wallet top-ups, assigned maintenance updates, solar/battery logs. **Blocked in UI, Python services, and PostgreSQL column `GRANT`s** from altering `cost_per_kwh`, reading `password_hash`, or viewing revenue views. |
| **CUSTOMER** | `customer@ev.local` | `Customer123!` | `ev_app_customer` | Self-service: register EVs, search compatible free chargers, book non-overlapping reservations, start/stop charging, top up wallet, view auto-generated invoices (`WHERE customer_id = %s` isolation). |

---

## 4. Requirements Traceability

| ID | Requirement | Source | Implementation |
|---|---|---|---|
| **R1** | Core tables (`users`, `customers`, `staff`, `stations`, `vehicles`, `chargers`, `reservations`, `sessions`, `invoices`, `balance_transactions`, `maintenance_tasks`) | Proposal DDL | `db/01_tables.sql`, `db/08_comments.sql` |
| **R2** | Renewable energy tables (`solar_panels`, `battery_storage` + telemetry logs) | Proposal DDL | `db/01_tables.sql`, `backend/services/energy_service.py` |
| **R3** | `ALTER TABLE` schema updates during development | Proposal DDL | `db/02_alter.sql` |
| **R4** | Monthly revenue SQL Views | Proposal DDL | `db/04_views.sql` (`v_monthly_customer_revenue`, `v_station_monthly_revenue`) |
| **R5** | Session date B-Tree index (`idx_sessions_start_time`) & function-based indexes | Proposal DDL | `db/03_indexes.sql`, Data Dictionary tab (`overview.py`) |
| **R6** | Insert users, vehicles, and overlap-checked reservations (`FOR UPDATE`) | Proposal DML | `auth_service.py`, `vehicle_service.py`, `reservation_service.py` |
| **R7** | Update session duration, kWh, and cost on completion | Proposal DML | `session_service.py`, `db/05_procedures.sql` |
| **R8** | Trigger automatically creates invoice when session finishes | Proposal DML | `db/06_triggers.sql` (`trg_create_invoice`) |
| **R9** | Stored procedure calculates session cost from tariff × kWh | Proposal DML | `db/05_procedures.sql` (`calculate_session_cost`) |
| **R10** | Atomic wallet payment transaction with row locking (`FOR UPDATE`) | Proposal DML | `backend/services/payment_service.py` |
| **R11** | Daily and monthly station revenue DQL queries | Proposal DQL | `db/04_views.sql`, `backend/queries/report_queries.py` |
| **R12** | Busiest hours of stations DQL query & heatmap (`TO_CHAR`) | Proposal DQL | `v_station_hourly_load`, `app/pages/admin/overview.py` |
| **R13** | Find free chargers compatible with a specific vehicle (`NOT IN` subquery) | Proposal DQL | `charger_service.find_available_chargers`, `portal.py` |
| **R14** | List overdue maintenance tasks | Proposal DQL | `v_overdue_maintenance` (`db/04_views.sql`), `maintenance.py` |
| **R15** | **RBAC with clearly defined `ADMIN` and `STAFF` roles** | **Instructor Feedback** | `db/07_roles_grants.sql`, `backend/security.py`, `app/main.py` |
| **R16** | **Search & filtering functionality using SQL queries** | **Instructor Feedback** | `backend/queries/builder.py` (`UPPER(...) LIKE UPPER(...)`, `IN`, `ORDER BY`) |
| **R17** | Streamlit graphical user interface | Proposal Tech | `app/` |

---

## 5. Running Automated Tests

With PostgreSQL 19 running and seeded:
```bash
pytest -v
```

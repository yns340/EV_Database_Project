# Project Roadmap — EV Charging Station Management System

**Course:** CENG454 Database Applications · **Group:** G24 (Berke Kocakavak, Sude Nur Özmen, Yunus Recepoğlu)
**Start:** Sat 5 Dec 2026 · **Deadline:** Thu 17 Dec 2026 · **Available time:** 12 days

Related documents: [DECISIONS.md](DECISIONS.md) · [DATABASE_DESIGN.md](DATABASE_DESIGN.md) · [RBAC_AND_SEARCH.md](RBAC_AND_SEARCH.md)

---

## 1. Priorities (MoSCoW)

| Priority | Scope |
|---|---|
| **MUST** (graded / promised) | RBAC admin + staff + customer (app + DB grants) · SQL search/filter on all list screens · all proposal items (tables, ALTER, view, index, trigger, procedure, transaction, revenue / busiest hours / free compatible charger / overdue maintenance queries) · `stations`, `maintenance_tasks`, `balance_transactions`, reservation overlap constraint · Streamlit GUI · seed data · live demo |
| **SHOULD** | Row-level security · energy logs + dashboard · charger status triggers · `EXPLAIN ANALYZE` index evidence · smoke tests (pytest) |
| **COULD** | `pg_trgm` fuzzy search · materialized view for monthly revenue · audit log of admin actions · CSV export · "Show SQL" expander |
| **WON'T** (this term) | Time-of-use tariffs · multiple connectors per charger · real payment gateway · solar/battery share in pricing |

Rule: **no COULD item is started before all MUST items are merged.**

---

## 2. Target repository structure

```text
EV_Database_Project/
├── db/                      # Yunus – numbered SQL files (see DATABASE_DESIGN.md)
├── scripts/
│   ├── init_db.py           # Berke – runs db/*.sql in order, --reset option
│   └── seed.py              # Berke – realistic demo data
├── app/                     # Sude – Streamlit
│   ├── main.py              # entry point: login + st.navigation per role
│   ├── auth_guard.py        # require_role()
│   ├── components/          # filter panels, tables, charts
│   └── pages/
│       ├── customer/        # dashboard, vehicles, find_charger, reservations, sessions, wallet
│       ├── staff/           # status_board, sessions_ops, reservations, customers, maintenance, energy
│       └── admin/           # stations_chargers, users, reports, energy
├── backend/                 # Berke
│   ├── db.py                # connection per role, set app.current_user_id
│   ├── models.py            # CurrentUser dataclass, enums
│   ├── services/            # auth, customer, vehicle, charger, reservation, session, payment, maintenance, energy
│   └── queries/             # search builders + report queries (reports: Sude)
├── tests/                   # smoke tests
├── docs/                    # this folder + ER diagram image + report
├── requirements.txt
├── .env.example
└── README.md
```

---

## 3. Owners

| Area | Owner | Reviewer |
|---|---|---|
| Schema, constraints, indexes, views, triggers, procedures, DB roles, RLS, ER diagram | **Yunus** | Berke |
| Setup scripts, connection mgmt, auth, services, transactions, search query builders, seed data, bug fixes | **Berke** | Yunus |
| Streamlit app, navigation per role, pages, filter components, report/DQL queries, charts | **Sude** | Berke |
| README, demo script | All (each writes their own part) | — |

---

## 4. Milestones

```mermaid
flowchart LR
    M0["M0 · Sat 5 Dec<br/>Decisions + setup"] --> M1["M1 · Tue 8 Dec<br/>Schema v2 frozen,<br/>login for 3 roles"]
    M1 --> M2["M2 · Fri 11 Dec<br/>Feature complete<br/>(all MUST)"]
    M2 --> M3["M3 · Sun 13 Dec<br/>Feature freeze,<br/>SHOULD items done"]
    M3 --> M4["M4 · Wed 16 Dec<br/>Code freeze,<br/>demo rehearsed, v1.0 tag"]
    M4 --> D["Thu 17 Dec<br/>Delivery"]
```

| Milestone | Exit criteria |
|---|---|
| **M0** | Docs merged, decisions D-01…D-12 closed, everyone has PostgreSQL 19 + venv running, branch protection on |
| **M1** | `python scripts/init_db.py --reset` builds schema v2 on every machine · minimal seed · login works for admin/staff/customer and shows a different menu per role |
| **M2** | Every MUST feature works end-to-end through the GUI on seed data · search/filter on all list screens · DB grants applied |
| **M3** | RLS, energy dashboard, triggers for charger status, tests, EXPLAIN evidence · only bug fixes after this point |
| **M4** | Clean-machine install tested from README · demo rehearsed · tag `v1.0` |

---

## 5. Day-by-day plan

| Day | Yunus (DB) | Berke (Backend) | Sude (GUI / DQL) |
|---|---|---|---|
| **Sat 5 Dec** | Review & merge docs PR · add collaborators + branch protection | Install PostgreSQL · `requirements.txt`, `.env.example` | Install PostgreSQL · Streamlit "hello" running |
| **Sun 6 Dec** | `db/01_extensions`, `02_tables` (all v2 tables) | `scripts/init_db.py` · `backend/db.py` · fix `register_customer` / `add_vehicle` upsert bugs | `app/main.py` skeleton · login & register pages · role-based `st.navigation` with fake user |
| **Mon 7 Dec** | Constraints: EXCLUDE, partial uniques, CHECKs · `03_alter`, `04_indexes` · ER diagram draft | `auth_service` on `users` (bcrypt, `is_active`, `last_login_at`) · minimal seed (3 demo logins) | Customer pages UI: dashboard, vehicles, wallet (against stub services) |
| **Tue 8 Dec** ⭐ M1 | `06_functions_procedures` (finish, pay, top-up, `fn_available_chargers`) | `vehicle`, `charger`, `reservation` services · role → connection mapping | Find-charger + reservations pages · connect login to real `auth_service` |
| **Wed 9 Dec** | `07_triggers` (validate start, charger status, maintenance) · `05_views` v1 | `session_service` + `payment_service` (new 2-step flow D-09) · `search_sessions`, `search_chargers` | Staff pages: status board, start/finish session, reservations list with filters |
| **Thu 10 Dec** | `08_roles_grants.sql` · test each role in `psql` | `search_customers`, `search_reservations`, `search_maintenance` · `maintenance_service` · `require_role` in services | Admin pages: stations & chargers CRUD, users management · reusable `filter_panel` |
| **Fri 11 Dec** ⭐ M2 | Report views (daily/monthly per station, hourly load, overdue) | `scripts/seed.py` full volume (≈1,500 sessions, peak hours, overdue tasks) | Reports page: revenue charts, busiest-hours heatmap, top customers, overdue list |
| **Sat 12 Dec** | `09_rls.sql` + energy log tables polish | Energy services · `set_config('app.current_user_id')` per transaction | Energy dashboard (solar output, battery level per station) · maintenance pages |
| **Sun 13 Dec** ⭐ M3 | `EXPLAIN ANALYZE` before/after index evidence (shown in demo) | Smoke tests: invoice trigger, overlap rejected, insufficient balance → FAILED, staff price update → permission denied | UI polish, empty states, error messages · bug bash together |
| **Mon 14 Dec** | Buffer: finish any open MUST/SHOULD item · `psql` demo scripts for RBAC / triggers | Buffer: bug fixes from bug bash | Buffer: UI fixes · "Show SQL" expander (could-have) |
| **Tue 15 Dec** | Fresh-install test on another machine (clone → `init_db` → `seed` → `streamlit run`) | README rewrite (setup, demo accounts, run commands) | Demo script: which role, which screen, which requirement (§8) |
| **Wed 16 Dec** ⭐ M4 | Final review · tag `v1.0` | Final bug fixes | Demo rehearsal (all three, timed) |
| **Thu 17 Dec** | **Delivery: repo + live demo** | | |

> [!IMPORTANT]
> Sude should not wait for the backend: from day 1, build pages against the **service function signatures in §7** with stub return values, then swap to real services as they are merged.

---

## 6. Known issues from the initial code review (fix in schema v2)

| # | Where | Issue | Fix |
|---|---|---|---|
| K1 | `register_customer` | `ON CONFLICT (email) DO UPDATE` silently overwrites an existing user's name and returns their ID | Plain INSERT; catch `UniqueViolation` → "email already registered" |
| K2 | `add_vehicle` | `ON CONFLICT (license_plate) DO UPDATE` lets anyone modify another customer's vehicle | Plain INSERT; error on duplicate plate |
| K3 | `finish_session_and_pay` | Insufficient balance rolls back the whole session close; session stays open, `FAILED` never used | 2-step finish/pay flow (D-09) |
| K4 | `finish_session_and_pay` | `duration_minutes` passed by caller, `end_time` set to `NOW()` → inconsistent | Compute duration from timestamps in `sp_finish_session` |
| K5 | `start_session` | No check of vehicle ownership, connector compatibility, charger status | `trg_validate_session_start` |
| K6 | schema | Charger status never changes automatically | `trg_charger_status_on_session` |
| K7 | schema | Overlapping reservations allowed | `EXCLUDE USING gist` |
| K8 | schema | `location` text duplicated in 3 tables | `stations` table |
| K9 | `get_connection` | Default DB user `yunusrecepoglu` hard-coded | No defaults for credentials; fail with a clear message if `.env` missing |
| K10 | repo | No `requirements.txt` / `.env.example`; Turkish comments | Add files; translate (D-05) |
| K11 | git | Local `master` vs remote `main` | Fixed — `main` + feature branches (D-06) |

---

## 7. Service API contract (backend ↔ GUI)

All functions take `user: CurrentUser` as first argument and raise `PermissionError` / `ValueError` with user-friendly messages.

```text
auth_service      login(email, password) -> CurrentUser | None
                  register_customer(full_name, email, phone, password) -> CurrentUser
                  change_password(user, old, new)
user_service      search_users(user, text, role, active, ...) ; create_user(user, ..., role) ; set_active(user, user_id, bool)
station_service   list_stations(user) ; create/update_station(user, ...)
charger_service   search_chargers(user, filters...) ; create/update_charger(user, ...) ; set_status(user, charger_id, status)
                  find_available(user, vehicle_id, start, end, station_id=None, max_price=None)
vehicle_service   list_my_vehicles(user) ; add_vehicle(user, ...) ; update/delete_vehicle(user, vehicle_id)
reservation_svc   search_reservations(user, filters...) ; create_reservation(user, vehicle_id, charger_id, start, end) ; cancel(user, reservation_id)
session_service   search_sessions(user, filters...) ; start_session(user, vehicle_id, charger_id, reservation_id=None)
                  finish_session(user, session_id, energy_kwh, solar_battery_kwh=0)
payment_service   pay_session(user, session_id) -> bool ; top_up(user, customer_id, amount) ; wallet_history(user, filters...)
maintenance_svc   search_tasks(user, filters...) ; create_task(user, ...) ; assign(user, task_id, staff_id) ; update_status(user, task_id, status)
energy_service    solar_series(user, station_id, from, to) ; battery_series(...) ; add_reading(user, ...)
report_queries    daily_revenue(from, to, station_id) ; monthly_revenue(...) ; busiest_hours(station_id) ; top_customers(n) ; overdue_maintenance()
```

---

## 8. Requirements traceability (fill the "Location" column as work is merged — used as the demo checklist)

| ID | Requirement | Source | Planned implementation | Location |
|---|---|---|---|---|
| R1 | Main tables Customer, Vehicle, Charger, Session, Reservation | Proposal DDL | `02_tables.sql` | `db/02_tables.sql` |
| R2 | Solar_Panel, Battery_Storage tables | Proposal DDL | `02_tables.sql` + log tables | `db/02_tables.sql`, `app/pages/shared/energy.py` |
| R3 | ALTER TABLE during development | Proposal DDL | `03_alter.sql` | `db/03_alter.sql` |
| R4 | Monthly revenue view | Proposal DDL | `v_monthly_customer_revenue`, `v_station_monthly_revenue` | `db/05_views.sql` |
| R5 | Index on session dates | Proposal DDL | `idx_sessions_start_time` + EXPLAIN evidence | `db/04_indexes.sql`, `app/pages/admin/overview.py` |
| R6 | Insert users, vehicles, reservations | Proposal DML | services + GUI forms | `backend/services/{auth,vehicle,reservation}_service.py` |
| R7 | Update duration, kWh, cost when session finishes | Proposal DML | `sp_finish_session` | `db/06_functions_procedures.sql`, `session_service.py` |
| R8 | Trigger creates invoice | Proposal DML | `trg_create_invoice` | `db/07_triggers.sql` |
| R9 | Stored procedure calculates cost | Proposal DML | `calculate_session_cost` | `db/06_functions_procedures.sql` |
| R10 | Transaction for balance deduction | Proposal DML | `fn_pay_session` (+ `FOR UPDATE`) | `db/06_functions_procedures.sql`, `payment_service.py` |
| R11 | Daily and monthly revenue queries | Proposal DQL | `v_station_daily_revenue`, report page | `backend/queries/report_queries.py`, `overview.py` |
| R12 | Busiest hours of stations | Proposal DQL | `v_station_hourly_load`, heatmap | `db/05_views.sql`, `overview.py` |
| R13 | Free chargers compatible with a vehicle | Proposal DQL | `fn_available_chargers`, Find-charger page | `db/06_functions_procedures.sql`, `portal.py` |
| R14 | Late maintenance tasks | Proposal DQL | `v_overdue_maintenance` | `db/05_views.sql`, `maintenance.py` |
| R15 | **RBAC with admin and staff roles** | **Feedback** | `users.role`, `st.navigation`, `require_role`, `08_roles_grants.sql`, `09_rls.sql` | `db/08_roles_grants.sql`, `db/09_rls.sql`, `app/main.py` |
| R16 | **Search / filtering with SQL** | **Feedback** | `backend/queries/*` builders, filter panels on 8 screens | `backend/queries/builder.py`, `backend/services/*.py` |
| R17 | Streamlit GUI | Proposal tech | `app/` | `app/main.py`, `app/pages/**` |

---

## 9. Definition of Done (every PR)

- [ ] SQL lives in the correct `db/` file and `init_db.py --reset` still runs cleanly
- [ ] Python uses parameterized queries only; no credentials in code
- [ ] Permission checked (page guard + service + DB grant)
- [ ] Tested manually on seed data; screenshots for UI PRs
- [ ] `DATABASE_DESIGN.md` / traceability table updated if relevant
- [ ] Approved by one teammate

---

## 10. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Only 12 days | High | Strict MoSCoW; COULD items only after M2 |
| Schema changes after M1 break UI/backend | High | Freeze names at M1; changes only via PR updating `DATABASE_DESIGN.md` |
| DB role/RLS setup differs per machine | Medium | Everything in SQL files, run by `init_db.py`; role passwords from `.env` |
| Different PostgreSQL versions | Medium | Everyone on PostgreSQL 19 (D-11) |
| Demo data too small → empty charts | Medium | Seed volume targets in `DATABASE_DESIGN.md §9` |
| GUI blocked waiting for backend | Medium | Stubbed service contract (§7) |

---

## 11. Start today (5 Dec) — checklist

- [x] All: read the 4 docs and close `PROPOSED`/`OPEN` decisions (D-09 … D-12) — done by Berke & Sude on 5 Dec; Yunus to confirm
- [x] Berke: local `master` removed, working on `main` → `berke` branch (D-06)
- [ ] Yunus: add collaborators + protect `main`
- [ ] All: install PostgreSQL 19, create `ev_charging` DB, create `.venv`
- [ ] Berke: open PR `berke` → `main` with these docs + setup files
- [x] Deliverables clarified: repo + live demo (D-12)

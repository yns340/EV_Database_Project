# Decision Log

This file records the architectural and process decisions for the **CENG454 EV Charging Station Management System** (Group G24).
Each decision has an ID so it can be referenced in PRs, code comments and the final report.

**Status:** `ACCEPTED` = agreed by the team · `PROPOSED` = needs team confirmation · `OPEN` = not yet decided

---

## Context

| Source | Content |
|---|---|
| Project proposal | PostgreSQL + Python + Streamlit. Tables: Customer, Vehicle, Charger, Session, Reservation, Solar_Panel, Battery_Storage. Monthly revenue view, session-date index, invoice trigger, cost procedure, payment transaction, revenue / busiest-hours / free-compatible-charger / overdue-maintenance queries. |
| Instructor feedback (G24) | *"Good project definition. **Implement role-based access control with clearly defined admin and staff roles. Implement search or filtering functionality using SQL queries.**"* |
| Repository state (commit `acab7bf`) | `schema.sql`, `db_service.py`, `run_mock.py`, `readME.md`. No roles, no search, no GUI. |
| Deadline | **17 December 2026** |

---

## D-01 · User types: Admin + Staff + Customer — `ACCEPTED`

The system has three roles:

| Role | Purpose |
|---|---|
| `ADMIN` | Manages everything: stations, chargers, prices, users/roles, all reports. |
| `STAFF` | Runs daily operations: sessions, reservations, maintenance tasks, energy readings, customer lookup. Cannot change prices, manage users or see company-wide revenue management screens. |
| `CUSTOMER` | Self-service: own vehicles, reservations, wallet (balance), sessions and invoices; finds available compatible chargers. |

The instructor explicitly asked for **admin and staff**; the customer role is kept because the proposal is built around customer balance and reservations.

## D-02 · RBAC is enforced on two levels — `ACCEPTED`

1. **Application level:** `users.role` column + Streamlit navigation built per role + a `require_role()` guard on every page and every service function.
2. **Database level:** PostgreSQL group roles (`ev_admin`, `ev_staff`, `ev_customer`) with `GRANT` / `REVOKE` (including column-level grants). The application connects with the database login role that matches the logged-in user's role.
3. **Row-level security (RLS)** for customer-owned tables is a *should-have* (see `RBAC_AND_SEARCH.md`).

Rationale: the feedback asks for "clearly defined" roles; enforcing them inside PostgreSQL makes them demonstrable in a database course (a staff connection literally gets `permission denied` on `UPDATE chargers SET cost_per_kwh ...`).

## D-03 · Schema extensions — `ACCEPTED`

Added to the proposal's tables:

| New object | Why |
|---|---|
| `users`, `staff` (+ `customers` becomes a subtype of `users`) | Needed for RBAC (D-01, D-02). |
| `stations` | Removes the repeated `location` text in `chargers`, `solar_panels`, `battery_storage` (3NF); enables per-station reports. |
| `maintenance_tasks` | Required by the "overdue maintenance tasks" query; links maintenance work to staff members. |
| Reservation overlap prevention | `EXCLUDE USING gist` with `btree_gist` — two confirmed reservations on the same charger cannot overlap in time. |
| `balance_transactions` | Audit trail of every top-up and session payment; makes the payment transaction verifiable. |

**Not adopted (for now):** separate `connector_types` lookup table, `tariffs` table (time-of-use pricing), multiple connectors per charger.
→ Connector types are restricted with a `CHECK` constraint instead of free text; the price stays on `chargers.cost_per_kwh` and is **snapshotted** into `sessions.applied_tariff` so historical invoices never change when the price changes.

## D-04 · Energy side depth: medium — `ACCEPTED`

`solar_panels` and `battery_storage` are linked to `stations` and get time-series log tables (`solar_production_logs`, `battery_logs`). The dashboard shows solar production and battery level per station. Splitting a session's energy into solar/battery/grid shares for pricing is **out of scope**; `sessions.solar_battery_kwh` is kept as informational data.

## D-05 · Language: English everywhere — `ACCEPTED`

Code, identifiers, comments, SQL, UI texts, commit messages, README and final report are written in **English**. Existing Turkish comments/README sections will be translated.

## D-06 · Git workflow: protected `main` + feature branches + Pull Requests — `ACCEPTED`

- `main` is the only long-lived branch and is always runnable. No direct pushes.
- Branch naming: `feat/<short-name>`, `fix/<short-name>`, `docs/<short-name>`, `db/<short-name>`.
- Every PR needs **one approval from another team member**; keep PRs small (one feature / one SQL file area).
- Commit message style: imperative English, e.g. `Add reservation overlap constraint`.
- **Done (Berke, 5 Dec):** local `master` removed; work is based on `main` (tracks `origin/main`). The first batch of changes (docs + project setup) is on the `berke` branch and goes to `main` through a PR.
  Teammates with a local `master` can do the same:
  ```bash
  git switch main          # creates local main tracking origin/main
  git branch -d master
  ```
- **Action (Yunus, repo owner):** add Berke and Sude as collaborators and enable branch protection on `main` (require PR + 1 review).

## D-07 · SQL is split into numbered files + one-command setup — `ACCEPTED`

```text
db/
├── 01_extensions.sql
├── 02_tables.sql
├── 03_alter.sql
├── 04_indexes.sql
├── 05_views.sql
├── 06_functions_procedures.sql
├── 07_triggers.sql
├── 08_roles_grants.sql
└── 09_rls.sql            (should-have)
scripts/
├── init_db.py            # runs db/*.sql in order (optionally drops & recreates the schema)
└── seed.py               # realistic demo data
```
`schema.sql` and `run_mock.py` are removed once the new structure is merged.

## D-08 · Search / filtering is done in SQL, not in pandas — `ACCEPTED`

All list screens use parameterized SQL with a dynamic `WHERE` clause (built with `psycopg.sql` and a whitelist of filterable/sortable columns), `ILIKE`, `BETWEEN`, `IN`, `ORDER BY` and `LIMIT/OFFSET`. Details in `RBAC_AND_SEARCH.md`.

## D-09 · Payment flow: closing a session and paying are separate steps — `ACCEPTED`

Current code rolls back *everything* (session end, invoice) when the balance is insufficient, leaving the session open forever. New flow:

1. **Start:** a session can only start if the customer's balance ≥ a minimum (e.g. 100 TRY) — validated in a trigger/procedure.
2. **Finish (transaction 1):** set `end_time`, `energy_kwh`, compute `duration_minutes` from timestamps, call `calculate_session_cost`, charger → `AVAILABLE`, invoice created by trigger.
3. **Pay (transaction 2):** `SELECT ... FOR UPDATE` on the customer, deduct balance, insert `balance_transactions`, set `payment_status = 'PAID'`. If the balance is insufficient → `payment_status = 'FAILED'` (no rollback of the finished session); the customer can pay later after a top-up.

## D-10 · Supertype/subtype user model — `ACCEPTED`

One `users` table (email, password hash, role, active flag) with 1:1 subtype tables `customers` (phone, balance) and `staff` (station, job title, hire date). Admins are `users` rows with role `ADMIN` (optionally also a `staff` row). Login logic is identical for every role.

## D-11 · PostgreSQL version: 19 — `ACCEPTED`

All three members use **PostgreSQL 19** (same as Yunus). Every feature we plan (`btree_gist`, `EXCLUDE`, RLS, procedures) exists since PostgreSQL 12+, so the SQL also stays portable to older versions.

## D-12 · Deliverables: source code + live demo — `ACCEPTED`

On 17 December we deliver the **GitHub repository** and a **live demo**. No written report is required, so the last days go to testing, a fresh-install check and rehearsing the demo instead.
The docs in this folder and the traceability table in `ROADMAP.md` act as the "demo checklist": every requirement must be shown live.

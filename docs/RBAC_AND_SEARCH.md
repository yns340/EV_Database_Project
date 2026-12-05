# RBAC & Search / Filtering Specification

This document covers the two items from the instructor's feedback — they are **must-haves** and will be shown explicitly in the demo and report.

> *"Implement role-based access control with clearly defined admin and staff roles. Implement search or filtering functionality using SQL queries."*

---

# Part A — Role-Based Access Control

## A.1 Application permission matrix

✅ = allowed · 👁 = read-only · 🔒 = own records only · — = no access

| Feature / Page | ADMIN | STAFF | CUSTOMER |
|---|:-:|:-:|:-:|
| Login / logout / change own password | ✅ | ✅ | ✅ |
| Register (self sign-up) | — | — | ✅ |
| **User management** (create staff/admin, change role, deactivate) | ✅ | — | — |
| **Stations** create / edit / deactivate | ✅ | 👁 | 👁 |
| **Chargers** create / edit / delete | ✅ | — | — |
| Charger **price** (`cost_per_kwh`) change | ✅ | — | — |
| Charger **status** change (e.g. OUT_OF_SERVICE) | ✅ | ✅ | — |
| Charger status board | ✅ | ✅ | — |
| Customers & vehicles list / search | ✅ | 👁 | 🔒 |
| Vehicles add / edit / delete | ✅ | — | 🔒 |
| Find available compatible chargers | ✅ | ✅ | ✅ |
| Reservations create / cancel | ✅ | ✅ (on behalf) | 🔒 |
| Sessions start / finish | ✅ | ✅ | 🔒 (own vehicle) |
| Sessions & invoices list / search | ✅ | ✅ | 🔒 |
| Balance top-up | ✅ | ✅ (cash desk) | 🔒 |
| Balance manual adjustment / refund | ✅ | — | — |
| Maintenance tasks create / assign | ✅ | — | — |
| Maintenance tasks update status | ✅ | 🔒 (assigned to me) | — |
| Overdue maintenance list | ✅ | ✅ | — |
| Energy (solar / battery) dashboard | ✅ | ✅ | — |
| Energy readings entry | ✅ | ✅ | — |
| **Revenue reports** (daily/monthly, per station, top customers) | ✅ | — | — |
| Busiest hours report | ✅ | ✅ | — |

## A.2 Database-level roles

```text
ev_owner          LOGIN  – owns all objects, runs db/*.sql (migrations only, never used by the app)

ev_admin          NOLOGIN group role
ev_staff          NOLOGIN group role
ev_customer       NOLOGIN group role

ev_app_admin      LOGIN, IN ROLE ev_admin      ┐
ev_app_staff      LOGIN, IN ROLE ev_staff      ├ credentials in .env, chosen after login
ev_app_customer   LOGIN, IN ROLE ev_customer   ┘
ev_app_auth       LOGIN – only for the login screen
```

Grant summary (`08_roles_grants.sql`). S=SELECT, I=INSERT, U=UPDATE, D=DELETE, X=EXECUTE

| Object | ev_admin | ev_staff | ev_customer | ev_app_auth |
|---|---|---|---|---|
| users | SIUD | S *(no `password_hash` column)* | S, U(full_name, password_hash) *(RLS: own row)* | S(user_id, email, password_hash, role, is_active), I *(register)* |
| customers | SIUD | S, U(balance via procedure only) | S *(RLS)* | I *(register)* |
| staff | SIUD | S | — | — |
| stations | SIUD | S | S | — |
| chargers | SIUD | S, **U(status) only** | S *(no maintenance cols)* | — |
| vehicles | SIUD | S | SIUD *(RLS)* | — |
| reservations | SIUD | SIU | SIU *(RLS)* | — |
| sessions | SIUD | SIU | S, I *(RLS)* | — |
| invoices | S | S | S *(RLS)* | — |
| balance_transactions | S, I | S | S *(RLS)* | — |
| maintenance_tasks | SIUD | S, U(status, started_at, completed_at) | — | — |
| solar / battery tables & logs | SIUD | S, I *(logs)* | — | — |
| revenue views | S | — | — | — |
| operational views | S | S | — | — |
| `fn_available_chargers` | X | X | X | — |
| `sp_finish_session`, `fn_pay_session`, `sp_top_up_balance` | X | X | X *(own)* | — |

Always start with `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;` so nothing is open by default.
Procedures that must touch columns a role cannot update directly (e.g. `balance`) are declared `SECURITY DEFINER` with a fixed `search_path`, and validate the caller inside.

## A.3 Row-Level Security (should-have, `09_rls.sql`)

Without RLS, `ev_app_customer` could read *every* customer's sessions. With RLS:

```sql
ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;

CREATE POLICY customer_own_sessions ON sessions
    FOR SELECT TO ev_customer
    USING (customer_id = current_setting('app.current_user_id')::BIGINT);

CREATE POLICY staff_admin_all_sessions ON sessions
    FOR ALL TO ev_staff, ev_admin
    USING (TRUE);
```

The backend sets the variable at the start of every transaction:

```python
cur.execute("SELECT set_config('app.current_user_id', %s, true)", (str(user_id),))
```

Apply the same pattern to `vehicles`, `reservations`, `invoices`, `balance_transactions`, `customers`, `users`.

## A.4 Login flow

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Streamlit
    participant S as auth_service
    participant DB as PostgreSQL
    U->>UI: email + password
    UI->>S: login(email, password)
    S->>DB: connect as ev_app_auth, SELECT user_id, password_hash, role, is_active
    DB-->>S: row
    S->>S: bcrypt.checkpw()
    S-->>UI: CurrentUser(user_id, role, full_name)
    UI->>UI: st.session_state.user = ...
    UI->>UI: build st.navigation() with pages allowed for role
    Note over UI,DB: Later queries use the connection of ev_app_admin / ev_app_staff / ev_app_customer and set app.current_user_id
```

## A.5 Implementation notes (Streamlit)

- `st.navigation()` + `st.Page()` — build the menu from a dict `PAGES_BY_ROLE`; pages not in the list are not reachable.
- Every page starts with `require_role("ADMIN", "STAFF")` — defence in depth (a guard on the page **and** a check in the service function **and** the DB grant).
- Service functions receive the `CurrentUser` object, never a raw `customer_id` from the UI, so a customer cannot act on someone else's data.
- Deactivated users (`is_active = FALSE`) cannot log in.

## A.6 RBAC demo scenarios (for the presentation)

1. Log in as **staff** → "Chargers" page shows no price-edit form; "Revenue" menu item is missing.
2. In `psql`, connect as `ev_app_staff` and run `UPDATE chargers SET cost_per_kwh = 0;` → `ERROR: permission denied for table chargers`.
3. Log in as **customer A** → session list only shows A's sessions; `SELECT * FROM sessions` as `ev_app_customer` with `app.current_user_id = A` returns only A's rows (RLS).
4. Log in as **admin** → create a new staff user, assign a maintenance task, log in as that staff member and complete it.

---

# Part B — Search & Filtering with SQL

## B.1 Principles

1. Filtering, sorting and pagination happen **in PostgreSQL** (`WHERE`, `ORDER BY`, `LIMIT/OFFSET`), never by loading everything into pandas.
2. **Always parameterized** — user input is never concatenated into SQL. Column / sort names come from a whitelist and are composed with `psycopg.sql.Identifier`.
3. Empty filter = condition not added.
4. Each list returns `(rows, total_count)` so the UI can show "showing 1–25 of 312".
5. Results respect RBAC (customer queries always include `customer_id = current user`).

## B.2 Screens and filters

| Screen | Role(s) | Filters | Sort options |
|---|---|---|---|
| **Find charger** | all | station, city, connector type (default = vehicle's), min power, max price/kWh, time window (uses `fn_available_chargers`) | price, power |
| **Chargers** | admin, staff | station, connector type, status (multi), power range, price range, text search on code/model | code, power, price, next maintenance |
| **Sessions** | admin, staff, customer (own) | date range, station, charger, customer name/email (`ILIKE`), plate, payment status, min/max cost, min kWh | start time, cost, energy |
| **Customers** | admin, staff | name / email / phone (`ILIKE`), plate, balance range, has outstanding payment | name, balance, created |
| **Reservations** | admin, staff, customer (own) | date range, station, charger, status | start time |
| **Maintenance tasks** | admin, staff | status, type, station, assigned staff, overdue only, scheduled date range | scheduled date |
| **Invoices / wallet history** | admin, staff, customer (own) | date range, transaction type, amount range | date, amount |
| **Users** | admin | name/email, role, active | name, created |

## B.3 Query-builder pattern (backend)

```python
from psycopg import sql

SESSION_SORTABLE = {"start_time": "s.start_time", "total_cost": "s.total_cost", "energy_kwh": "s.energy_kwh"}

def search_sessions(conn, user, *, date_from=None, date_to=None, station_id=None,
                    customer_text=None, payment_statuses=None, min_cost=None,
                    sort_by="start_time", descending=True, limit=25, offset=0):
    where, params = [], {}

    if user.role == "CUSTOMER":                       # RBAC inside the query
        where.append("s.customer_id = %(uid)s"); params["uid"] = user.user_id
    if date_from:
        where.append("s.start_time >= %(date_from)s"); params["date_from"] = date_from
    if date_to:
        where.append("s.start_time < %(date_to)s"); params["date_to"] = date_to
    if station_id:
        where.append("ch.station_id = %(station_id)s"); params["station_id"] = station_id
    if customer_text:
        where.append("(u.full_name ILIKE %(q)s OR u.email ILIKE %(q)s)"); params["q"] = f"%{customer_text}%"
    if payment_statuses:
        where.append("s.payment_status = ANY(%(ps)s)"); params["ps"] = list(payment_statuses)
    if min_cost is not None:
        where.append("s.total_cost >= %(min_cost)s"); params["min_cost"] = min_cost

    where_sql = sql.SQL(" AND ".join(where) if where else "TRUE")
    order_col = sql.SQL(SESSION_SORTABLE.get(sort_by, "s.start_time"))
    direction = sql.SQL("DESC" if descending else "ASC")

    query = sql.SQL("""
        SELECT s.session_id, u.full_name, v.license_plate, st.name AS station, ch.code,
               s.start_time, s.end_time, s.energy_kwh, s.total_cost, s.payment_status,
               COUNT(*) OVER () AS total_count
        FROM sessions s
        JOIN users u     ON u.user_id = s.customer_id
        JOIN vehicles v  ON v.vehicle_id = s.vehicle_id
        JOIN chargers ch ON ch.charger_id = s.charger_id
        JOIN stations st ON st.station_id = ch.station_id
        WHERE {where}
        ORDER BY {order_col} {direction}
        LIMIT %(limit)s OFFSET %(offset)s
    """).format(where=where_sql, order_col=order_col, direction=direction)

    params.update(limit=limit, offset=offset)
    ...
```

The WHERE fragments are constant strings written by us; only values travel as parameters → SQL-injection safe.

## B.4 UI pattern (Streamlit)

- A reusable `filter_panel()` component per screen inside `st.form` (query runs on "Apply", not on every keystroke).
- Show results with `st.dataframe`, pagination with "Previous / Next" and total count.
- Optional "Show SQL" expander (admin only) that displays the generated query — useful in the demo to prove filtering is done with SQL.

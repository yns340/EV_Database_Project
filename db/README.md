# Database SQL Scripts (`db/`)

SQL files in this folder are executed **in numeric order** by `python scripts/init_db.py`:

| File | Responsibility | Owner |
|---|---|---|
| `01_extensions.sql` | PostgreSQL extensions (`btree_gist`, optional `pg_trgm`) | Yunus |
| `02_tables.sql` | Core Schema v2 tables (`users`, `customers`, `staff`, `stations`, `chargers`, `vehicles`, `reservations`, `sessions`, `invoices`, `balance_transactions`, `maintenance_tasks`, `solar_panels`, `solar_production_logs`, `battery_storage`, `battery_logs`) | Yunus |
| `03_alter.sql` | `ALTER TABLE` schema evolution statements | Yunus |
| `04_indexes.sql` | B-Tree, partial unique, and composite indexes | Yunus |
| `05_views.sql` | Reporting and operational views (`v_monthly_customer_revenue`, `v_station_daily_revenue`, `v_station_monthly_revenue`, `v_station_hourly_load`, `v_overdue_maintenance`, `v_charger_status_board`, `v_customer_outstanding`) | Yunus / Sude |
| `06_functions_procedures.sql` | Stored procedures and functions (`calculate_session_cost`, `sp_finish_session`, `fn_pay_session`, `sp_top_up_balance`, `fn_available_chargers`) | Yunus |
| `07_triggers.sql` | Triggers (`trg_create_invoice`, `trg_validate_session_start`, `trg_charger_status_on_session`, `trg_maintenance_status`) | Yunus |
| `08_roles_grants.sql` | RBAC roles (`ev_admin`, `ev_staff`, `ev_customer`, `ev_app_*`) and table/column `GRANT` / `REVOKE` | Yunus |
| `09_rls.sql` | Row-Level Security policies using `current_setting('app.current_user_id', true)` | Yunus |

See [docs/DATABASE_DESIGN.md](../docs/DATABASE_DESIGN.md) and [docs/RBAC_AND_SEARCH.md](../docs/RBAC_AND_SEARCH.md) for the exact table and privilege specifications.

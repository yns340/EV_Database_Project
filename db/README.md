# Database SQL Scripts (`db/`)

SQL files in this folder are executed **in numeric order** by `python scripts/init_db.py`, using standard undergraduate SQL taught in CENG454 Lectures 1–10:

| File | Responsibility | Course Topic |
|---|---|---|
| `01_tables.sql` | Normalized 3NF tables and `PRIMARY KEY` / `FOREIGN KEY` / `UNIQUE` / `CHECK` constraints | Lectures 2, 7, 9 |
| `02_alter.sql` | `ALTER TABLE ... ADD COLUMN` schema evolution statements | Lecture 9 & Proposal |
| `03_indexes.sql` | Standard B-Tree indexes and `LOWER`/`UPPER` function-based indexes | Lectures 7 & 9 |
| `04_views.sql` | Reporting and operational views (`JOIN`, `GROUP BY`, `TO_CHAR`, `COALESCE`, `ROUND`, `CASE`) | Lectures 4, 5, 7 |
| `05_procedures.sql` | `calculate_session_cost` stored procedure | Proposal DML |
| `06_triggers.sql` | `trg_create_invoice`, `trg_charger_status_on_session`, `trg_maintenance_status` | Proposal DML |
| `07_roles_grants.sql` | Role-based table and column `GRANT` / `REVOKE` statements | Lecture 8 & Feedback F1 |
| `08_comments.sql` | `COMMENT ON TABLE` and `COMMENT ON COLUMN` metadata for Data Dictionary views | Lecture 10 |

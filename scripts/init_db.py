"""Initialize or reset the PostgreSQL schema by executing `db/*.sql` in numeric order.

Usage:
    python scripts/init_db.py             # apply db/*.sql idempotently
    python scripts/init_db.py --reset     # drop & recreate public schema, then apply db/*.sql
"""

import argparse
import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import psycopg
from psycopg import sql

from backend.db import DatabaseConfigError, get_owner_connection

DB_DIR = PROJECT_ROOT / "db"

GROUP_ROLES = ["ev_admin", "ev_staff", "ev_customer"]

ROLE_ENV_PAIRS = [
    ("DB_AUTH_USER", "DB_AUTH_PASSWORD", None),
    ("DB_ADMIN_USER", "DB_ADMIN_PASSWORD", "ev_admin"),
    ("DB_STAFF_USER", "DB_STAFF_PASSWORD", "ev_staff"),
    ("DB_CUSTOMER_USER", "DB_CUSTOMER_PASSWORD", "ev_customer"),
]


def ensure_database_exists() -> None:
    """Create `DB_NAME` if it does not exist yet by connecting to `postgres`."""
    target_db = os.getenv("DB_NAME", "ev_charging")
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    if not user or not password:
        raise DatabaseConfigError("DB_USER and DB_PASSWORD must be set in .env.")

    with psycopg.connect(
        dbname="postgres",
        host=host,
        port=port,
        user=user,
        password=password,
        connect_timeout=5,
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
            if cur.fetchone() is None:
                print(f"Creating database '{target_db}'...")
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_db)))


def ensure_roles_exist(conn: psycopg.Connection) -> None:
    """Ensure group roles and application login roles exist with `.env` passwords."""
    with conn.cursor() as cur:
        for group_role in GROUP_ROLES:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (group_role,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(group_role)))

        for user_var, pw_var, group_role in ROLE_ENV_PAIRS:
            role_name = os.getenv(user_var)
            role_pw = os.getenv(pw_var)
            if not role_name:
                continue

            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role_name)))

            if role_pw:
                cur.execute(
                    sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                        sql.Identifier(role_name),
                        sql.Literal(role_pw),
                    )
                )
                print(f"  [role] synced password for {role_name}")

            if group_role:
                cur.execute(
                    sql.SQL("GRANT {} TO {}").format(
                        sql.Identifier(group_role),
                        sql.Identifier(role_name),
                    )
                )


def discover_sql_files(db_dir: Path) -> list[Path]:
    if not db_dir.exists():
        return []
    return sorted(p for p in db_dir.glob("*.sql") if p.is_file())


def run_migrations(*, reset: bool = False) -> int:
    sql_files = discover_sql_files(DB_DIR)
    if not sql_files:
        print(f"No SQL files found in {DB_DIR}.")
        return 0

    try:
        ensure_database_exists()
        with get_owner_connection() as conn:
            with conn.transaction():
                ensure_roles_exist(conn)

            with conn.transaction():
                with conn.cursor() as cur:
                    if reset:
                        print("Resetting schema 'public'...")
                        cur.execute("DROP SCHEMA IF EXISTS public CASCADE;")
                        cur.execute("CREATE SCHEMA public;")
                        cur.execute("GRANT ALL ON SCHEMA public TO CURRENT_USER;")

                    for path in sql_files:
                        print(f"Applying {path.name}...")
                        script = path.read_text(encoding="utf-8")
                        if script.strip():
                            cur.execute(script)

    except DatabaseConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    print(f"Done. Applied {len(sql_files)} SQL file(s).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply EV Charging Station SQL files in order.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop and recreate the public schema before applying db/*.sql.",
    )
    args = parser.parse_args()
    return run_migrations(reset=args.reset)


if __name__ == "__main__":
    raise SystemExit(main())

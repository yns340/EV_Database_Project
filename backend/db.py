"""PostgreSQL connection management with DB-role switching and RLS context."""

from contextlib import contextmanager
import os
from typing import Iterator

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

from backend.models import CurrentUser, Role

load_dotenv()


class DatabaseConfigError(RuntimeError):
    """Raised when required database environment variables are missing."""


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or value == "":
        raise DatabaseConfigError(
            f"Missing environment variable '{name}'. Copy '.env.example' to '.env' and fill in your PostgreSQL settings."
        )
    return value


def _base_conn_kwargs() -> dict[str, str | int]:
    return {
        "dbname": _require_env("DB_NAME"),
        "host": os.getenv("DB_HOST", "localhost"),
        "port": os.getenv("DB_PORT", "5432"),
        "connect_timeout": 5,
    }


def use_role_accounts() -> bool:
    """When true, connect with ev_app_auth / ev_app_admin / ev_app_staff / ev_app_customer."""
    return os.getenv("DB_USE_ROLE_ACCOUNTS", "false").strip().lower() in {"1", "true", "yes"}


def get_owner_connection() -> psycopg.Connection:
    """Connect as the schema owner (`DB_USER`). Used only by migration and seed scripts."""
    return psycopg.connect(
        **_base_conn_kwargs(),
        user=_require_env("DB_USER"),
        password=_require_env("DB_PASSWORD"),
        row_factory=dict_row,
    )


def get_auth_connection() -> psycopg.Connection:
    """Connect with the minimal login/registration role (`ev_app_auth` or owner fallback)."""
    if use_role_accounts():
        user = _require_env("DB_AUTH_USER")
        password = _require_env("DB_AUTH_PASSWORD")
    else:
        user = _require_env("DB_USER")
        password = _require_env("DB_PASSWORD")

    return psycopg.connect(
        **_base_conn_kwargs(),
        user=user,
        password=password,
        row_factory=dict_row,
    )


_ROLE_ENV_MAP: dict[Role, tuple[str, str]] = {
    Role.ADMIN: ("DB_ADMIN_USER", "DB_ADMIN_PASSWORD"),
    Role.STAFF: ("DB_STAFF_USER", "DB_STAFF_PASSWORD"),
    Role.CUSTOMER: ("DB_CUSTOMER_USER", "DB_CUSTOMER_PASSWORD"),
}


def get_user_connection(user: CurrentUser) -> psycopg.Connection:
    """Connect using the PostgreSQL login role matching `user.role` (decision D-02)."""
    if use_role_accounts():
        user_env, pw_env = _ROLE_ENV_MAP[user.role]
        db_user = _require_env(user_env)
        db_password = _require_env(pw_env)
    else:
        db_user = _require_env("DB_USER")
        db_password = _require_env("DB_PASSWORD")

    return psycopg.connect(
        **_base_conn_kwargs(),
        user=db_user,
        password=db_password,
        row_factory=dict_row,
    )


@contextmanager
def user_transaction(user: CurrentUser) -> Iterator[psycopg.Cursor]:
    """Open a transaction for `user` and set `app.current_user_id` / `app.current_user_role` for RLS."""
    with get_user_connection(user) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT set_config('app.current_user_id', %s, true), "
                    "set_config('app.current_user_role', %s, true)",
                    (str(user.user_id), user.role.value),
                )
                yield cur

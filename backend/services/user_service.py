"""Admin user and staff management service with SQL search (Feedback F1 & F2)."""

from datetime import date
from typing import Any

import psycopg

from backend.db import user_transaction
from backend.models import CurrentUser, PageResult, Role
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import hash_password, require_role

USER_SORTABLE_COLUMNS = {
    "created_at": "u.created_at",
    "full_name": "u.full_name",
    "email": "u.email",
    "role": "u.role",
}


def search_users(
    user: CurrentUser,
    *,
    search_text: str | None = None,
    role: Role | str | None = None,
    is_active: bool | None = None,
    sort_by: str = "created_at",
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN)

    wb = (
        WhereBuilder()
        .ilike_any(["u.full_name", "u.email"], search_text)
        .eq("u.role", Role(role).value if role else None)
        .eq("u.is_active", is_active)
    )

    query, params = build_paginated_query(
        select_columns="""
            u.user_id,
            u.full_name,
            u.email,
            u.role,
            u.is_active,
            u.created_at,
            u.last_login_at,
            s.station_id,
            st.name AS station_name,
            s.job_title,
            c.balance
        """,
        from_clause="""
            users u
            LEFT JOIN staff s     ON s.staff_id = u.user_id
            LEFT JOIN stations st ON st.station_id = s.station_id
            LEFT JOIN customers c ON c.customer_id = u.user_id
        """,
        where=wb,
        sortable_columns=USER_SORTABLE_COLUMNS,
        default_sort="created_at",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, params, include_sql=include_sql)


def create_staff_or_admin(
    user: CurrentUser,
    *,
    full_name: str,
    email: str,
    plain_password: str,
    role: Role | str,
    station_id: int | None = None,
    job_title: str = "Operator",
    hire_date: date | None = None,
) -> int:
    """Create a `STAFF` or `ADMIN` account atomically."""
    require_role(user, Role.ADMIN)
    target_role = Role(role)
    if target_role not in {Role.ADMIN, Role.STAFF}:
        raise ValueError("Use customer registration for CUSTOMER accounts.")

    clean_name = full_name.strip()
    clean_email = email.strip().lower()
    if not clean_name or "@" not in clean_email:
        raise ValueError("Valid full name and email are required.")

    pw_hash = hash_password(plain_password)

    try:
        with user_transaction(user) as cur:
            cur.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role)
                VALUES (%s, %s, %s, %s)
                RETURNING user_id
                """,
                (clean_email, pw_hash, clean_name, target_role.value),
            )
            new_user_id = int(cur.fetchone()["user_id"])

            if target_role == Role.STAFF or station_id is not None:
                cur.execute(
                    """
                    INSERT INTO staff (staff_id, station_id, job_title, hire_date)
                    VALUES (%s, %s, %s, COALESCE(%s, CURRENT_DATE))
                    """,
                    (new_user_id, station_id, job_title.strip() or "Operator", hire_date),
                )
    except psycopg.errors.UniqueViolation as exc:
        raise ValueError("An account with this email already exists.") from exc

    return new_user_id


def set_user_active(user: CurrentUser, target_user_id: int, is_active: bool) -> None:
    require_role(user, Role.ADMIN)
    if target_user_id == user.user_id and not is_active:
        raise ValueError("You cannot deactivate your own admin account.")

    with user_transaction(user) as cur:
        cur.execute(
            "UPDATE users SET is_active = %s WHERE user_id = %s",
            (is_active, target_user_id),
        )
        if cur.rowcount == 0:
            raise ValueError(f"User {target_user_id} not found.")


def list_staff_members(user: CurrentUser) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT s.staff_id,
                   u.full_name,
                   u.email,
                   s.station_id,
                   st.name AS station_name,
                   s.job_title
            FROM staff s
            JOIN users u ON u.user_id = s.staff_id
            LEFT JOIN stations st ON st.station_id = s.station_id
            WHERE u.is_active = TRUE
            ORDER BY u.full_name ASC
            """
        )
        return [dict(r) for r in cur.fetchall()]

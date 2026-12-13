"""Vehicle management and customer/vehicle search service (fixes K2 duplicate plate bug)."""

from typing import Any

import psycopg

from backend.db import user_transaction
from backend.models import ConnectorType, CurrentUser, PageResult, Role
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import require_role

CUSTOMER_SORTABLE_COLUMNS = {
    "full_name": "u.full_name",
    "balance": "c.balance",
    "created_at": "u.created_at",
}


def list_vehicles(user: CurrentUser, *, customer_id: int | None = None) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    target_customer_id = user.user_id if user.role == Role.CUSTOMER else customer_id

    with user_transaction(user) as cur:
        if target_customer_id is not None:
            cur.execute(
                """
                SELECT v.*, u.full_name AS owner_name, u.email AS owner_email
                FROM vehicles v
                JOIN users u ON u.user_id = v.customer_id
                WHERE v.customer_id = %s
                ORDER BY v.vehicle_id DESC
                """,
                (target_customer_id,),
            )
        else:
            cur.execute(
                """
                SELECT v.*, u.full_name AS owner_name, u.email AS owner_email
                FROM vehicles v
                JOIN users u ON u.user_id = v.customer_id
                ORDER BY v.vehicle_id DESC
                """
            )
        return [dict(r) for r in cur.fetchall()]


def add_vehicle(
    user: CurrentUser,
    *,
    license_plate: str,
    model: str,
    battery_capacity_kwh: float,
    connector_type: ConnectorType | str,
    customer_id: int | None = None,
) -> int:
    """Register a vehicle without overwriting existing plates (fixes K2 security bug)."""
    require_role(user, Role.ADMIN, Role.CUSTOMER)
    owner_id = user.user_id if user.role == Role.CUSTOMER else (customer_id or user.user_id)

    clean_plate = " ".join(license_plate.strip().upper().split())
    clean_model = model.strip()
    if not clean_plate or not clean_model:
        raise ValueError("License plate and vehicle model are required.")
    if battery_capacity_kwh <= 0:
        raise ValueError("Battery capacity must be greater than zero.")

    try:
        with user_transaction(user) as cur:
            cur.execute(
                """
                INSERT INTO vehicles (
                    customer_id, license_plate, model, battery_capacity_kwh, connector_type
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING vehicle_id
                """,
                (
                    owner_id,
                    clean_plate,
                    clean_model,
                    battery_capacity_kwh,
                    ConnectorType(connector_type).value,
                ),
            )
            return int(cur.fetchone()["vehicle_id"])
    except psycopg.errors.UniqueViolation as exc:
        raise ValueError(f"License plate '{clean_plate}' is already registered.") from exc


def delete_vehicle(user: CurrentUser, vehicle_id: int) -> None:
    require_role(user, Role.ADMIN, Role.CUSTOMER)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS active_count
            FROM sessions
            WHERE vehicle_id = %s
              AND end_time IS NULL
            """,
            (vehicle_id,),
        )
        if int(cur.fetchone()["active_count"]) > 0:
            raise ValueError("Cannot delete a vehicle with an active charging session. Finish the session first.")

        if user.role == Role.CUSTOMER:
            cur.execute(
                "DELETE FROM vehicles WHERE vehicle_id = %s AND customer_id = %s",
                (vehicle_id, user.user_id),
            )
        else:
            cur.execute("DELETE FROM vehicles WHERE vehicle_id = %s", (vehicle_id,))

        if cur.rowcount == 0:
            raise ValueError("Vehicle not found or cannot be deleted.")


def search_customers(
    user: CurrentUser,
    *,
    search_text: str | None = None,
    min_balance: float | None = None,
    max_balance: float | None = None,
    only_with_failed_payments: bool = False,
    sort_by: str = "full_name",
    descending: bool = False,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    """Search customers by name, email, phone, or plate using SQL (Feedback F2)."""
    require_role(user, Role.ADMIN, Role.STAFF)

    wb = (
        WhereBuilder()
        .ilike_any(["u.full_name", "u.email", "COALESCE(c.phone, '')"], search_text)
        .gte("c.balance", min_balance)
        .lte("c.balance", max_balance)
    )
    if only_with_failed_payments:
        wb.add_raw(
            "c.customer_id IN (SELECT s.customer_id FROM sessions s WHERE s.payment_status = 'FAILED')"
        )

    query = build_paginated_query(
        select_columns="""
            c.customer_id,
            u.full_name,
            u.email,
            c.phone,
            c.balance,
            u.is_active,
            u.created_at,
            (SELECT COUNT(*) FROM vehicles v WHERE v.customer_id = c.customer_id) AS vehicle_count
        """,
        from_clause="customers c JOIN users u ON u.user_id = c.customer_id",
        where=wb,
        sortable_columns=CUSTOMER_SORTABLE_COLUMNS,
        default_sort="full_name",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, include_sql=include_sql)

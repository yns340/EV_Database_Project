"""Reservation creation, cancellation, and SQL filtering (with GiST overlap handling)."""

from datetime import datetime
from typing import Any, Sequence

import psycopg

from backend.db import user_transaction
from backend.models import CurrentUser, PageResult, ReservationStatus, Role
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import require_role

RESERVATION_SORTABLE_COLUMNS = {
    "reserved_start": "r.reserved_start",
    "created_at": "r.created_at",
}


def search_reservations(
    user: CurrentUser,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    station_id: int | None = None,
    charger_id: int | None = None,
    statuses: Sequence[str] | None = None,
    customer_text: str | None = None,
    sort_by: str = "reserved_start",
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)

    wb = WhereBuilder()
    if user.role == Role.CUSTOMER:
        wb.eq("r.customer_id", user.user_id)

    wb.gte("r.reserved_start", date_from)
    wb.lt("r.reserved_start", date_to)
    wb.eq("ch.station_id", station_id)
    wb.eq("r.charger_id", charger_id)
    wb.in_list("r.status", statuses)
    wb.ilike_any(["u.full_name", "u.email", "v.license_plate"], customer_text)

    query, params = build_paginated_query(
        select_columns="""
            r.reservation_id,
            r.customer_id,
            u.full_name AS customer_name,
            v.license_plate,
            st.name AS station_name,
            ch.code AS charger_code,
            r.reserved_start,
            r.reserved_end,
            r.status,
            r.created_at
        """,
        from_clause="""
            reservations r
            JOIN users u     ON u.user_id = r.customer_id
            JOIN vehicles v  ON v.vehicle_id = r.vehicle_id
            JOIN chargers ch ON ch.charger_id = r.charger_id
            JOIN stations st ON st.station_id = ch.station_id
        """,
        where=wb,
        sortable_columns=RESERVATION_SORTABLE_COLUMNS,
        default_sort="reserved_start",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, params, include_sql=include_sql)


def create_reservation(
    user: CurrentUser,
    *,
    vehicle_id: int,
    charger_id: int,
    reserved_start: datetime,
    reserved_end: datetime,
    customer_id: int | None = None,
) -> int:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    target_customer = user.user_id if user.role == Role.CUSTOMER else customer_id

    try:
        with user_transaction(user) as cur:
            cur.execute(
                """
                SELECT v.customer_id, v.connector_type, ch.connector_type AS charger_connector
                FROM vehicles v
                CROSS JOIN chargers ch
                WHERE v.vehicle_id = %s AND ch.charger_id = %s
                """,
                (vehicle_id, charger_id),
            )
            info = cur.fetchone()
            if info is None:
                raise ValueError("Vehicle or charger not found.")

            owner_id = int(info["customer_id"])
            if target_customer is not None and owner_id != target_customer:
                raise ValueError("Selected vehicle does not belong to this customer.")
            if info["connector_type"] != info["charger_connector"]:
                raise ValueError(
                    f"Connector mismatch: vehicle uses {info['connector_type']}, charger is {info['charger_connector']}."
                )

            cur.execute(
                """
                INSERT INTO reservations (
                    customer_id, vehicle_id, charger_id, reserved_start, reserved_end
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING reservation_id
                """,
                (owner_id, vehicle_id, charger_id, reserved_start, reserved_end),
            )
            return int(cur.fetchone()["reservation_id"])
    except psycopg.errors.ExclusionViolation as exc:
        raise ValueError(
            "Selected time window overlaps with an existing confirmed reservation on this charger."
        ) from exc


def cancel_reservation(user: CurrentUser, reservation_id: int) -> None:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    with user_transaction(user) as cur:
        if user.role == Role.CUSTOMER:
            cur.execute(
                """
                UPDATE reservations
                SET status = %s
                WHERE reservation_id = %s
                  AND customer_id = %s
                  AND status = 'CONFIRMED'
                """,
                (ReservationStatus.CANCELLED.value, reservation_id, user.user_id),
            )
        else:
            cur.execute(
                """
                UPDATE reservations
                SET status = %s
                WHERE reservation_id = %s
                  AND status = 'CONFIRMED'
                """,
                (ReservationStatus.CANCELLED.value, reservation_id),
            )
        if cur.rowcount == 0:
            raise ValueError("Confirmed reservation not found or already closed.")

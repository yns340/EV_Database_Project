"""Charging session start, close (`sp_finish_session`), and SQL search service."""

from datetime import datetime
import os
from typing import Any, Sequence

from backend.db import user_transaction
from backend.models import CurrentUser, PageResult, Role
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import require_role

SESSION_SORTABLE_COLUMNS = {
    "start_time": "s.start_time",
    "total_cost": "s.total_cost",
    "energy_kwh": "s.energy_kwh",
    "duration_minutes": "s.duration_minutes",
}


def search_sessions(
    user: CurrentUser,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    station_id: int | None = None,
    charger_id: int | None = None,
    customer_text: str | None = None,
    payment_statuses: Sequence[str] | None = None,
    only_active: bool = False,
    min_cost: float | None = None,
    max_cost: float | None = None,
    min_kwh: float | None = None,
    sort_by: str = "start_time",
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)

    wb = WhereBuilder()
    if user.role == Role.CUSTOMER:
        wb.eq("s.customer_id", user.user_id)

    wb.gte("s.start_time", date_from)
    wb.lt("s.start_time", date_to)
    wb.eq("ch.station_id", station_id)
    wb.eq("s.charger_id", charger_id)
    wb.ilike_any(["u.full_name", "u.email", "v.license_plate"], customer_text)
    wb.in_list("s.payment_status", payment_statuses)
    wb.gte("s.total_cost", min_cost)
    wb.lte("s.total_cost", max_cost)
    wb.gte("s.energy_kwh", min_kwh)
    if only_active:
        wb.add_raw("s.end_time IS NULL")

    query, params = build_paginated_query(
        select_columns="""
            s.session_id,
            s.customer_id,
            u.full_name AS customer_name,
            v.license_plate,
            st.name AS station_name,
            ch.code AS charger_code,
            s.start_time,
            s.end_time,
            s.duration_minutes,
            s.energy_kwh,
            s.solar_battery_kwh,
            s.applied_tariff,
            s.total_cost,
            s.payment_status
        """,
        from_clause="""
            sessions s
            JOIN users u     ON u.user_id = s.customer_id
            JOIN vehicles v  ON v.vehicle_id = s.vehicle_id
            JOIN chargers ch ON ch.charger_id = s.charger_id
            JOIN stations st ON st.station_id = ch.station_id
        """,
        where=wb,
        sortable_columns=SESSION_SORTABLE_COLUMNS,
        default_sort="start_time",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, params, include_sql=include_sql)


def start_session(
    user: CurrentUser,
    *,
    vehicle_id: int,
    charger_id: int,
    customer_id: int | None = None,
    reservation_id: int | None = None,
) -> int:
    """Open an active charging session (`trg_validate_session_start` enforces rules)."""
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    min_balance = os.getenv("MIN_SESSION_BALANCE", "100")

    with user_transaction(user) as cur:
        cur.execute(
            "SELECT set_config('app.min_session_balance', %s, true)",
            (str(min_balance),),
        )

        if user.role == Role.CUSTOMER:
            target_customer = user.user_id
        elif customer_id is not None:
            target_customer = customer_id
        else:
            cur.execute(
                "SELECT customer_id FROM vehicles WHERE vehicle_id = %s",
                (vehicle_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError(f"Vehicle {vehicle_id} not found.")
            target_customer = int(row["customer_id"])

        cur.execute(
            """
            INSERT INTO sessions (reservation_id, customer_id, vehicle_id, charger_id)
            VALUES (%s, %s, %s, %s)
            RETURNING session_id
            """,
            (reservation_id, target_customer, vehicle_id, charger_id),
        )
        return int(cur.fetchone()["session_id"])


def finish_session(
    user: CurrentUser,
    session_id: int,
    *,
    energy_kwh: float,
    solar_battery_kwh: float = 0.0,
) -> None:
    """Step 1 of Decision D-09: close session, compute cost, and auto-create invoice via trigger."""
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    with user_transaction(user) as cur:
        cur.execute(
            "CALL sp_finish_session(%s::BIGINT, %s::NUMERIC, %s::NUMERIC, NULL::TIMESTAMPTZ)",
            (session_id, energy_kwh, solar_battery_kwh),
        )

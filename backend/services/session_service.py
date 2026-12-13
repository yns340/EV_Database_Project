"""Charging session start, close (`CALL calculate_session_cost`), and SQL search service."""

from datetime import datetime
from decimal import Decimal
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
    wb.ilike_any(["u.full_name", "u.email", "COALESCE(v.license_plate, '')"], customer_text)
    wb.in_list("s.payment_status", payment_statuses)
    wb.gte("s.total_cost", min_cost)
    wb.lte("s.total_cost", max_cost)
    wb.gte("s.energy_kwh", min_kwh)
    if only_active:
        wb.add_raw("s.end_time IS NULL")

    query = build_paginated_query(
        select_columns="""
            s.session_id,
            s.customer_id,
            u.full_name AS customer_name,
            COALESCE(v.license_plate, 'Deleted Vehicle') AS license_plate,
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
            JOIN users u          ON u.user_id = s.customer_id
            LEFT JOIN vehicles v  ON v.vehicle_id = s.vehicle_id
            JOIN chargers ch      ON ch.charger_id = s.charger_id
            JOIN stations st      ON st.station_id = ch.station_id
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
        return execute_paginated_query(cur, query, include_sql=include_sql)


def start_session(
    user: CurrentUser,
    *,
    vehicle_id: int,
    charger_id: int,
    customer_id: int | None = None,
    reservation_id: int | None = None,
) -> int:
    """Validate ownership, connector, availability, and minimum balance, then open a session."""
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    min_balance = Decimal(os.getenv("MIN_SESSION_BALANCE", "100"))

    with user_transaction(user) as cur:
        cur.execute(
            "SELECT customer_id, connector_type FROM vehicles WHERE vehicle_id = %s",
            (vehicle_id,),
        )
        veh = cur.fetchone()
        if veh is None:
            raise ValueError(f"Vehicle {vehicle_id} not found.")

        owner_id = int(veh["customer_id"])
        target_customer = user.user_id if user.role == Role.CUSTOMER else (customer_id or owner_id)
        if owner_id != target_customer:
            raise ValueError("Selected vehicle does not belong to this customer.")

        cur.execute(
            """
            SELECT connector_type, status, cost_per_kwh
            FROM   chargers
            WHERE  charger_id = %s
            FOR UPDATE
            """,
            (charger_id,),
        )
        ch = cur.fetchone()
        if ch is None:
            raise ValueError(f"Charger {charger_id} not found.")

        if veh["connector_type"] != ch["connector_type"]:
            raise ValueError(
                f"Connector mismatch: vehicle uses {veh['connector_type']}, charger provides {ch['connector_type']}."
            )
        if ch["status"] != "AVAILABLE":
            raise ValueError(f"Charger is currently {ch['status']} and cannot start a session.")

        cur.execute(
            """
            SELECT COUNT(*) AS active_count
            FROM   sessions
            WHERE  (charger_id = %s OR vehicle_id = %s)
            AND    end_time IS NULL
            """,
            (charger_id, vehicle_id),
        )
        if int(cur.fetchone()["active_count"]) > 0:
            raise ValueError("An active session already exists for this charger or vehicle.")

        cur.execute(
            "SELECT balance FROM customers WHERE customer_id = %s",
            (target_customer,),
        )
        cust_row = cur.fetchone()
        current_bal = Decimal(cust_row["balance"]) if cust_row else Decimal("0.00")
        if current_bal < min_balance:
            raise ValueError(
                f"Minimum wallet balance of {min_balance:.2f} TRY is required to start a session (current: {current_bal:.2f} TRY)."
            )

        if reservation_id is not None:
            cur.execute(
                """
                SELECT customer_id, charger_id, status
                FROM   reservations
                WHERE  reservation_id = %s
                """,
                (reservation_id,),
            )
            res = cur.fetchone()
            if res is None:
                raise ValueError(f"Reservation {reservation_id} not found.")
            if int(res["customer_id"]) != target_customer or int(res["charger_id"]) != charger_id:
                raise ValueError("Reservation does not match customer or charger.")
            if res["status"] != "CONFIRMED":
                raise ValueError(f"Reservation status is {res['status']} (expected CONFIRMED).")

        cur.execute(
            """
            INSERT INTO sessions (
                reservation_id, customer_id, vehicle_id, charger_id, applied_tariff
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING session_id
            """,
            (reservation_id, target_customer, vehicle_id, charger_id, ch["cost_per_kwh"]),
        )
        return int(cur.fetchone()["session_id"])


def finish_session(
    user: CurrentUser,
    session_id: int,
    *,
    energy_kwh: float,
    solar_battery_kwh: float = 0.0,
) -> None:
    """Close session, invoke `calculate_session_cost` procedure, and trigger invoice creation."""
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    if energy_kwh < 0:
        raise ValueError("energy_kwh must be a non-negative number.")
    if solar_battery_kwh < 0 or solar_battery_kwh > energy_kwh:
        raise ValueError("solar_battery_kwh must be between 0 and energy_kwh.")

    with user_transaction(user) as cur:
        cur.execute(
            "SELECT customer_id, end_time FROM sessions WHERE session_id = %s FOR UPDATE",
            (session_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError(f"Session {session_id} not found.")
        if user.role == Role.CUSTOMER and int(row["customer_id"]) != user.user_id:
            raise ValueError("Customers can only finish their own sessions.")
        if row["end_time"] is not None:
            raise ValueError(f"Session {session_id} is already finished.")

        cur.execute(
            """
            UPDATE sessions
            SET    energy_kwh        = %s,
                   solar_battery_kwh = %s,
                   end_time          = CURRENT_TIMESTAMP
            WHERE  session_id = %s
            """,
            (energy_kwh, solar_battery_kwh, session_id),
        )
        cur.execute("CALL calculate_session_cost(CAST(%s AS BIGINT))", (session_id,))

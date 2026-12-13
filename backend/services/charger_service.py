"""Charger CRUD, operational status updates, compatible search, and SQL filtering."""

from datetime import date, datetime, timedelta, timezone
from typing import Any, Sequence

import psycopg

from backend.db import user_transaction
from backend.models import (
    ChargerStatus,
    ConnectorType,
    CurrentUser,
    PageResult,
    Role,
)
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import require_role

CHARGER_SORTABLE_COLUMNS = {
    "code": "ch.code",
    "power_kw": "ch.power_kw",
    "cost_per_kwh": "ch.cost_per_kwh",
    "next_maintenance_date": "ch.next_maintenance_date",
}


def search_chargers(
    user: CurrentUser,
    *,
    station_id: int | None = None,
    connector_types: Sequence[str] | None = None,
    statuses: Sequence[str] | None = None,
    min_power_kw: float | None = None,
    max_price_per_kwh: float | None = None,
    search_text: str | None = None,
    sort_by: str = "code",
    descending: bool = False,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)

    wb = (
        WhereBuilder()
        .eq("ch.station_id", station_id)
        .in_list("ch.connector_type", connector_types)
        .in_list("ch.status", statuses)
        .gte("ch.power_kw", min_power_kw)
        .lte("ch.cost_per_kwh", max_price_per_kwh)
        .ilike_any(["ch.code", "ch.model", "st.name", "st.city"], search_text)
    )

    query = build_paginated_query(
        select_columns="""
            ch.charger_id,
            ch.code,
            ch.station_id,
            st.name AS station_name,
            st.city,
            ch.model,
            ch.connector_type,
            ch.power_kw,
            ch.cost_per_kwh,
            ch.status,
            ch.maintenance_interval_days,
            ch.last_maintenance_date,
            ch.next_maintenance_date
        """,
        from_clause="chargers ch JOIN stations st ON (st.station_id = ch.station_id)",
        where=wb,
        sortable_columns=CHARGER_SORTABLE_COLUMNS,
        default_sort="code",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, include_sql=include_sql)


def get_status_board(user: CurrentUser, *, station_id: int | None = None) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        if station_id is not None:
            cur.execute(
                "SELECT * FROM v_charger_status_board WHERE station_id = %s ORDER BY charger_code ASC",
                (station_id,),
            )
        else:
            cur.execute("SELECT * FROM v_charger_status_board ORDER BY station_name ASC, charger_code ASC")
        return [dict(r) for r in cur.fetchall()]


def find_available_chargers(
    user: CurrentUser,
    *,
    vehicle_id: int,
    start_time: datetime,
    end_time: datetime,
    station_id: int | None = None,
    max_price: float | None = None,
) -> list[dict[str, Any]]:
    """Find free chargers compatible with a vehicle using standard JOIN and NOT IN subqueries."""
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    if end_time <= start_time:
        raise ValueError("End time must be after start time.")

    with user_transaction(user) as cur:
        cur.execute(
            "SELECT customer_id, connector_type FROM vehicles WHERE vehicle_id = %s",
            (vehicle_id,),
        )
        veh = cur.fetchone()
        if veh is None:
            raise ValueError(f"Vehicle {vehicle_id} not found.")
        if user.role == Role.CUSTOMER and int(veh["customer_id"]) != user.user_id:
            raise ValueError("Customers can only search chargers for their own vehicles.")

        wb = (
            WhereBuilder()
            .eq("st.status", "ACTIVE")
            .eq("ch.connector_type", veh["connector_type"])
            .eq("ch.station_id", station_id)
            .lte("ch.cost_per_kwh", max_price)
        )

        now_utc = datetime.now(timezone.utc)
        if start_time <= now_utc + timedelta(minutes=5):
            wb.eq("ch.status", "AVAILABLE")
            wb.add_raw(
                "ch.charger_id NOT IN (SELECT s.charger_id FROM sessions s WHERE s.end_time IS NULL)"
            )
        else:
            wb.add_raw("ch.status NOT IN ('MAINTENANCE', 'OUT_OF_SERVICE')")

        wb.add_raw(
            """
            ch.charger_id NOT IN (
                SELECT r.charger_id
                FROM   reservations r
                WHERE  r.status = 'CONFIRMED'
                AND    r.reserved_start < %s
                AND    r.reserved_end > %s
            )
            """,
            end_time,
            start_time,
        )

        where_sql, params = wb.build()
        cur.execute(
            f"""
            SELECT ch.charger_id,
                   ch.code AS charger_code,
                   st.station_id,
                   st.name AS station_name,
                   st.city,
                   ch.model,
                   ch.connector_type,
                   ch.power_kw,
                   ch.cost_per_kwh,
                   ch.status
            FROM   chargers ch
            JOIN   stations st ON (st.station_id = ch.station_id)
            {where_sql}
            ORDER BY ch.cost_per_kwh ASC, ch.power_kw DESC
            """,
            params,
        )
        return [dict(r) for r in cur.fetchall()]


def create_charger(
    user: CurrentUser,
    *,
    station_id: int,
    code: str,
    model: str,
    connector_type: ConnectorType | str,
    power_kw: float,
    cost_per_kwh: float,
    maintenance_interval_days: int = 90,
    last_maintenance_date: date | None = None,
    next_maintenance_date: date | None = None,
) -> int:
    require_role(user, Role.ADMIN)
    try:
        with user_transaction(user) as cur:
            cur.execute(
                """
                INSERT INTO chargers (
                    station_id, code, model, connector_type, power_kw, cost_per_kwh,
                    maintenance_interval_days, last_maintenance_date, next_maintenance_date
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING charger_id
                """,
                (
                    station_id,
                    code.strip().upper(),
                    model.strip(),
                    ConnectorType(connector_type).value,
                    power_kw,
                    cost_per_kwh,
                    maintenance_interval_days,
                    last_maintenance_date,
                    next_maintenance_date,
                ),
            )
            return int(cur.fetchone()["charger_id"])
    except psycopg.errors.UniqueViolation as exc:
        raise ValueError(f"Charger code '{code}' already exists.") from exc


def update_charger_tariff_and_specs(
    user: CurrentUser,
    charger_id: int,
    *,
    model: str,
    connector_type: ConnectorType | str,
    power_kw: float,
    cost_per_kwh: float,
    maintenance_interval_days: int,
) -> None:
    """Admin-only update of charger specs and `cost_per_kwh` tariff."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            UPDATE chargers
            SET model = %s,
                connector_type = %s,
                power_kw = %s,
                cost_per_kwh = %s,
                maintenance_interval_days = %s
            WHERE charger_id = %s
            """,
            (
                model.strip(),
                ConnectorType(connector_type).value,
                power_kw,
                cost_per_kwh,
                maintenance_interval_days,
                charger_id,
            ),
        )
        if cur.rowcount == 0:
            raise ValueError(f"Charger {charger_id} not found.")


def set_charger_status(
    user: CurrentUser,
    charger_id: int,
    status: ChargerStatus | str,
) -> None:
    """Operational status update allowed for both ADMIN and STAFF."""
    require_role(user, Role.ADMIN, Role.STAFF)
    target = ChargerStatus(status)
    with user_transaction(user) as cur:
        cur.execute(
            "UPDATE chargers SET status = %s WHERE charger_id = %s",
            (target.value, charger_id),
        )
        if cur.rowcount == 0:
            raise ValueError(f"Charger {charger_id} not found.")

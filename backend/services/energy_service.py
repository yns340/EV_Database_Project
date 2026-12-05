"""Station solar panel and battery storage telemetry service (Decision D-04)."""

from datetime import datetime
from typing import Any

from backend.db import user_transaction
from backend.models import CurrentUser, Role
from backend.security import require_role


def list_station_energy_assets(
    user: CurrentUser,
    *,
    station_id: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        if station_id is not None:
            cur.execute(
                """
                SELECT sp.*, st.name AS station_name, st.city
                FROM solar_panels sp
                JOIN stations st ON st.station_id = sp.station_id
                WHERE sp.station_id = %s
                ORDER BY sp.code ASC
                """,
                (station_id,),
            )
            panels = [dict(r) for r in cur.fetchall()]

            cur.execute(
                """
                SELECT bs.*, st.name AS station_name, st.city
                FROM battery_storage bs
                JOIN stations st ON st.station_id = bs.station_id
                WHERE bs.station_id = %s
                ORDER BY bs.code ASC
                """,
                (station_id,),
            )
            batteries = [dict(r) for r in cur.fetchall()]
        else:
            cur.execute(
                """
                SELECT sp.*, st.name AS station_name, st.city
                FROM solar_panels sp
                JOIN stations st ON st.station_id = sp.station_id
                ORDER BY st.name ASC, sp.code ASC
                """
            )
            panels = [dict(r) for r in cur.fetchall()]

            cur.execute(
                """
                SELECT bs.*, st.name AS station_name, st.city
                FROM battery_storage bs
                JOIN stations st ON st.station_id = bs.station_id
                ORDER BY st.name ASC, bs.code ASC
                """
            )
            batteries = [dict(r) for r in cur.fetchall()]

    return {"solar_panels": panels, "batteries": batteries}


def get_solar_series(
    user: CurrentUser,
    *,
    station_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT spl.recorded_at,
                   sp.station_id,
                   st.name AS station_name,
                   sp.code AS panel_code,
                   spl.output_kw,
                   spl.energy_kwh
            FROM solar_production_logs spl
            JOIN solar_panels sp ON sp.panel_id = spl.panel_id
            JOIN stations st     ON st.station_id = sp.station_id
            WHERE (%s::BIGINT IS NULL OR sp.station_id = %s)
              AND (%s::TIMESTAMPTZ IS NULL OR spl.recorded_at >= %s)
              AND (%s::TIMESTAMPTZ IS NULL OR spl.recorded_at <= %s)
            ORDER BY spl.recorded_at ASC
            """,
            (station_id, station_id, date_from, date_from, date_to, date_to),
        )
        return [dict(r) for r in cur.fetchall()]


def get_battery_series(
    user: CurrentUser,
    *,
    station_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT bl.recorded_at,
                   bs.station_id,
                   st.name AS station_name,
                   bs.code AS battery_code,
                   bs.capacity_kwh,
                   bl.charge_level_kwh,
                   bl.status
            FROM battery_logs bl
            JOIN battery_storage bs ON bs.battery_id = bl.battery_id
            JOIN stations st        ON st.station_id = bs.station_id
            WHERE (%s::BIGINT IS NULL OR bs.station_id = %s)
              AND (%s::TIMESTAMPTZ IS NULL OR bl.recorded_at >= %s)
              AND (%s::TIMESTAMPTZ IS NULL OR bl.recorded_at <= %s)
            ORDER BY bl.recorded_at ASC
            """,
            (station_id, station_id, date_from, date_from, date_to, date_to),
        )
        return [dict(r) for r in cur.fetchall()]


def add_solar_reading(
    user: CurrentUser,
    *,
    panel_id: int,
    output_kw: float,
    energy_kwh: float,
    recorded_at: datetime | None = None,
) -> None:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            INSERT INTO solar_production_logs (panel_id, recorded_at, output_kw, energy_kwh)
            VALUES (%s, COALESCE(%s, DATE_TRUNC('minute', NOW())), %s, %s)
            """,
            (panel_id, recorded_at, output_kw, energy_kwh),
        )
        cur.execute(
            "UPDATE solar_panels SET current_output_kw = %s WHERE panel_id = %s",
            (output_kw, panel_id),
        )


def add_battery_reading(
    user: CurrentUser,
    *,
    battery_id: int,
    charge_level_kwh: float,
    status: str,
    recorded_at: datetime | None = None,
) -> None:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            INSERT INTO battery_logs (battery_id, recorded_at, charge_level_kwh, status)
            VALUES (%s, COALESCE(%s, DATE_TRUNC('minute', NOW())), %s, %s)
            """,
            (battery_id, recorded_at, charge_level_kwh, status),
        )
        cur.execute(
            """
            UPDATE battery_storage
            SET current_charge_kwh = %s, status = %s, updated_at = NOW()
            WHERE battery_id = %s
            """,
            (charge_level_kwh, status, battery_id),
        )

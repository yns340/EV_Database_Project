"""Station management service."""

from datetime import date
from typing import Any

import psycopg

from backend.db import user_transaction
from backend.models import CurrentUser, Role, StationStatus
from backend.security import require_role


def list_stations(user: CurrentUser, *, active_only: bool = False) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    with user_transaction(user) as cur:
        if active_only:
            cur.execute(
                "SELECT * FROM stations WHERE status = 'ACTIVE' ORDER BY city ASC, name ASC"
            )
        else:
            cur.execute("SELECT * FROM stations ORDER BY city ASC, name ASC")
        return [dict(r) for r in cur.fetchall()]


def create_station(
    user: CurrentUser,
    *,
    name: str,
    city: str,
    address: str | None = None,
    status: StationStatus | str = StationStatus.ACTIVE,
    opened_at: date | None = None,
) -> int:
    require_role(user, Role.ADMIN)
    clean_name = name.strip()
    clean_city = city.strip()
    if not clean_name or not clean_city:
        raise ValueError("Station name and city are required.")

    try:
        with user_transaction(user) as cur:
            cur.execute(
                """
                INSERT INTO stations (name, city, address, status, opened_at)
                VALUES (%s, %s, %s, %s, COALESCE(%s, CURRENT_DATE))
                RETURNING station_id
                """,
                (
                    clean_name,
                    clean_city,
                    address.strip() if address else None,
                    StationStatus(status).value,
                    opened_at,
                ),
            )
            return int(cur.fetchone()["station_id"])
    except psycopg.errors.UniqueViolation as exc:
        raise ValueError(f"Station '{clean_name}' already exists.") from exc


def update_station(
    user: CurrentUser,
    station_id: int,
    *,
    name: str,
    city: str,
    address: str | None,
    status: StationStatus | str,
) -> None:
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            UPDATE stations
            SET name = %s, city = %s, address = %s, status = %s
            WHERE station_id = %s
            """,
            (
                name.strip(),
                city.strip(),
                address.strip() if address else None,
                StationStatus(status).value,
                station_id,
            ),
        )
        if cur.rowcount == 0:
            raise ValueError(f"Station {station_id} not found.")

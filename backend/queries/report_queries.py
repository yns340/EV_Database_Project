"""Analytical DQL queries for dashboards, revenue reports, peak hours, and maintenance alerts.

Owner: Sude (Proposal DQL requirements R11, R12, R14 + index EXPLAIN evidence).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from backend.db import user_transaction
from backend.models import CurrentUser, Role
from backend.security import require_role


def get_admin_kpis(
    user: CurrentUser,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    station_id: int | None = None,
) -> dict[str, Any]:
    """Return top-level revenue, energy, session, overdue, and failed-payment KPIs."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT
                COALESCE(SUM(total_revenue), 0) AS total_revenue,
                COALESCE(SUM(total_kwh), 0)     AS total_kwh,
                COALESCE(SUM(renewable_kwh), 0) AS renewable_kwh,
                COALESCE(SUM(session_count), 0) AS paid_sessions
            FROM v_station_daily_revenue
            WHERE (%s::DATE IS NULL OR revenue_date >= %s)
              AND (%s::DATE IS NULL OR revenue_date <= %s)
              AND (%s::BIGINT IS NULL OR station_id = %s)
            """,
            (date_from, date_from, date_to, date_to, station_id, station_id),
        )
        rev = dict(cur.fetchone())

        cur.execute(
            """
            SELECT COUNT(*) AS overdue_count
            FROM v_overdue_maintenance
            WHERE (%s::BIGINT IS NULL OR station_id = %s)
            """,
            (station_id, station_id),
        )
        overdue_count = int(cur.fetchone()["overdue_count"])

        cur.execute("SELECT COUNT(*) AS failed_count FROM v_customer_outstanding")
        failed_count = int(cur.fetchone()["failed_count"])

    return {
        "total_revenue": Decimal(rev["total_revenue"]),
        "total_kwh": Decimal(rev["total_kwh"]),
        "renewable_kwh": Decimal(rev["renewable_kwh"]),
        "paid_sessions": int(rev["paid_sessions"]),
        "overdue_count": overdue_count,
        "failed_count": failed_count,
    }


def get_daily_station_revenue(
    user: CurrentUser,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    station_id: int | None = None,
) -> list[dict[str, Any]]:
    """Query daily revenue per station (`v_station_daily_revenue` — Proposal DQL R11)."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT station_id,
                   station_name,
                   city,
                   revenue_date,
                   session_count,
                   total_kwh,
                   renewable_kwh,
                   total_revenue
            FROM v_station_daily_revenue
            WHERE (%s::DATE IS NULL OR revenue_date >= %s)
              AND (%s::DATE IS NULL OR revenue_date <= %s)
              AND (%s::BIGINT IS NULL OR station_id = %s)
            ORDER BY revenue_date ASC, station_name ASC
            """,
            (date_from, date_from, date_to, date_to, station_id, station_id),
        )
        return [dict(r) for r in cur.fetchall()]


def get_monthly_station_revenue(
    user: CurrentUser,
    *,
    station_id: int | None = None,
) -> list[dict[str, Any]]:
    """Query monthly revenue per station (`v_station_monthly_revenue` — Proposal DQL R11)."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT station_id,
                   station_name,
                   city,
                   revenue_month,
                   session_count,
                   total_kwh,
                   renewable_kwh,
                   total_revenue
            FROM v_station_monthly_revenue
            WHERE (%s::BIGINT IS NULL OR station_id = %s)
            ORDER BY revenue_month DESC, total_revenue DESC
            """,
            (station_id, station_id),
        )
        return [dict(r) for r in cur.fetchall()]


def get_top_customers(
    user: CurrentUser,
    *,
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Aggregate top customers from `v_monthly_customer_revenue` (Proposal View R4)."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT customer_id,
                   full_name,
                   email,
                   SUM(session_count)::BIGINT AS total_sessions,
                   SUM(total_kwh)             AS total_kwh,
                   SUM(total_revenue)         AS total_revenue
            FROM v_monthly_customer_revenue
            GROUP BY customer_id, full_name, email
            ORDER BY total_revenue DESC
            LIMIT %s
            """,
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]


def get_busiest_hours(
    user: CurrentUser,
    *,
    station_id: int | None = None,
) -> list[dict[str, Any]]:
    """Query hourly station demand (`v_station_hourly_load` — Proposal DQL R12)."""
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT iso_day_of_week,
                   hour_of_day,
                   SUM(session_count)::BIGINT                     AS session_count,
                   ROUND(AVG(avg_duration_minutes)::NUMERIC, 1)   AS avg_duration_minutes,
                   SUM(total_kwh)                                 AS total_kwh
            FROM v_station_hourly_load
            WHERE (%s::BIGINT IS NULL OR station_id = %s)
            GROUP BY iso_day_of_week, hour_of_day
            ORDER BY iso_day_of_week ASC, hour_of_day ASC
            """,
            (station_id, station_id),
        )
        return [dict(r) for r in cur.fetchall()]


def get_overdue_maintenance(
    user: CurrentUser,
    *,
    station_id: int | None = None,
) -> list[dict[str, Any]]:
    """List overdue maintenance tasks & past-due chargers (`v_overdue_maintenance` — Proposal DQL R14)."""
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT *
            FROM v_overdue_maintenance
            WHERE (%s::BIGINT IS NULL OR station_id = %s)
            ORDER BY days_overdue DESC, charger_code ASC
            """,
            (station_id, station_id),
        )
        return [dict(r) for r in cur.fetchall()]


def explain_session_date_index(
    user: CurrentUser,
    *,
    start_dt: datetime,
    end_dt: datetime,
) -> str:
    """Run `EXPLAIN (ANALYZE, BUFFERS)` to demonstrate `idx_sessions_start_time` live."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
            SELECT session_id, customer_id, energy_kwh, total_cost
            FROM sessions
            WHERE start_time >= %s AND start_time < %s
            ORDER BY start_time DESC
            """,
            (start_dt, end_dt),
        )
        lines = [next(iter(r.values())) for r in cur.fetchall()]
        return "\n".join(lines)


def get_customer_wallet_balance(user: CurrentUser) -> Decimal | None:
    """Fetch the latest wallet balance for a logged-in customer."""
    if user.role != Role.CUSTOMER or user.is_demo:
        return user.balance
    with user_transaction(user) as cur:
        cur.execute(
            "SELECT balance FROM customers WHERE customer_id = %s",
            (user.user_id,),
        )
        row = cur.fetchone()
        return Decimal(row["balance"]) if row else user.balance

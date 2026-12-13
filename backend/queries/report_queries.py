"""Analytical DQL queries for dashboards, revenue reports, peak hours, maintenance, and Data Dictionary.

Uses standard SQL taught in CENG454 Lectures 3, 4, 5, 7, and 10.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from backend.db import user_transaction
from backend.models import CurrentUser, Role
from backend.queries.builder import WhereBuilder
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

    wb = (
        WhereBuilder()
        .gte("revenue_date", date_from)
        .lte("revenue_date", date_to)
        .eq("station_id", station_id)
    )
    where_sql, params = wb.build()

    ovd_wb = WhereBuilder().eq("station_id", station_id)
    ovd_where, ovd_params = ovd_wb.build()

    with user_transaction(user) as cur:
        cur.execute(
            f"""
            SELECT
                COALESCE(SUM(total_revenue), 0) AS total_revenue,
                COALESCE(SUM(total_kwh), 0)     AS total_kwh,
                COALESCE(SUM(renewable_kwh), 0) AS renewable_kwh,
                COALESCE(SUM(session_count), 0) AS paid_sessions
            FROM v_station_daily_revenue
            {where_sql}
            """,
            params,
        )
        rev = dict(cur.fetchone())

        cur.execute(
            f"SELECT COUNT(*) AS overdue_count FROM v_overdue_maintenance {ovd_where}",
            ovd_params,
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
    """Query daily revenue per station (`v_station_daily_revenue`)."""
    require_role(user, Role.ADMIN)
    wb = (
        WhereBuilder()
        .gte("revenue_date", date_from)
        .lte("revenue_date", date_to)
        .eq("station_id", station_id)
    )
    where_sql, params = wb.build()

    with user_transaction(user) as cur:
        cur.execute(
            f"""
            SELECT station_id,
                   station_name,
                   city,
                   revenue_date,
                   session_count,
                   total_kwh,
                   renewable_kwh,
                   total_revenue
            FROM   v_station_daily_revenue
            {where_sql}
            ORDER BY revenue_date ASC, station_name ASC
            """,
            params,
        )
        return [dict(r) for r in cur.fetchall()]


def get_monthly_station_revenue(
    user: CurrentUser,
    *,
    station_id: int | None = None,
) -> list[dict[str, Any]]:
    """Query monthly revenue per station (`v_station_monthly_revenue`)."""
    require_role(user, Role.ADMIN)
    wb = WhereBuilder().eq("station_id", station_id)
    where_sql, params = wb.build()

    with user_transaction(user) as cur:
        cur.execute(
            f"""
            SELECT station_id,
                   station_name,
                   city,
                   revenue_month,
                   session_count,
                   total_kwh,
                   renewable_kwh,
                   total_revenue
            FROM   v_station_monthly_revenue
            {where_sql}
            ORDER BY revenue_month DESC, total_revenue DESC
            """,
            params,
        )
        return [dict(r) for r in cur.fetchall()]


def get_top_customers(
    user: CurrentUser,
    *,
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Aggregate top customers from `v_monthly_customer_revenue`."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT customer_id,
                   full_name,
                   email,
                   SUM(session_count) AS total_sessions,
                   SUM(total_kwh)     AS total_kwh,
                   SUM(total_revenue) AS total_revenue
            FROM   v_monthly_customer_revenue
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
    """Query hourly station demand (`v_station_hourly_load`)."""
    require_role(user, Role.ADMIN, Role.STAFF)
    wb = WhereBuilder().eq("station_id", station_id)
    where_sql, params = wb.build()

    with user_transaction(user) as cur:
        cur.execute(
            f"""
            SELECT iso_day_of_week,
                   hour_of_day,
                   SUM(session_count)             AS session_count,
                   ROUND(AVG(avg_duration_minutes), 1) AS avg_duration_minutes,
                   SUM(total_kwh)                 AS total_kwh
            FROM   v_station_hourly_load
            {where_sql}
            GROUP BY iso_day_of_week, hour_of_day
            ORDER BY iso_day_of_week ASC, hour_of_day ASC
            """,
            params,
        )
        return [dict(r) for r in cur.fetchall()]


def get_overdue_maintenance(
    user: CurrentUser,
    *,
    station_id: int | None = None,
) -> list[dict[str, Any]]:
    """List overdue maintenance tasks (`v_overdue_maintenance`)."""
    require_role(user, Role.ADMIN, Role.STAFF)
    wb = WhereBuilder().eq("station_id", station_id)
    where_sql, params = wb.build()

    with user_transaction(user) as cur:
        cur.execute(
            f"""
            SELECT *
            FROM   v_overdue_maintenance
            {where_sql}
            ORDER BY days_overdue DESC, charger_code ASC
            """,
            params,
        )
        return [dict(r) for r in cur.fetchall()]


def get_data_dictionary(user: CurrentUser) -> dict[str, list[dict[str, Any]]]:
    """Inspect tables, views, constraints, indexes, and table comments (Lecture 10 Data Dictionary)."""
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT t.table_name,
                   t.table_type,
                   COALESCE(pg_catalog.obj_description(c.oid), '') AS table_comment
            FROM   information_schema.tables t
            LEFT JOIN pg_catalog.pg_class c
                   ON (c.relname = t.table_name)
            LEFT JOIN pg_catalog.pg_namespace n
                   ON (n.oid = c.relnamespace AND n.nspname = 'public')
            WHERE  t.table_schema = 'public'
            AND    t.table_type = 'BASE TABLE'
            ORDER BY t.table_name ASC
            """
        )
        tables = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT table_name AS view_name
            FROM   information_schema.views
            WHERE  table_schema = 'public'
            ORDER BY table_name ASC
            """
        )
        views = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT table_name,
                   constraint_name,
                   constraint_type
            FROM   information_schema.table_constraints
            WHERE  table_schema = 'public'
            AND    constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY', 'UNIQUE', 'CHECK')
            ORDER BY table_name ASC, constraint_type ASC, constraint_name ASC
            """
        )
        constraints = [dict(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT tablename AS table_name,
                   indexname AS index_name,
                   indexdef  AS index_definition
            FROM   pg_indexes
            WHERE  schemaname = 'public'
            ORDER BY tablename ASC, indexname ASC
            """
        )
        indexes = [dict(r) for r in cur.fetchall()]

    return {
        "tables": tables,
        "views": views,
        "constraints": constraints,
        "indexes": indexes,
    }


def get_customer_wallet_balance(user: CurrentUser) -> Decimal | None:
    """Fetch the latest wallet balance for a logged-in customer."""
    if user.role != Role.CUSTOMER:
        return user.balance
    with user_transaction(user) as cur:
        cur.execute(
            "SELECT balance FROM customers WHERE customer_id = %s",
            (user.user_id,),
        )
        row = cur.fetchone()
        return Decimal(row["balance"]) if row else user.balance

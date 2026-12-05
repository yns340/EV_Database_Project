"""Unit tests verifying RBAC enforcement on Sude's DQL report queries."""

from datetime import datetime, timezone
import pytest

from backend.models import CurrentUser, Role
from backend.queries import report_queries
from backend.security import AuthorizationError

STAFF_USER = CurrentUser(
    user_id=2,
    email="staff@ev.local",
    full_name="Staff User",
    role=Role.STAFF,
)

CUSTOMER_USER = CurrentUser(
    user_id=3,
    email="customer@ev.local",
    full_name="Customer User",
    role=Role.CUSTOMER,
)


def test_revenue_and_explain_queries_are_admin_only():
    for fn in (
        lambda: report_queries.get_admin_kpis(STAFF_USER),
        lambda: report_queries.get_daily_station_revenue(STAFF_USER),
        lambda: report_queries.get_monthly_station_revenue(STAFF_USER),
        lambda: report_queries.get_top_customers(STAFF_USER),
        lambda: report_queries.explain_session_date_index(
            STAFF_USER,
            start_dt=datetime.now(timezone.utc),
            end_dt=datetime.now(timezone.utc),
        ),
    ):
        with pytest.raises(AuthorizationError):
            fn()


def test_operational_dql_queries_reject_customers():
    with pytest.raises(AuthorizationError):
        report_queries.get_busiest_hours(CUSTOMER_USER)

    with pytest.raises(AuthorizationError):
        report_queries.get_overdue_maintenance(CUSTOMER_USER)

"""Unit tests for RBAC guards, password hashing, and parameterized SQL search builder."""

import pytest

from backend.models import CurrentUser, Role
from backend.queries.builder import WhereBuilder, build_paginated_query
from backend.security import (
    AuthorizationError,
    hash_password,
    require_role,
    verify_password,
)


def test_password_hash_and_verify():
    pw_hash = hash_password("StrongPass123!")
    assert pw_hash != "StrongPass123!"
    assert verify_password("StrongPass123!", pw_hash) is True
    assert verify_password("WrongPass123!", pw_hash) is False


def test_short_password_rejected():
    with pytest.raises(ValueError, match="at least 8"):
        hash_password("short")


def test_require_role_enforces_admin_staff_customer():
    staff = CurrentUser(
        user_id=10,
        email="staff@ev.local",
        full_name="Staff User",
        role=Role.STAFF,
    )
    assert require_role(staff, Role.ADMIN, Role.STAFF) == staff

    with pytest.raises(AuthorizationError):
        require_role(staff, Role.ADMIN)

    with pytest.raises(AuthorizationError):
        require_role(None, Role.CUSTOMER)


def test_where_builder_and_paginated_query_whitelist():
    wb = (
        WhereBuilder()
        .eq("s.customer_id", 42)
        .in_list("s.payment_status", ["PAID", "FAILED"])
        .ilike_any(["u.full_name", "u.email"], "berke_100%")
        .gte("s.total_cost", 50)
    )

    query, params = build_paginated_query(
        select_columns="s.session_id, s.total_cost",
        from_clause="sessions s JOIN users u ON u.user_id = s.customer_id",
        where=wb,
        sortable_columns={"start_time": "s.start_time", "cost": "s.total_cost"},
        default_sort="start_time",
        sort_by="DROP TABLE sessions;--",  # falls back safely to default_sort
        descending=True,
        limit=20,
        offset=40,
    )

    sql_text = query.as_string(None)
    assert "ORDER BY s.start_time DESC" in sql_text
    assert "DROP TABLE" not in sql_text
    assert "COUNT(*) OVER () AS _total_count" in sql_text
    assert params["_limit"] == 20
    assert params["_offset"] == 40
    # Wildcards in user text are escaped for ILIKE
    q_values = [v for k, v in params.items() if k.startswith("q_")]
    assert q_values == ["%berke\\_100\\%%"]

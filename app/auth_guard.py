"""Streamlit session-state authentication helpers and page-level RBAC guard."""

from decimal import Decimal
import streamlit as st

from backend.models import CurrentUser, Role

SESSION_USER_KEY = "current_user"

DEMO_USERS: dict[Role, CurrentUser] = {
    Role.ADMIN: CurrentUser(
        user_id=1,
        email="admin@ev.local",
        full_name="Demo Admin",
        role=Role.ADMIN,
        is_demo=True,
    ),
    Role.STAFF: CurrentUser(
        user_id=2,
        email="staff@ev.local",
        full_name="Demo Staff (Ankara Station)",
        role=Role.STAFF,
        station_id=1,
        is_demo=True,
    ),
    Role.CUSTOMER: CurrentUser(
        user_id=3,
        email="customer@ev.local",
        full_name="Demo Customer",
        role=Role.CUSTOMER,
        balance=Decimal("850.00"),
        is_demo=True,
    ),
}


def get_current_user() -> CurrentUser | None:
    return st.session_state.get(SESSION_USER_KEY)


def set_current_user(user: CurrentUser) -> None:
    st.session_state[SESSION_USER_KEY] = user


def logout_user() -> None:
    st.session_state.pop(SESSION_USER_KEY, None)


def require_page_role(*allowed_roles: Role) -> CurrentUser:
    """Enforce role access at the top of every Streamlit page (defence in depth)."""
    user = get_current_user()
    if user is None:
        st.error("Please sign in to access this page.")
        st.stop()
    if not user.is_active:
        st.error("Your account is deactivated.")
        st.stop()
    if allowed_roles and user.role not in allowed_roles:
        allowed_str = ", ".join(r.value for r in allowed_roles)
        st.error(f"Access denied for role '{user.role.value}' (requires: {allowed_str}).")
        st.stop()
    return user

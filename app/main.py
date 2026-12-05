"""Entry point for the Streamlit multipage application (`streamlit run app/main.py`)."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from app.auth_guard import (
    DEMO_USERS,
    get_current_user,
    logout_user,
    set_current_user,
)
from backend.db import DatabaseConfigError
from backend.models import Role
from backend.queries import report_queries
from backend.security import AuthenticationError
from backend.services import auth_service

st.set_page_config(
    page_title="EV Charging Station Management",
    page_icon="⚡",
    layout="wide",
)


def render_login_page() -> None:
    st.title("⚡ EV Charging Station Management System")
    st.caption("CENG454 Database Applications — Role-Based Operations & Self-Service Portal")

    tab_login, tab_register = st.tabs(["Sign In", "Customer Registration"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email", placeholder="admin@ev.local")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In", type="primary")

        if submitted:
            try:
                user = auth_service.login(email, password)
                set_current_user(user)
                st.rerun()
            except (AuthenticationError, DatabaseConfigError, Exception) as exc:
                st.error(str(exc))

    with tab_register:
        with st.form("register_form"):
            full_name = st.text_input("Full Name")
            reg_email = st.text_input("Email Address")
            phone = st.text_input("Phone (optional)")
            reg_password = st.text_input("Password (min 8 characters)", type="password")
            reg_submitted = st.form_submit_button("Create Customer Account")

        if reg_submitted:
            try:
                user = auth_service.register_customer(full_name, reg_email, phone, reg_password)
                set_current_user(user)
                st.rerun()
            except (ValueError, DatabaseConfigError, Exception) as exc:
                st.error(str(exc))

    with st.expander("Developer UI Preview (Stub Roles before DB is connected)"):
        st.caption(
            "Use these stub roles during UI development while PostgreSQL or Schema v2 migrations are being set up."
        )
        c1, c2, c3 = st.columns(3)
        if c1.button("Preview as ADMIN", use_container_width=True):
            set_current_user(DEMO_USERS[Role.ADMIN])
            st.rerun()
        if c2.button("Preview as STAFF", use_container_width=True):
            set_current_user(DEMO_USERS[Role.STAFF])
            st.rerun()
        if c3.button("Preview as CUSTOMER", use_container_width=True):
            set_current_user(DEMO_USERS[Role.CUSTOMER])
            st.rerun()


def build_navigation_for_role(role: Role):
    pages_dir = Path(__file__).resolve().parent / "pages"

    account_page = st.Page(
        str(pages_dir / "shared" / "account.py"),
        title="My Account",
        icon="👤",
    )

    if role == Role.ADMIN:
        return st.navigation(
            {
                "Administration": [
                    st.Page(
                        str(pages_dir / "admin" / "overview.py"),
                        title="Revenue & Reports",
                        icon="📊",
                        default=True,
                    ),
                    st.Page(
                        str(pages_dir / "admin" / "stations_chargers.py"),
                        title="Stations & Chargers",
                        icon="🔌",
                    ),
                    st.Page(
                        str(pages_dir / "admin" / "users.py"),
                        title="Users & Roles",
                        icon="🛡️",
                    ),
                ],
                "Operations": [
                    st.Page(
                        str(pages_dir / "staff" / "operations.py"),
                        title="Sessions & Status Board",
                        icon="⚡",
                    ),
                    st.Page(
                        str(pages_dir / "staff" / "maintenance.py"),
                        title="Maintenance Tasks",
                        icon="🛠️",
                    ),
                    st.Page(
                        str(pages_dir / "shared" / "energy.py"),
                        title="Solar & Battery Energy",
                        icon="☀️",
                    ),
                ],
                "Account": [account_page],
            }
        )

    if role == Role.STAFF:
        return st.navigation(
            {
                "Station Operations": [
                    st.Page(
                        str(pages_dir / "staff" / "operations.py"),
                        title="Sessions & Status Board",
                        icon="⚡",
                        default=True,
                    ),
                    st.Page(
                        str(pages_dir / "staff" / "maintenance.py"),
                        title="Maintenance Tasks",
                        icon="🛠️",
                    ),
                    st.Page(
                        str(pages_dir / "shared" / "energy.py"),
                        title="Solar & Battery Energy",
                        icon="☀️",
                    ),
                ],
                "Account": [account_page],
            }
        )

    return st.navigation(
        {
            "Customer Self-Service": [
                st.Page(
                    str(pages_dir / "customer" / "portal.py"),
                    title="Charging & Wallet",
                    icon="🚗",
                    default=True,
                ),
            ],
            "Account": [account_page],
        }
    )


def main() -> None:
    user = get_current_user()
    if user is None:
        nav = st.navigation([st.Page(render_login_page, title="Sign In", icon="🔐")])
        nav.run()
        return

    with st.sidebar:
        st.markdown(f"**{user.full_name}**")
        badge = f"`{user.role.value}`" + (" · `DEMO STUB`" if user.is_demo else "")
        st.caption(f"{user.email}  \nRole: {badge}")
        if user.role == Role.CUSTOMER:
            try:
                live_bal = report_queries.get_customer_wallet_balance(user)
            except Exception:
                live_bal = user.balance
            if live_bal is not None:
                st.metric("Wallet Balance", f"{live_bal:.2f} TRY")
        if st.button("Sign Out", use_container_width=True):
            logout_user()
            st.rerun()

    nav = build_navigation_for_role(user.role)
    nav.run()


if __name__ == "__main__":
    main()

"""Entry point for the Streamlit application (`streamlit run app/main.py`)."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from app.auth_guard import get_current_user, set_current_user
from app.components.feedback import (
    apply_green_theme_css,
    flash_toast,
    get_brand_logo_html,
    render_flash_toasts,
    show_error_toast,
)
from app.components.header import (
    default_page_for_role,
    get_active_page,
    render_top_header,
    set_active_page,
)
from app.pages.admin import overview as admin_overview_page
from app.pages.admin import stations_chargers as admin_stations_page
from app.pages.admin import users as admin_users_page
from app.pages.customer import portal as customer_portal_page
from app.pages.shared import account as shared_account_page
from app.pages.shared import energy as shared_energy_page
from app.pages.staff import maintenance as staff_maintenance_page
from app.pages.staff import operations as staff_operations_page
from backend.db import DatabaseConfigError
from backend.security import AuthenticationError
from backend.services import auth_service

st.set_page_config(
    page_title="EV ChargeHub — Charging Station Management",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PAGE_HANDLERS = {
    "admin_overview": admin_overview_page.render,
    "admin_stations": admin_stations_page.render,
    "admin_users": admin_users_page.render,
    "staff_operations": staff_operations_page.render,
    "staff_maintenance": staff_maintenance_page.render,
    "shared_energy": shared_energy_page.render,
    "customer_portal": customer_portal_page.render,
    "shared_account": shared_account_page.render,
}


def render_login_page() -> None:
    _, center_col, _ = st.columns([1.2, 1.5, 1.2])
    with center_col:
        st.markdown(
            '<div style="text-align:center; padding: 1.5rem 0 0.8rem 0;">'
            f"{get_brand_logo_html()}"
            '<p style="color:#0F3D6E; font-size:0.98rem; margin:8px 0 12px 0; font-weight:500;">'
            "Solar-Assisted EV Fast Charging, Instant Reservations & Prepaid Wallet"
            "</p>"
            '<div style="display:flex; justify-content:center; flex-wrap:wrap; gap:8px; margin-bottom:6px;">'
            '<span class="ev-badge ev-badge-amber">☀️ Renewable Solar</span>'
            '<span class="ev-badge ev-badge-green">⚡ Up to 180 kW DC</span>'
            '<span class="ev-badge ev-badge-blue">📅 Zero-Overlap Booking</span>'
            "</div>"
            "</div>",
            unsafe_allow_html=True,
        )

        tab_login, tab_register = st.tabs(["Sign In", "Customer Registration"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email", placeholder="admin@ev.local")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

            if submitted:
                try:
                    with st.spinner("Signing in..."):
                        user = auth_service.login(email, password)
                    set_current_user(user)
                    set_active_page(default_page_for_role(user.role))
                    flash_toast(f"Welcome back, {user.full_name}!")
                    st.rerun()
                except (AuthenticationError, DatabaseConfigError, Exception) as exc:
                    show_error_toast(str(exc))

        with tab_register:
            with st.form("register_form"):
                full_name = st.text_input("Full Name", placeholder="Ada Lovelace")
                reg_email = st.text_input("Email Address", placeholder="ada@example.com")
                phone = st.text_input("Phone (optional)", placeholder="555 123 4567")
                reg_password = st.text_input("Password (min 8 characters)", type="password")
                reg_submitted = st.form_submit_button(
                    "Create Customer Account", type="primary", use_container_width=True
                )

            if reg_submitted:
                try:
                    with st.spinner("Creating customer account..."):
                        user = auth_service.register_customer(full_name, reg_email, phone, reg_password)
                    set_current_user(user)
                    set_active_page(default_page_for_role(user.role))
                    flash_toast(f"Account created! Welcome, {user.full_name}.")
                    st.rerun()
                except (ValueError, DatabaseConfigError, Exception) as exc:
                    show_error_toast(str(exc))


def main() -> None:
    apply_green_theme_css()
    render_flash_toasts()

    user = get_current_user()
    if user is None:
        render_login_page()
        return

    render_top_header(user)
    active_page = get_active_page(user.role)
    handler = PAGE_HANDLERS.get(active_page, PAGE_HANDLERS[default_page_for_role(user.role)])
    handler()


if __name__ == "__main__":
    main()

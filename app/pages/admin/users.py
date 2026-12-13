"""Admin-only User & Role-Based Access Control management page."""

from datetime import date
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import flash_toast, render_hero_banner, show_error_toast
from app.components.filters import render_pagination, render_sql_preview
from app.components.tables import render_styled_table
from backend.models import Role
from backend.services import station_service, user_service


def render() -> None:
    user = require_page_role(Role.ADMIN)

    render_hero_banner(
        "Users & Role-Based Access Control",
        "Search accounts across ADMIN, STAFF, and CUSTOMER roles, manage activation status, and onboard new personnel.",
        badge="Access Control",
    )

    stations = station_service.list_stations(user)
    station_choices: dict[str, int | None] = {"Unassigned / HQ": None}
    for s in stations:
        station_choices[f"{s['name']} ({s['city']})"] = int(s["station_id"])

    tab_search, tab_create = st.tabs(["Search Users & Status", "Create Staff / Admin Account"])

    with tab_search:
        with st.form("user_search_form"):
            c1, c2, c3, c4, c5 = st.columns([2.2, 1.2, 1.2, 1.2, 1.0], vertical_alignment="bottom")
            q_text = c1.text_input("Name or Email", placeholder="Search by name or email...")
            role_opt = c2.selectbox("Role", ["ALL", Role.ADMIN.value, Role.STAFF.value, Role.CUSTOMER.value])
            status_opt = c3.selectbox("Status", ["ALL", "ACTIVE", "DEACTIVATED"])
            sort_by = c4.selectbox("Sort By", ["created_at", "full_name", "email", "role"])
            if c5.form_submit_button("🔍 Search", type="primary", use_container_width=True):
                st.session_state["adm_usr_page"] = 0

        offset = int(st.session_state.get("adm_usr_page", 0)) * 25
        active_val = None if status_opt == "ALL" else (status_opt == "ACTIVE")
        role_val = None if role_opt == "ALL" else role_opt

        page = user_service.search_users(
            user,
            search_text=q_text,
            role=role_val,
            is_active=active_val,
            sort_by=sort_by,
            limit=25,
            offset=offset,
            include_sql=True,
        )
        render_styled_table(page.rows, empty_message="No matching users found.")
        render_pagination("adm_usr", page.total_count, page_size=25)
        render_sql_preview(page.rendered_sql, is_admin=True)

        if page.rows:
            st.divider()
            st.subheader("Activate / Deactivate Account")
            user_map = {
                f"#{r['user_id']} · {r['full_name']} ({r['email']} — {r['role']})": r
                for r in page.rows
            }
            a1, a2 = st.columns([3, 1], vertical_alignment="bottom")
            chosen_label = a1.selectbox("Select Account", list(user_map.keys()))
            chosen = user_map[chosen_label]
            next_state = not bool(chosen["is_active"])
            btn_label = "✅ Activate User" if next_state else "⛔ Deactivate User"
            if a2.button(btn_label, use_container_width=True):
                try:
                    with st.spinner("Updating account status..."):
                        user_service.set_user_active(user, int(chosen["user_id"]), next_state)
                    flash_toast(f"Updated status for {chosen['email']}.")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))

    with tab_create:
        st.subheader("Create New Staff or Admin Account")
        with st.form("create_staff_admin_form"):
            u1, u2 = st.columns(2)
            full_name = u1.text_input("Full Name")
            email = u2.text_input("Email Address")

            u3, u4 = st.columns(2)
            new_role = u3.selectbox("Role", [Role.STAFF.value, Role.ADMIN.value])
            password = u4.text_input("Initial Password (min 8 chars)", type="password")

            u5, u6, u7 = st.columns(3)
            st_pick = u5.selectbox("Assigned Station (for STAFF)", list(station_choices.keys()))
            job_title = u6.text_input("Job Title", value="Station Operator")
            hire_dt = u7.date_input("Hire Date", value=date.today())

            if st.form_submit_button("➕ Create Account", type="primary"):
                try:
                    with st.spinner("Creating user account..."):
                        uid = user_service.create_staff_or_admin(
                            user,
                            full_name=full_name,
                            email=email,
                            plain_password=password,
                            role=new_role,
                            station_id=station_choices[st_pick],
                            job_title=job_title,
                            hire_date=hire_dt,
                        )
                    flash_toast(f"Created {new_role} account #{uid} ({email}).")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))

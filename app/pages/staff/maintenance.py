"""Staff & Admin Maintenance Tasks, Overdue Alerts, and Admin Task Assignment."""

from datetime import date, timedelta
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import flash_toast, render_hero_banner, show_error_toast
from app.components.filters import render_pagination, render_sql_preview
from app.components.tables import render_styled_table
from backend.models import MaintenanceStatus, MaintenanceType, Role
from backend.queries import report_queries
from backend.services import (
    charger_service,
    maintenance_service,
    station_service,
    user_service,
)


def render() -> None:
    user = require_page_role(Role.ADMIN, Role.STAFF)
    is_admin = user.role == Role.ADMIN

    render_hero_banner(
        "Charger Maintenance & Overdue Alerts",
        "Monitor overdue maintenance work orders, filter technician tasks, and update inspection status.",
        badge="Field Maintenance",
    )

    stations = station_service.list_stations(user)
    station_map: dict[str, int | None] = {"All Stations": None}
    for s in stations:
        station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

    tabs = ["Overdue Alerts", "Search & Update Tasks"]
    if is_admin:
        tabs.append("Create & Assign Task (Admin)")

    rendered_tabs = st.tabs(tabs)

    with rendered_tabs[0]:
        st_pick = st.selectbox("Filter by Station", list(station_map.keys()), key="ovd_st")
        overdue_rows = report_queries.get_overdue_maintenance(user, station_id=station_map[st_pick])
        if overdue_rows:
            st.warning(f"{len(overdue_rows)} overdue maintenance item(s) require attention.")
            render_styled_table(overdue_rows)
        else:
            st.success("No overdue maintenance tasks!")

    with rendered_tabs[1]:
        with st.form("maint_search_form"):
            c1, c2, c3, c4 = st.columns([2.0, 1.8, 1.5, 1.0], vertical_alignment="bottom")
            q_txt = c1.text_input("Charger Code / Description", placeholder="Search work order...")
            st_f = c2.selectbox("Station", list(station_map.keys()), key="mt_st")
            statuses = c3.multiselect("Status", [s.value for s in MaintenanceStatus])
            if c4.form_submit_button("🔍 Filter", type="primary", use_container_width=True):
                st.session_state["mt_page"] = 0

            with st.expander("⚙️ More Filters (Task Type, Overdue, Assigned to Me)", expanded=False):
                m1, m2, m3 = st.columns([2.0, 1.0, 1.2], vertical_alignment="bottom")
                types = m1.multiselect("Task Type", [t.value for t in MaintenanceType])
                overdue_only = m2.checkbox("Overdue Only", value=False)
                mine_only = m3.checkbox("Assigned to Me Only", value=(user.role == Role.STAFF))

        offset = int(st.session_state.get("mt_page", 0)) * 20
        page = maintenance_service.search_tasks(
            user,
            station_id=station_map[st_f],
            assigned_staff_id=user.user_id if mine_only else None,
            statuses=statuses or None,
            task_types=types or None,
            overdue_only=overdue_only,
            search_text=q_txt,
            limit=20,
            offset=offset,
            include_sql=is_admin,
        )
        render_styled_table(page.rows, empty_message="No maintenance tasks found.")
        render_pagination("mt", page.total_count, page_size=20)
        render_sql_preview(page.rendered_sql, is_admin=is_admin)

        updatable = [
            r
            for r in page.rows
            if r["status"] in {MaintenanceStatus.SCHEDULED.value, MaintenanceStatus.IN_PROGRESS.value}
            and (is_admin or r["assigned_staff_id"] == user.user_id)
        ]
        if updatable:
            st.divider()
            st.subheader("Update Work Order Status")
            t_map = {
                f"Task #{r['task_id']} · {r['charger_code']} ({r['task_type']} — {r['status']})": int(r["task_id"])
                for r in updatable
            }
            with st.form("update_maint_status_form"):
                u1, u2 = st.columns([2, 1])
                t_pick = u1.selectbox("Task", list(t_map.keys()))
                next_st = u2.selectbox(
                    "New Status",
                    [MaintenanceStatus.IN_PROGRESS.value, MaintenanceStatus.DONE.value],
                )
                notes = st.text_input("Completion / Technician Notes (optional)")
                if st.form_submit_button("💾 Save Status", type="primary"):
                    try:
                        with st.spinner("Updating maintenance task..."):
                            maintenance_service.update_task_status(
                                user, t_map[t_pick], next_st, notes=notes
                            )
                        flash_toast(f"Task status updated to {next_st}.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

    if is_admin:
        with rendered_tabs[2]:
            st.subheader("Schedule & Assign Maintenance Task")
            chargers = charger_service.get_status_board(user)
            staff_list = user_service.list_staff_members(user)
            ch_choices = {f"{c['charger_code']} — {c['station_name']}": int(c["charger_id"]) for c in chargers}
            stf_choices: dict[str, int | None] = {"Unassigned": None}
            for sm in staff_list:
                stf_choices[f"{sm['full_name']} ({sm['job_title']})"] = int(sm["staff_id"])

            with st.form("create_maint_task_form"):
                a1, a2, a3 = st.columns(3)
                ch_lbl = a1.selectbox("Charger", list(ch_choices.keys()) or ["No chargers"])
                t_type = a2.selectbox("Task Type", [t.value for t in MaintenanceType])
                sched_dt = a3.date_input("Scheduled Date", value=date.today() + timedelta(days=3))
                stf_lbl = st.selectbox("Assign Technician", list(stf_choices.keys()))
                desc = st.text_area("Work Description", placeholder="Inspect DC cooling loop and connector pins.")
                if st.form_submit_button("➕ Create Task", type="primary", disabled=not ch_choices):
                    try:
                        with st.spinner("Creating maintenance task..."):
                            tid = maintenance_service.create_task(
                                user,
                                charger_id=ch_choices[ch_lbl],
                                task_type=t_type,
                                scheduled_date=sched_dt,
                                description=desc,
                                assigned_staff_id=stf_choices[stf_lbl],
                            )
                        flash_toast(f"Maintenance task #{tid} created.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

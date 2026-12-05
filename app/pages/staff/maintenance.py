"""Staff & Admin Maintenance Tasks, Overdue Alerts, and Admin Task Assignment."""

from datetime import date, timedelta
import pandas as pd
import streamlit as st

from app import demo_data
from app.auth_guard import require_page_role
from app.components.filters import render_pagination, render_sql_preview
from backend.models import MaintenanceStatus, MaintenanceType, Role
from backend.queries import report_queries
from backend.services import (
    charger_service,
    maintenance_service,
    station_service,
    user_service,
)

user = require_page_role(Role.ADMIN, Role.STAFF)
is_admin = user.role == Role.ADMIN

st.title("🛠️ Charger Maintenance & Overdue Alerts")
st.caption("Monitor overdue tasks (`v_overdue_maintenance`), filter work orders via SQL, and complete assigned inspections.")

stations = demo_data.DEMO_STATIONS if user.is_demo else station_service.list_stations(user)
station_map: dict[str, int | None] = {"All Stations": None}
for s in stations:
    station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

tabs = ["Overdue Alerts (`v_overdue_maintenance`)", "Search & Update Tasks (SQL)"]
if is_admin:
    tabs.append("Create & Assign Task (Admin)")

rendered_tabs = st.tabs(tabs)

with rendered_tabs[0]:
    st_pick = st.selectbox("Station", list(station_map.keys()), key="ovd_st")
    overdue_rows = (
        demo_data.demo_overdue_maintenance()
        if user.is_demo
        else report_queries.get_overdue_maintenance(user, station_id=station_map[st_pick])
    )
    if overdue_rows:
        st.warning(f"{len(overdue_rows)} overdue maintenance item(s) require attention.")
        st.dataframe(pd.DataFrame(overdue_rows), use_container_width=True, hide_index=True)
    else:
        st.success("No overdue maintenance tasks!")

with rendered_tabs[1]:
    with st.form("maint_search_form"):
        c1, c2, c3, c4 = st.columns(4)
        st_f = c1.selectbox("Station", list(station_map.keys()), key="mt_st")
        statuses = c2.multiselect("Status", [s.value for s in MaintenanceStatus])
        types = c3.multiselect("Task Type", [t.value for t in MaintenanceType])
        q_txt = c4.text_input("Charger Code / Description (`ILIKE`)")

        c5, c6 = st.columns(2)
        overdue_only = c5.checkbox("Overdue Only", value=False)
        mine_only = c6.checkbox("Assigned to Me Only", value=(user.role == Role.STAFF))
        if st.form_submit_button("Filter Maintenance Tasks", type="primary"):
            st.session_state["mt_page"] = 0

    if user.is_demo:
        st.dataframe(pd.DataFrame(demo_data.demo_overdue_maintenance()), use_container_width=True, hide_index=True)
    else:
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
        st.dataframe(pd.DataFrame(page.rows), use_container_width=True, hide_index=True)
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
                t_pick = st.selectbox("Task", list(t_map.keys()))
                next_st = st.selectbox(
                    "New Status",
                    [MaintenanceStatus.IN_PROGRESS.value, MaintenanceStatus.DONE.value],
                )
                notes = st.text_input("Completion / Technician Notes (optional)")
                if st.form_submit_button("Save Status"):
                    try:
                        maintenance_service.update_task_status(
                            user, t_map[t_pick], next_st, notes=notes
                        )
                        st.success("Task updated (`trg_maintenance_status` synchronized charger state).")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

if is_admin:
    with rendered_tabs[2]:
        st.subheader("Schedule & Assign Maintenance Task")
        if user.is_demo:
            st.info("Connect PostgreSQL to create tasks.")
        else:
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
                if st.form_submit_button("Create Task", type="primary", disabled=not ch_choices):
                    try:
                        tid = maintenance_service.create_task(
                            user,
                            charger_id=ch_choices[ch_lbl],
                            task_type=t_type,
                            scheduled_date=sched_dt,
                            description=desc,
                            assigned_staff_id=stf_choices[stf_lbl],
                        )
                        st.success(f"Created maintenance task #{tid}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

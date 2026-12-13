"""Admin-only Stations & Chargers CRUD, Tariff Management, and SQL Search."""

from datetime import date, timedelta
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import flash_toast, render_hero_banner, show_error_toast
from app.components.filters import render_pagination, render_sql_preview
from app.components.tables import render_styled_table
from backend.models import ChargerStatus, ConnectorType, Role, StationStatus
from backend.services import charger_service, station_service


def render() -> None:
    user = require_page_role(Role.ADMIN)

    render_hero_banner(
        "Stations & Chargers Management",
        "Manage charging stations, update kWh tariffs and power specs, and filter units with live SQL.",
        badge="Admin Infrastructure",
    )

    stations = station_service.list_stations(user)
    station_map = {f"{s['name']} ({s['city']})": int(s["station_id"]) for s in stations}

    tab_chargers, tab_add_charger, tab_stations = st.tabs(
        ["Search & Edit Chargers", "Add New Charger", "Stations Management"]
    )

    with tab_chargers:
        with st.form("admin_charger_filter"):
            c1, c2, c3, c4 = st.columns([2.0, 2.0, 1.5, 1.1], vertical_alignment="bottom")
            keyword = c1.text_input("Search Code / Model / City", placeholder="e.g. ANK1, ABB, Ankara")
            st_choice = c2.selectbox("Station", ["All Stations", *station_map.keys()])
            statuses = c3.multiselect("Status", [s.value for s in ChargerStatus])
            if c4.form_submit_button("🔍 Search", type="primary", use_container_width=True):
                st.session_state["adm_ch_page"] = 0

            with st.expander("⚙️ More Filters (Connector, Power, Tariff & Sort)", expanded=False):
                m1, m2, m3, m4, m5 = st.columns([1.8, 1.2, 1.2, 1.3, 0.9], vertical_alignment="bottom")
                connectors = m1.multiselect("Connector Type", [c.value for c in ConnectorType])
                min_kw = m2.number_input("Min Power (kW)", min_value=0.0, value=0.0, step=22.0)
                max_price = m3.number_input("Max Tariff (TRY/kWh)", min_value=0.0, value=0.0, step=0.5)
                sort_by = m4.selectbox(
                    "Sort By",
                    ["code", "power_kw", "cost_per_kwh", "next_maintenance_date"],
                )
                desc = m5.checkbox("Desc", value=False)

        offset = int(st.session_state.get("adm_ch_page", 0)) * 20
        page = charger_service.search_chargers(
            user,
            station_id=station_map.get(st_choice),
            connector_types=connectors or None,
            statuses=statuses or None,
            min_power_kw=min_kw if min_kw > 0 else None,
            max_price_per_kwh=max_price if max_price > 0 else None,
            search_text=keyword,
            sort_by=sort_by,
            descending=desc,
            limit=20,
            offset=offset,
            include_sql=True,
        )
        rows = page.rows
        render_styled_table(rows, empty_message="No matching chargers found.")
        render_pagination("adm_ch", page.total_count, page_size=20)
        render_sql_preview(page.rendered_sql, is_admin=True)

        if rows:
            st.divider()
            st.subheader("Update Charger Tariff & Specifications")
            by_label = {f"{r['code']} — {r['model']} ({r['cost_per_kwh']} TRY/kWh)": r for r in rows}
            picked_label = st.selectbox("Select Charger from Results", list(by_label.keys()))
            picked = by_label[picked_label]

            with st.form("edit_charger_form"):
                e1, e2, e3 = st.columns(3)
                new_model = e1.text_input("Model", value=picked["model"])
                conn_list = [c.value for c in ConnectorType]
                new_conn = e2.selectbox(
                    "Connector Type",
                    conn_list,
                    index=conn_list.index(picked["connector_type"]),
                )
                new_status = e3.selectbox(
                    "Operational Status",
                    [s.value for s in ChargerStatus],
                    index=[s.value for s in ChargerStatus].index(picked["status"]),
                )

                e4, e5, e6 = st.columns(3)
                new_kw = e4.number_input("Power (kW)", min_value=1.0, value=float(picked["power_kw"]), step=10.0)
                new_tariff = e5.number_input(
                    "Tariff (TRY / kWh)",
                    min_value=0.0,
                    value=float(picked["cost_per_kwh"]),
                    step=0.25,
                    format="%.4f",
                )
                new_interval = e6.number_input(
                    "Maintenance Interval (days)",
                    min_value=7,
                    value=int(picked["maintenance_interval_days"]),
                    step=15,
                )

                if st.form_submit_button("💾 Save Charger Changes", type="primary"):
                    try:
                        with st.spinner("Saving charger changes..."):
                            charger_service.update_charger_tariff_and_specs(
                                user,
                                int(picked["charger_id"]),
                                model=new_model,
                                connector_type=new_conn,
                                power_kw=new_kw,
                                cost_per_kwh=new_tariff,
                                maintenance_interval_days=new_interval,
                            )
                            if new_status != picked["status"]:
                                charger_service.set_charger_status(user, int(picked["charger_id"]), new_status)
                        flash_toast(f"Charger {picked['code']} updated.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

    with tab_add_charger:
        st.subheader("Register New Charging Unit")
        with st.form("create_charger_form"):
            a1, a2, a3 = st.columns(3)
            st_label = a1.selectbox("Station", list(station_map.keys()) or ["No stations"])
            code = a2.text_input("Charger Code", placeholder="ANK1-C05")
            model = a3.text_input("Hardware Model", placeholder="ABB Terra 180")

            a4, a5, a6 = st.columns(3)
            conn_type = a4.selectbox("Connector Type", [c.value for c in ConnectorType])
            power_kw = a5.number_input("Rated Power (kW)", min_value=3.7, value=180.0, step=10.0)
            tariff = a6.number_input("Tariff (TRY/kWh)", min_value=0.0, value=8.75, step=0.25)

            a7, a8 = st.columns(2)
            interval_days = a7.number_input("Maintenance Interval (days)", min_value=7, value=90)
            next_maint = a8.date_input("Next Scheduled Maintenance", value=date.today() + timedelta(days=90))

            if st.form_submit_button("➕ Create Charger", type="primary", disabled=not station_map):
                try:
                    with st.spinner("Creating charger..."):
                        cid = charger_service.create_charger(
                            user,
                            station_id=station_map[st_label],
                            code=code,
                            model=model,
                            connector_type=conn_type,
                            power_kw=power_kw,
                            cost_per_kwh=tariff,
                            maintenance_interval_days=int(interval_days),
                            last_maintenance_date=date.today(),
                            next_maintenance_date=next_maint,
                        )
                    flash_toast(f"Created charger #{cid} ({code.strip().upper()}).")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))

    with tab_stations:
        st.subheader("Charging Stations")
        render_styled_table(stations, empty_message="No stations found.")

        st.subheader("Create New Station")
        with st.form("create_station_form"):
            s1, s2, s3 = st.columns(3)
            st_name = s1.text_input("Station Name", placeholder="Bursa - Nilüfer Hub")
            st_city = s2.text_input("City", placeholder="Bursa")
            st_status = s3.selectbox("Status", [s.value for s in StationStatus])
            st_addr = st.text_input("Street Address")

            if st.form_submit_button("➕ Add Station", type="primary"):
                try:
                    with st.spinner("Creating station..."):
                        sid = station_service.create_station(
                            user,
                            name=st_name,
                            city=st_city,
                            address=st_addr,
                            status=st_status,
                        )
                    flash_toast(f"Station #{sid} ({st_name.strip()}) created.")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))

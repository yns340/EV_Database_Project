"""Admin & Staff Solar Panel and Battery Storage telemetry dashboard."""

import altair as alt
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import (
    flash_toast,
    render_battery_soc_bar,
    render_hero_banner,
    show_error_toast,
)
from app.components.tables import render_styled_table
from backend.models import Role
from backend.services import energy_service, station_service


def render() -> None:
    user = require_page_role(Role.ADMIN, Role.STAFF)

    render_hero_banner(
        "Solar Generation & Battery Storage",
        "Track on-site renewable solar generation, stationary battery charge levels, and log new telemetry readings.",
        badge="Green Energy",
    )

    stations = station_service.list_stations(user)
    station_map: dict[str, int | None] = {"All Stations": None}
    for s in stations:
        station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

    picked_st_label = st.selectbox("Filter by Station", list(station_map.keys()))
    picked_st_id = station_map[picked_st_label]

    assets = energy_service.list_station_energy_assets(user, station_id=picked_st_id)
    panels = assets["solar_panels"]
    batteries = assets["batteries"]
    solar_rows = energy_service.get_solar_series(user, station_id=picked_st_id)
    battery_rows = energy_service.get_battery_series(user, station_id=picked_st_id)

    total_sol_cap = sum(float(p["capacity_kw"]) for p in panels)
    total_sol_out = sum(float(p["current_output_kw"]) for p in panels)
    total_bat_cap = sum(float(b["capacity_kwh"]) for b in batteries)
    total_bat_chg = sum(float(b["current_charge_kwh"]) for b in batteries)
    soc_pct = (total_bat_chg / total_bat_cap * 100.0) if total_bat_cap > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Solar Capacity", f"{total_sol_cap:,.1f} kW")
    k2.metric("Current Solar Output", f"{total_sol_out:,.1f} kW")
    k3.metric("Battery Storage Capacity", f"{total_bat_cap:,.1f} kWh")
    k4.metric("Stored Energy (SoC)", f"{total_bat_chg:,.1f} kWh", f"{soc_pct:.1f}%")

    st.write("")
    tab_charts, tab_assets, tab_record = st.tabs(
        ["Telemetry Charts", "Installed Hardware", "Record New Reading"]
    )

    with tab_charts:
        st.subheader("Solar Power Output (`output_kw`)")
        if solar_rows:
            df_s = pd.DataFrame(solar_rows)
            df_s["output_kw"] = df_s["output_kw"].astype(float)
            df_s["recorded_at"] = pd.to_datetime(df_s["recorded_at"])
            sol_chart = (
                alt.Chart(df_s)
                .mark_line(strokeWidth=2.5)
                .encode(
                    x=alt.X("recorded_at:T", title="Timestamp"),
                    y=alt.Y("output_kw:Q", title="Output (kW)"),
                    color=alt.Color(
                        "panel_code:N",
                        title="Panel",
                        scale=alt.Scale(range=["#F97316", "#2563EB", "#16A34A", "#0EA5E9"]),
                    ),
                    tooltip=["station_name:N", "panel_code:N", "recorded_at:T", "output_kw:Q"],
                )
                .properties(height=280)
            )
            st.altair_chart(sol_chart, use_container_width=True)
        else:
            st.info("No solar telemetry rows found.")

        st.subheader("Battery Charge Level (`charge_level_kwh`)")
        if battery_rows:
            df_b = pd.DataFrame(battery_rows)
            df_b["charge_level_kwh"] = df_b["charge_level_kwh"].astype(float)
            df_b["recorded_at"] = pd.to_datetime(df_b["recorded_at"])
            bat_chart = (
                alt.Chart(df_b)
                .mark_line(strokeWidth=2.5)
                .encode(
                    x=alt.X("recorded_at:T", title="Timestamp"),
                    y=alt.Y("charge_level_kwh:Q", title="Stored Energy (kWh)"),
                    color=alt.Color(
                        "battery_code:N",
                        title="Battery",
                        scale=alt.Scale(range=["#16A34A", "#2563EB", "#F97316", "#0EA5E9"]),
                    ),
                    tooltip=["station_name:N", "battery_code:N", "recorded_at:T", "charge_level_kwh:Q", "status:N"],
                )
                .properties(height=280)
            )
            st.altair_chart(bat_chart, use_container_width=True)
        else:
            st.info("No battery telemetry rows found.")

    with tab_assets:
        sub_sol_hw, sub_bat_hw = st.tabs(["☀️ Solar Panels", "🔋 Battery Units"])
        with sub_sol_hw:
            render_styled_table(panels, empty_message="No solar panels installed.")
        with sub_bat_hw:
            if batteries:
                st.subheader("Live Battery State-of-Charge (SoC)")
                for b in batteries:
                    render_battery_soc_bar(
                        code=str(b["code"]),
                        station_name=str(b["station_name"]),
                        charge_kwh=float(b["current_charge_kwh"]),
                        capacity_kwh=float(b["capacity_kwh"]),
                        status=str(b["status"]),
                    )
                st.write("")
            render_styled_table(batteries, empty_message="No battery units installed.")

    with tab_record:
        sub_log_sol, sub_log_bat = st.tabs(["☀️ Log Solar Reading", "🔋 Log Battery Reading"])
        with sub_log_sol:
            p_map = {f"{p['code']} ({p['station_name']}, max {p['capacity_kw']} kW)": p for p in panels}
            with st.form("log_solar_form"):
                p_lbl = st.selectbox("Solar Panel", list(p_map.keys()) or ["None"])
                s1, s2 = st.columns(2)
                out_kw = s1.number_input("Current Output (kW)", min_value=0.0, value=25.0, step=2.5)
                kwh = s2.number_input("Interval Energy (kWh)", min_value=0.0, value=25.0, step=2.5)
                if st.form_submit_button("☀️ Record Solar Telemetry", type="primary", disabled=not p_map):
                    try:
                        with st.spinner("Saving solar reading..."):
                            energy_service.add_solar_reading(
                                user,
                                panel_id=int(p_map[p_lbl]["panel_id"]),
                                output_kw=out_kw,
                                energy_kwh=kwh,
                            )
                        flash_toast("Solar reading saved.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

        with sub_log_bat:
            b_map = {f"{b['code']} ({b['station_name']}, cap {b['capacity_kwh']} kWh)": b for b in batteries}
            with st.form("log_battery_form"):
                b_lbl = st.selectbox("Battery Unit", list(b_map.keys()) or ["None"])
                b1, b2 = st.columns(2)
                chg_kwh = b1.number_input("Charge Level (kWh)", min_value=0.0, value=120.0, step=10.0)
                b_st = b2.selectbox("Battery State", ["CHARGING", "DISCHARGING", "IDLE"])
                if st.form_submit_button("🔋 Record Battery Telemetry", type="primary", disabled=not b_map):
                    try:
                        with st.spinner("Saving battery reading..."):
                            energy_service.add_battery_reading(
                                user,
                                battery_id=int(b_map[b_lbl]["battery_id"]),
                                charge_level_kwh=chg_kwh,
                                status=b_st,
                            )
                        flash_toast("Battery reading saved.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

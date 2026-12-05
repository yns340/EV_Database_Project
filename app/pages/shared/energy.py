"""Admin & Staff Solar Panel and Battery Storage telemetry dashboard (Decision D-04)."""

import altair as alt
import pandas as pd
import streamlit as st

from app import demo_data
from app.auth_guard import require_page_role
from backend.models import Role
from backend.services import energy_service, station_service

user = require_page_role(Role.ADMIN, Role.STAFF)

st.title("☀️ Station Solar Generation & Battery Storage")
st.caption("Renewable energy assets (`solar_panels`, `battery_storage`) and time-series logs (`solar_production_logs`, `battery_logs`).")

stations = demo_data.DEMO_STATIONS if user.is_demo else station_service.list_stations(user)
station_map: dict[str, int | None] = {"All Stations": None}
for s in stations:
    station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

picked_st_label = st.selectbox("Station Filter", list(station_map.keys()))
picked_st_id = station_map[picked_st_label]

if user.is_demo:
    solar_rows, battery_rows = demo_data.demo_solar_and_battery_series()
    panels = [{"panel_id": 1, "code": "ANK1-SOL01", "station_name": "Ankara - Söğütözü Hub", "capacity_kw": 80.0, "current_output_kw": 34.5, "status": "ACTIVE"}]
    batteries = [{"battery_id": 1, "code": "ANK1-BAT01", "station_name": "Ankara - Söğütözü Hub", "capacity_kwh": 250.0, "current_charge_kwh": 170.0, "status": "DISCHARGING"}]
else:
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
            .mark_line()
            .encode(
                x=alt.X("recorded_at:T", title="Timestamp"),
                y=alt.Y("output_kw:Q", title="Output (kW)"),
                color=alt.Color("panel_code:N", title="Panel"),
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
            .mark_line()
            .encode(
                x=alt.X("recorded_at:T", title="Timestamp"),
                y=alt.Y("charge_level_kwh:Q", title="Stored Energy (kWh)"),
                color=alt.Color("battery_code:N", title="Battery"),
                tooltip=["station_name:N", "battery_code:N", "recorded_at:T", "charge_level_kwh:Q", "status:N"],
            )
            .properties(height=280)
        )
        st.altair_chart(bat_chart, use_container_width=True)
    else:
        st.info("No battery telemetry rows found.")

with tab_assets:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Solar Panels")
        st.dataframe(pd.DataFrame(panels), use_container_width=True, hide_index=True)
    with c2:
        st.subheader("Battery Units")
        st.dataframe(pd.DataFrame(batteries), use_container_width=True, hide_index=True)

with tab_record:
    c_sol, c_bat = st.columns(2)
    with c_sol:
        st.subheader("Log Solar Reading")
        p_map = {f"{p['code']} ({p['station_name']}, max {p['capacity_kw']} kW)": p for p in panels}
        with st.form("log_solar_form"):
            p_lbl = st.selectbox("Solar Panel", list(p_map.keys()) or ["None"])
            out_kw = st.number_input("Current Output (kW)", min_value=0.0, value=25.0, step=2.5)
            kwh = st.number_input("Interval Energy (kWh)", min_value=0.0, value=25.0, step=2.5)
            if st.form_submit_button("Record Solar Telemetry", disabled=user.is_demo or not p_map):
                try:
                    energy_service.add_solar_reading(
                        user,
                        panel_id=int(p_map[p_lbl]["panel_id"]),
                        output_kw=out_kw,
                        energy_kwh=kwh,
                    )
                    st.success("Solar reading saved.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with c_bat:
        st.subheader("Log Battery Reading")
        b_map = {f"{b['code']} ({b['station_name']}, cap {b['capacity_kwh']} kWh)": b for b in batteries}
        with st.form("log_battery_form"):
            b_lbl = st.selectbox("Battery Unit", list(b_map.keys()) or ["None"])
            chg_kwh = st.number_input("Charge Level (kWh)", min_value=0.0, value=120.0, step=10.0)
            b_st = st.selectbox("Battery State", ["CHARGING", "DISCHARGING", "IDLE"])
            if st.form_submit_button("Record Battery Telemetry", disabled=user.is_demo or not b_map):
                try:
                    energy_service.add_battery_reading(
                        user,
                        battery_id=int(b_map[b_lbl]["battery_id"]),
                        charge_level_kwh=chg_kwh,
                        status=b_st,
                    )
                    st.success("Battery reading saved.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

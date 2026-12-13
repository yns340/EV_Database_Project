"""Admin-only Revenue, Busiest Hours Heatmap, Top Customers, and Index EXPLAIN page."""

from datetime import date, datetime, time, timedelta, timezone
import altair as alt
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from backend.models import Role
from backend.queries import report_queries
from backend.services import payment_service, station_service

DAY_NAMES = {
    1: "1 · Mon",
    2: "2 · Tue",
    3: "3 · Wed",
    4: "4 · Thu",
    5: "5 · Fri",
    6: "6 · Sat",
    7: "7 · Sun",
}

user = require_page_role(Role.ADMIN)

st.title("📊 Revenue & Station Analytics")
st.caption(
    "Admin-only analytics powered by PostgreSQL views (`v_station_daily_revenue`, `v_station_monthly_revenue`, `v_station_hourly_load`, `v_monthly_customer_revenue`, `v_overdue_maintenance`)."
)

stations = station_service.list_stations(user)
station_options: dict[str, int | None] = {"All Stations": None}
for s in stations:
    station_options[f"{s['name']} ({s['city']})"] = int(s["station_id"])

today = date.today()
fc1, fc2, fc3 = st.columns([2, 1, 1])
selected_station_label = fc1.selectbox("Station Filter", list(station_options.keys()))
date_from = fc2.date_input("From Date", value=today - timedelta(days=30))
date_to = fc3.date_input("To Date", value=today)
selected_station_id = station_options[selected_station_label]

kpis = report_queries.get_admin_kpis(
    user,
    date_from=date_from,
    date_to=date_to,
    station_id=selected_station_id,
)
total_rev = float(kpis["total_revenue"])
total_kwh = float(kpis["total_kwh"])
ren_kwh = float(kpis["renewable_kwh"])
paid_cnt = kpis["paid_sessions"]

daily_rows = report_queries.get_daily_station_revenue(
    user,
    date_from=date_from,
    date_to=date_to,
    station_id=selected_station_id,
)
monthly_rows = report_queries.get_monthly_station_revenue(user, station_id=selected_station_id)
top_customers = report_queries.get_top_customers(user, limit=15)
hourly_rows = report_queries.get_busiest_hours(user, station_id=selected_station_id)
overdue_rows = report_queries.get_overdue_maintenance(user, station_id=selected_station_id)
outstanding_rows = payment_service.list_outstanding_sessions(user)

ren_pct = (ren_kwh / total_kwh * 100.0) if total_kwh > 0 else 0.0

k1, k2, k3, k4 = st.columns(4)
k1.metric("Paid Revenue", f"{total_rev:,.2f} TRY")
k2.metric("Energy Delivered", f"{total_kwh:,.1f} kWh", f"{ren_pct:.1f}% solar/battery")
k3.metric("Paid Sessions", f"{paid_cnt:,}")
k4.metric("Overdue Maint. / Unpaid", f"{len(overdue_rows)} / {len(outstanding_rows)}")

tab_rev, tab_hours, tab_cust, tab_alerts, tab_dict = st.tabs(
    [
        "Daily & Monthly Revenue",
        "Busiest Hours Heatmap",
        "Top Customers (View)",
        "Overdue & Unpaid Alerts",
        "Data Dictionary (Schema Objects)",
    ]
)

with tab_rev:
    st.subheader("Daily Station Revenue (`v_station_daily_revenue`)")
    if daily_rows:
        df_daily = pd.DataFrame(daily_rows)
        df_daily["total_revenue"] = df_daily["total_revenue"].astype(float)
        df_daily["total_kwh"] = df_daily["total_kwh"].astype(float)
        df_daily["revenue_date"] = pd.to_datetime(df_daily["revenue_date"])

        chart = (
            alt.Chart(df_daily)
            .mark_bar()
            .encode(
                x=alt.X("yearmonthdate(revenue_date):T", title="Date"),
                y=alt.Y("sum(total_revenue):Q", title="Revenue (TRY)"),
                color=alt.Color("station_name:N", title="Station"),
                tooltip=["station_name:N", "revenue_date:T", "session_count:Q", "total_kwh:Q", "total_revenue:Q"],
            )
            .properties(height=340)
        )
        st.altair_chart(chart, use_container_width=True)
        st.dataframe(df_daily, use_container_width=True, hide_index=True)
    else:
        st.info("No paid sessions in the selected date window.")

    if monthly_rows:
        st.subheader("Monthly Station Summary (`v_station_monthly_revenue`)")
        st.dataframe(pd.DataFrame(monthly_rows), use_container_width=True, hide_index=True)

with tab_hours:
    st.subheader("Station Peak Utilization by Day & Hour (`v_station_hourly_load`)")
    if hourly_rows:
        df_h = pd.DataFrame(hourly_rows)
        df_h["day_label"] = df_h["iso_day_of_week"].map(DAY_NAMES)
        df_h["session_count"] = df_h["session_count"].astype(int)
        df_h["total_kwh"] = df_h["total_kwh"].astype(float)

        heatmap = (
            alt.Chart(df_h)
            .mark_rect()
            .encode(
                x=alt.X("hour_of_day:O", title="Hour of Day (00–23 UTC)"),
                y=alt.Y("day_label:O", title="Day of Week", sort=list(DAY_NAMES.values())),
                color=alt.Color("session_count:Q", title="Sessions", scale=alt.Scale(scheme="inferno")),
                tooltip=["day_label:N", "hour_of_day:O", "session_count:Q", "avg_duration_minutes:Q", "total_kwh:Q"],
            )
            .properties(height=300)
        )
        st.altair_chart(heatmap, use_container_width=True)
    else:
        st.info("No session load data available yet.")

with tab_cust:
    st.subheader("Top Customers (`v_monthly_customer_revenue`)")
    if top_customers:
        st.dataframe(pd.DataFrame(top_customers), use_container_width=True, hide_index=True)
    else:
        st.info("No customer revenue records found.")

with tab_alerts:
    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("Overdue Maintenance (`v_overdue_maintenance`)")
        if overdue_rows:
            st.dataframe(pd.DataFrame(overdue_rows), use_container_width=True, hide_index=True)
        else:
            st.success("No overdue maintenance tasks.")
    with c_right:
        st.subheader("Unpaid Sessions (`v_customer_outstanding`)")
        if outstanding_rows:
            st.dataframe(pd.DataFrame(outstanding_rows), use_container_width=True, hide_index=True)
        else:
            st.success("All closed sessions are paid.")

with tab_dict:
    st.subheader("Database Schema Objects & Metadata (Data Dictionary)")
    st.caption(
        "Lists tables (with `COMMENT ON TABLE` descriptions), views, constraints, and B-Tree / function-based indexes."
    )
    dd = report_queries.get_data_dictionary(user)

    d_c1, d_c2 = st.columns([2, 1])
    with d_c1:
        st.markdown("**Tables & Comments**")
        st.dataframe(pd.DataFrame(dd["tables"]), use_container_width=True, hide_index=True)
    with d_c2:
        st.markdown("**Views**")
        st.dataframe(pd.DataFrame(dd["views"]), use_container_width=True, hide_index=True)

    st.markdown("**Indexes (`03_indexes.sql`)**")
    st.dataframe(pd.DataFrame(dd["indexes"]), use_container_width=True, hide_index=True)

    st.markdown("**Table Constraints (`PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `CHECK`)**")
    st.dataframe(pd.DataFrame(dd["constraints"]), use_container_width=True, hide_index=True)

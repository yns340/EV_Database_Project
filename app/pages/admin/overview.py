"""Admin-only Revenue, Busiest Hours Heatmap, Top Customers, and Data Dictionary page."""

from datetime import date, timedelta
import altair as alt
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import render_hero_banner
from app.components.tables import render_styled_table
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


def render() -> None:
    user = require_page_role(Role.ADMIN)

    render_hero_banner(
        "Revenue & Station Analytics",
        "Monitor paid station revenue, renewable energy share, peak demand hours, and database schema objects.",
        badge="Admin Analytics",
    )

    stations = station_service.list_stations(user)
    station_options: dict[str, int | None] = {"All Stations": None}
    for s in stations:
        station_options[f"{s['name']} ({s['city']})"] = int(s["station_id"])

    today = date.today()
    with st.form("admin_overview_filter"):
        fc1, fc2, fc3, fc4 = st.columns([2.2, 1.2, 1.2, 1.0], vertical_alignment="bottom")
        selected_station_label = fc1.selectbox("Station", list(station_options.keys()))
        date_from = fc2.date_input("From Date", value=today - timedelta(days=30))
        date_to = fc3.date_input("To Date", value=today)
        fc4.form_submit_button("🔍 Apply", type="primary", use_container_width=True)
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

    st.write("")
    tab_rev, tab_hours, tab_cust, tab_alerts, tab_dict = st.tabs(
        [
            "Daily & Monthly Revenue",
            "Busiest Hours Heatmap",
            "Top Customers",
            "Overdue & Unpaid Alerts",
            "Data Dictionary",
        ]
    )

    with tab_rev:
        sub_daily, sub_monthly = st.tabs(["📈 Daily Station Revenue", "📅 Monthly Station Summary"])
        with sub_daily:
            if daily_rows:
                df_daily = pd.DataFrame(daily_rows)
                df_daily["total_revenue"] = df_daily["total_revenue"].astype(float)
                df_daily["total_kwh"] = df_daily["total_kwh"].astype(float)
                df_daily["revenue_date"] = pd.to_datetime(df_daily["revenue_date"])

                chart = (
                    alt.Chart(df_daily)
                    .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                    .encode(
                        x=alt.X("yearmonthdate(revenue_date):T", title="Date"),
                        y=alt.Y("sum(total_revenue):Q", title="Revenue (TRY)"),
                        color=alt.Color(
                            "station_name:N",
                            title="Station",
                            scale=alt.Scale(range=["#2563EB", "#16A34A", "#F97316", "#0EA5E9"]),
                        ),
                        tooltip=["station_name:N", "revenue_date:T", "session_count:Q", "total_kwh:Q", "total_revenue:Q"],
                    )
                    .properties(height=320)
                )
                st.altair_chart(chart, use_container_width=True)
                render_styled_table(daily_rows)
            else:
                st.info("No paid sessions in the selected date window.")

        with sub_monthly:
            render_styled_table(monthly_rows, empty_message="No monthly revenue data yet.")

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
                    color=alt.Color("session_count:Q", title="Sessions", scale=alt.Scale(range=["#E0F2FE", "#22C55E", "#F97316"])),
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
            render_styled_table(top_customers)
        else:
            st.info("No customer revenue records found.")

    with tab_alerts:
        sub_ovd, sub_unpaid = st.tabs(["🛠️ Overdue Maintenance", "💳 Unpaid Sessions"])
        with sub_ovd:
            if overdue_rows:
                render_styled_table(overdue_rows)
            else:
                st.success("No overdue maintenance tasks.")
        with sub_unpaid:
            if outstanding_rows:
                render_styled_table(outstanding_rows)
            else:
                st.success("All closed sessions are paid.")

    with tab_dict:
        dd = report_queries.get_data_dictionary(user)
        sub_tbl, sub_vw, sub_idx, sub_con = st.tabs(
            ["📋 Tables & Comments", "👁️ Views", "⚡ Indexes", "🔒 Table Constraints"]
        )
        with sub_tbl:
            render_styled_table(dd["tables"])
        with sub_vw:
            render_styled_table(dd["views"])
        with sub_idx:
            render_styled_table(dd["indexes"])
        with sub_con:
            render_styled_table(dd["constraints"])

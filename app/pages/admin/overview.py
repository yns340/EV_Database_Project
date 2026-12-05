"""Admin-only Revenue & Analytics page."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import Role

user = require_page_role(Role.ADMIN)

st.title("📊 Revenue & Station Analytics")
st.caption("Admin-only reporting backed by PostgreSQL views (`v_station_daily_revenue`, `v_station_monthly_revenue`, `v_station_hourly_load`, `v_monthly_customer_revenue`).")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Monthly Revenue", "— TRY")
col2.metric("Energy Delivered", "— kWh")
col3.metric("Paid Sessions", "—")
col4.metric("Overdue Maintenance", "—")

st.info(
    "Next step (Sude — M2): wire `backend/queries/report_queries.py` for daily/monthly station revenue charts, busiest-hours heatmap, and top customers."
)

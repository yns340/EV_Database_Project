"""Admin & Staff Solar Panel and Battery Storage monitoring."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import Role

user = require_page_role(Role.ADMIN, Role.STAFF)

st.title("☀️ Solar Generation & Battery Storage")
st.caption("Station-level renewable generation (`solar_production_logs`) and storage state (`battery_logs`).")

st.info("Next step (M2/M3): connect `energy_service` time-series charts and reading entry form.")

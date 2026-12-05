"""Staff & Admin Maintenance Tasks & Overdue Inspection page."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import MaintenanceStatus, MaintenanceType, Role

user = require_page_role(Role.ADMIN, Role.STAFF)

st.title("🛠️ Charger Maintenance Tasks")
st.caption("Track scheduled and overdue maintenance (`v_overdue_maintenance`).")

with st.form("maintenance_filter_form"):
    c1, c2, c3 = st.columns(3)
    statuses = c1.multiselect("Task Status", [s.value for s in MaintenanceStatus])
    types = c2.multiselect("Task Type", [t.value for t in MaintenanceType])
    overdue_only = c3.checkbox("Show Overdue Tasks Only", value=True)
    st.form_submit_button("Filter Tasks")

st.info("Next step (M2): connect `maintenance_service` (`ADMIN` creates/assigns; `STAFF` updates assigned tasks).")

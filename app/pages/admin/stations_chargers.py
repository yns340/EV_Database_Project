"""Admin-only Stations & Chargers management with SQL search filters."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import ChargerStatus, ConnectorType, Role

user = require_page_role(Role.ADMIN)

st.title("🔌 Stations & Chargers Management")
st.caption("Admin-only CRUD and tariff (`cost_per_kwh`) management.")

with st.form("charger_search_form"):
    c1, c2, c3, c4 = st.columns(4)
    keyword = c1.text_input("Code / Model (`ILIKE`)")
    connectors = c2.multiselect("Connector Type", [c.value for c in ConnectorType])
    statuses = c3.multiselect("Status", [s.value for s in ChargerStatus])
    max_price = c4.number_input("Max Tariff (TRY/kWh)", min_value=0.0, value=0.0, step=0.5)
    st.form_submit_button("Apply SQL Filter")

st.info(
    "Next step (Berke + Sude — M1/M2): connect `station_service` and `charger_service.search_chargers()`."
)

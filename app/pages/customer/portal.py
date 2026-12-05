"""Customer self-service portal: Compatible Chargers, Vehicles, Reservations, Sessions, Wallet."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import ConnectorType, Role

user = require_page_role(Role.CUSTOMER)

st.title("🚗 Customer Charging Portal")
st.caption("Manage your vehicles, find compatible free chargers (`fn_available_chargers`), book reservations, and top up your wallet.")

tab_find, tab_vehicles, tab_reservations, tab_wallet = st.tabs(
    ["Find Compatible Charger", "My Vehicles", "My Reservations & Sessions", "Wallet & Invoices"]
)

with tab_find:
    with st.form("find_charger_form"):
        c1, c2, c3 = st.columns(3)
        connector = c1.selectbox("Connector Type", [c.value for c in ConnectorType])
        min_power = c2.number_input("Min Power (kW)", min_value=0.0, value=50.0, step=25.0)
        max_price = c3.number_input("Max Price (TRY/kWh)", min_value=0.0, value=15.0, step=0.5)
        st.form_submit_button("Search Available Chargers")

with tab_vehicles:
    st.info("Your registered EVs will appear here (`vehicle_service`).")

with tab_reservations:
    st.info("Your reservations (protected against overlaps with PostgreSQL `EXCLUDE USING gist`) and charging history.")

with tab_wallet:
    st.info("Top up balance and view `balance_transactions` & auto-generated `invoices`.")

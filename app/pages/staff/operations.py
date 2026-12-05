"""Staff & Admin operational console: Charger Status Board, Sessions, and Reservations."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import PaymentStatus, Role

user = require_page_role(Role.ADMIN, Role.STAFF)

st.title("⚡ Station Operations & Sessions")
st.caption(
    "Live charger status board (`v_charger_status_board`), start/finish charging sessions, and SQL-filtered session history."
)

with st.form("ops_session_filter"):
    c1, c2, c3 = st.columns(3)
    customer_q = c1.text_input("Customer Name / Email / Plate (`ILIKE`)")
    pay_statuses = c2.multiselect("Payment Status", [p.value for p in PaymentStatus])
    min_kwh = c3.number_input("Min Energy (kWh)", min_value=0.0, value=0.0, step=5.0)
    st.form_submit_button("Filter Sessions")

st.info(
    "Note: `STAFF` can update charger operational status and manage sessions, but cannot alter `cost_per_kwh` tariffs (enforced in UI, service layer, and PostgreSQL `GRANT`)."
)

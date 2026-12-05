"""Admin-only User & Role management."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import Role

user = require_page_role(Role.ADMIN)

st.title("🛡️ Users & Role-Based Access Control")
st.caption("Create `STAFF` / `ADMIN` accounts, assign stations, and activate/deactivate users.")

with st.form("user_search_form"):
    c1, c2, c3 = st.columns(3)
    text_q = c1.text_input("Name or Email (`ILIKE`)")
    role_filter = c2.selectbox("Role", ["ALL", Role.ADMIN.value, Role.STAFF.value, Role.CUSTOMER.value])
    active_filter = c3.selectbox("Account Status", ["ALL", "ACTIVE", "DEACTIVATED"])
    st.form_submit_button("Search Users")

st.info("Next step (Berke + Sude — M2): connect `user_service.search_users()` and staff creation form.")

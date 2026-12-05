"""Shared account settings page for all authenticated roles."""

import streamlit as st

from app.auth_guard import require_page_role
from backend.models import Role
from backend.security import AuthenticationError
from backend.services import auth_service

user = require_page_role(Role.ADMIN, Role.STAFF, Role.CUSTOMER)

st.title("👤 My Account")
st.write(f"**Name:** {user.full_name}")
st.write(f"**Email:** `{user.email}`")
st.write(f"**Role:** `{user.role.value}`")

st.subheader("Change Password")
with st.form("change_pw_form"):
    current_pw = st.text_input("Current Password", type="password")
    new_pw = st.text_input("New Password (min 8 characters)", type="password")
    submitted = st.form_submit_button("Update Password")

if submitted:
    if user.is_demo:
        st.warning("Password changes are disabled in Demo Stub mode.")
    else:
        try:
            auth_service.change_password(user, current_pw, new_pw)
            st.success("Password updated.")
        except (AuthenticationError, ValueError, Exception) as exc:
            st.error(str(exc))

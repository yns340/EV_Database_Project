"""Shared account settings page for all authenticated roles."""

import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import render_hero_banner, show_error_toast
from backend.models import Role
from backend.security import AuthenticationError
from backend.services import auth_service


def render() -> None:
    user = require_page_role(Role.ADMIN, Role.STAFF, Role.CUSTOMER)

    render_hero_banner(
        "My Account",
        f"Signed in as {user.full_name} ({user.email}) · Role: {user.role.value}",
        badge="Profile & Security",
    )

    _, mid, _ = st.columns([1, 1.8, 1])
    with mid:
        st.subheader("Change Password")
        with st.form("change_pw_form"):
            current_pw = st.text_input("Current Password", type="password")
            new_pw = st.text_input("New Password (min 8 characters)", type="password")
            submitted = st.form_submit_button("🔒 Update Password", type="primary", use_container_width=True)

        if submitted:
            try:
                with st.spinner("Updating password..."):
                    auth_service.change_password(user, current_pw, new_pw)
                st.success("Password updated.")
                st.toast("Password updated successfully!", icon="✅")
            except (AuthenticationError, ValueError, Exception) as exc:
                show_error_toast(str(exc))

"""Top navigation header bar with dropdown panels, customer tabs, wallet badge, and profile menu."""

import streamlit as st

from app.auth_guard import logout_user
from app.components.feedback import flash_toast, get_brand_logo_html
from backend.models import CurrentUser, Role
from backend.queries import report_queries

ACTIVE_PAGE_KEY = "_active_page"
CUSTOMER_TAB_KEY = "_customer_tab"

CUSTOMER_TABS: list[tuple[str, str]] = [
    ("find", "🔍 Find Compatible Charger & Book"),
    ("vehicles", "🚗 My Vehicles"),
    ("activity", "📅 Reservations & Sessions"),
    ("wallet", "💳 Wallet & Invoices"),
]

ADMIN_GROUPS: dict[str, list[tuple[str, str]]] = {
    "📊 Administration": [
        ("admin_overview", "📊 Revenue & Reports"),
        ("admin_stations", "🔌 Stations & Chargers"),
        ("admin_users", "🛡️ Users & Roles"),
    ],
    "⚡ Operations": [
        ("staff_operations", "⚡ Sessions & Status Board"),
        ("staff_maintenance", "🛠️ Maintenance Tasks"),
        ("shared_energy", "☀️ Solar & Battery Energy"),
    ],
}

STAFF_GROUPS: dict[str, list[tuple[str, str]]] = {
    "⚡ Station Operations": [
        ("staff_operations", "⚡ Sessions & Status Board"),
        ("staff_maintenance", "🛠️ Maintenance Tasks"),
        ("shared_energy", "☀️ Solar & Battery Energy"),
    ],
}


def default_page_for_role(role: Role) -> str:
    if role == Role.ADMIN:
        return "admin_overview"
    if role == Role.STAFF:
        return "staff_operations"
    return "customer_portal"


def get_active_page(role: Role) -> str:
    allowed: set[str] = {"shared_account"}
    if role == Role.ADMIN:
        allowed.update(
            {
                "admin_overview",
                "admin_stations",
                "admin_users",
                "staff_operations",
                "staff_maintenance",
                "shared_energy",
            }
        )
    elif role == Role.STAFF:
        allowed.update({"staff_operations", "staff_maintenance", "shared_energy"})
    else:
        allowed.add("customer_portal")

    current = st.session_state.get(ACTIVE_PAGE_KEY)
    if current not in allowed:
        current = default_page_for_role(role)
        st.session_state[ACTIVE_PAGE_KEY] = current
    return current


def set_active_page(page_key: str) -> None:
    st.session_state[ACTIVE_PAGE_KEY] = page_key


def get_customer_tab() -> str:
    valid = {k for k, _ in CUSTOMER_TABS}
    tab = st.session_state.get(CUSTOMER_TAB_KEY, "find")
    if tab not in valid:
        tab = "find"
        st.session_state[CUSTOMER_TAB_KEY] = tab
    return tab


def _render_profile_popover(user: CurrentUser) -> None:
    first_name = user.full_name.split()[0] if user.full_name.strip() else "Profile"
    with st.popover(f"👤 {first_name}", use_container_width=True):
        st.markdown(f"**{user.full_name}**")
        st.caption(f"{user.email}")
        st.caption(f"Role: `{user.role.value}`")
        st.divider()
        if st.button("⚙️ My Account", key="hdr_account_btn", use_container_width=True):
            set_active_page("shared_account")
            st.rerun()
        if st.button("🚪 Sign Out", key="hdr_signout_btn", use_container_width=True):
            logout_user()
            st.session_state.pop(ACTIVE_PAGE_KEY, None)
            st.session_state.pop(CUSTOMER_TAB_KEY, None)
            flash_toast("Signed out successfully.", kind="info")
            st.rerun()


def render_top_header(user: CurrentUser) -> None:
    """Render full-width top header with left-aligned menus and right-aligned wallet + profile."""
    active_page = get_active_page(user.role)

    st.markdown('<div class="ev-header-row">', unsafe_allow_html=True)

    if user.role == Role.CUSTOMER:
        # Left-aligned Brand + 4 full-text Customer tabs | Right-aligned Wallet pill + Profile
        cols = st.columns([1.35, 2.55, 1.4, 2.2, 1.75, 0.35, 1.4, 1.1], gap="small")
        cols[0].markdown(get_brand_logo_html(), unsafe_allow_html=True)

        active_tab = get_customer_tab()
        for idx, (tab_key, tab_label) in enumerate(CUSTOMER_TABS, start=1):
            is_selected = (active_page == "customer_portal") and (active_tab == tab_key)
            if cols[idx].button(
                tab_label,
                key=f"hdr_cust_{tab_key}",
                type="primary" if is_selected else "secondary",
                use_container_width=True,
            ):
                set_active_page("customer_portal")
                st.session_state[CUSTOMER_TAB_KEY] = tab_key
                st.rerun()

        try:
            live_bal = report_queries.get_customer_wallet_balance(user)
        except Exception:
            live_bal = user.balance
        bal_str = f"{live_bal:,.2f} TRY" if live_bal is not None else "0.00 TRY"
        cols[6].markdown(f'<div class="ev-wallet-pill">💳 {bal_str}</div>', unsafe_allow_html=True)

        with cols[7]:
            _render_profile_popover(user)

    elif user.role == Role.ADMIN:
        cols = st.columns([1.6, 1.9, 1.9, 5.2, 1.3], gap="small")
        cols[0].markdown(get_brand_logo_html(), unsafe_allow_html=True)

        for idx, (group_label, items) in enumerate(ADMIN_GROUPS.items(), start=1):
            with cols[idx]:
                with st.popover(group_label, use_container_width=True):
                    for page_key, label in items:
                        if st.button(
                            label,
                            key=f"hdr_nav_{page_key}",
                            type="primary" if active_page == page_key else "secondary",
                            use_container_width=True,
                        ):
                            set_active_page(page_key)
                            st.rerun()

        with cols[4]:
            _render_profile_popover(user)

    else:
        cols = st.columns([1.6, 2.3, 6.8, 1.3], gap="small")
        cols[0].markdown(get_brand_logo_html(), unsafe_allow_html=True)

        with cols[1]:
            for group_label, items in STAFF_GROUPS.items():
                with st.popover(group_label, use_container_width=True):
                    for page_key, label in items:
                        if st.button(
                            label,
                            key=f"hdr_nav_{page_key}",
                            type="primary" if active_page == page_key else "secondary",
                            use_container_width=True,
                        ):
                            set_active_page(page_key)
                            st.rerun()

        with cols[3]:
            _render_profile_popover(user)

    st.markdown('</div><hr class="ev-header-divider">', unsafe_allow_html=True)

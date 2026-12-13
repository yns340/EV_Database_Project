"""Staff & Admin Operations Console: Status Board, Start/Finish Sessions, Reservations, Customer Desk."""

from datetime import date, datetime, time, timedelta, timezone
import pandas as pd
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import flash_toast, render_hero_banner, show_error_toast
from app.components.filters import render_pagination, render_sql_preview
from app.components.tables import render_styled_table
from backend.models import (
    ChargerStatus,
    PaymentStatus,
    ReservationStatus,
    Role,
)
from backend.services import (
    charger_service,
    payment_service,
    reservation_service,
    session_service,
    station_service,
    vehicle_service,
)


def render() -> None:
    user = require_page_role(Role.ADMIN, Role.STAFF)
    is_admin = user.role == Role.ADMIN

    render_hero_banner(
        "Station Operations & Sessions Console",
        "Monitor live charger availability, start/finish charging sessions, and assist customers at the desk.",
        badge="Live Operations",
    )

    stations = station_service.list_stations(user)
    station_map: dict[str, int | None] = {"All Stations": None}
    for s in stations:
        station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

    tab_board, tab_live_session, tab_sessions_sql, tab_res, tab_cust = st.tabs(
        [
            "Charger Status Board",
            "Start / Finish Session",
            "Sessions Search",
            "Reservations",
            "Customer Wallet Desk",
        ]
    )

    with tab_board:
        st_pick = st.selectbox("Filter Board by Station", list(station_map.keys()), key="board_st")
        board_rows = charger_service.get_status_board(user, station_id=station_map[st_pick])

        counts = {s.value: 0 for s in ChargerStatus}
        for r in board_rows:
            counts[r["status"]] = counts.get(r["status"], 0) + 1

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Available", counts["AVAILABLE"])
        m2.metric("Occupied", counts["OCCUPIED"])
        m3.metric("Maintenance", counts["MAINTENANCE"])
        m4.metric("Out of Service", counts["OUT_OF_SERVICE"])

        st.write("")
        render_styled_table(board_rows, empty_message="No chargers found.")

        if board_rows:
            st.subheader("Update Charger Operational Status")
            st.caption("Both `ADMIN` and `STAFF` can update operational status; tariff edits are `ADMIN`-only.")
            ch_choices = {
                f"{r['charger_code']} — {r['station_name']} [{r['status']}]": int(r["charger_id"])
                for r in board_rows
            }
            with st.form("ops_status_form"):
                c1, c2, c3 = st.columns([2.2, 1.4, 1.0], vertical_alignment="bottom")
                ch_lbl = c1.selectbox("Charger", list(ch_choices.keys()))
                new_st = c2.selectbox("New Status", [s.value for s in ChargerStatus])
                if c3.form_submit_button("Update", type="primary", use_container_width=True):
                    try:
                        with st.spinner("Updating charger status..."):
                            charger_service.set_charger_status(user, ch_choices[ch_lbl], new_st)
                        flash_toast(f"Charger status updated to {new_st}.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

    with tab_live_session:
        col_start, col_finish = st.columns(2, gap="large")

        with col_start:
            st.subheader("Start New Charging Session")
            vehicles = vehicle_service.list_vehicles(user)
            avail_board = [
                r
                for r in charger_service.get_status_board(user)
                if r["status"] == ChargerStatus.AVAILABLE.value
            ]
            veh_map = {
                f"{v['license_plate']} · {v['model']} ({v['connector_type']}) — {v['owner_name']}": int(v["vehicle_id"])
                for v in vehicles
            }
            ch_map = {
                f"{r['charger_code']} · {r['station_name']} ({r['connector_type']}, {r['power_kw']} kW)": int(r["charger_id"])
                for r in avail_board
            }
            with st.form("ops_start_session_form"):
                v_pick = st.selectbox("Customer Vehicle", list(veh_map.keys()) or ["No vehicles"])
                c_pick = st.selectbox("Available Charger", list(ch_map.keys()) or ["No available chargers"])
                res_id_in = st.number_input("Reservation ID (0 = walk-in)", min_value=0, value=0, step=1)
                if st.form_submit_button(
                    "⚡ Start Session",
                    type="primary",
                    use_container_width=True,
                    disabled=not veh_map or not ch_map,
                ):
                    try:
                        with st.spinner("Starting charging session..."):
                            sid = session_service.start_session(
                                user,
                                vehicle_id=veh_map[v_pick],
                                charger_id=ch_map[c_pick],
                                reservation_id=int(res_id_in) if res_id_in > 0 else None,
                            )
                        flash_toast(f"Started session #{sid} (charger marked OCCUPIED).")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

        with col_finish:
            st.subheader("Finish & Pay Active Session")
            active_page = session_service.search_sessions(user, only_active=True, limit=50)
            act_map = {
                f"Session #{r['session_id']} · {r['license_plate']} on {r['charger_code']} ({r['customer_name']})": int(r["session_id"])
                for r in active_page.rows
            }
            with st.form("ops_finish_session_form"):
                s_pick = st.selectbox("Active Session", list(act_map.keys()) or ["No open sessions"])
                k1, k2 = st.columns(2)
                kwh_used = k1.number_input("Delivered Energy (kWh)", min_value=0.1, value=32.5, step=2.5)
                ren_kwh = k2.number_input("Solar / Battery Share (kWh)", min_value=0.0, value=8.0, step=1.0)
                if st.form_submit_button(
                    "💳 Finish & Charge Wallet",
                    type="primary",
                    use_container_width=True,
                    disabled=not act_map,
                ):
                    try:
                        with st.spinner("Closing session, generating invoice, and charging wallet..."):
                            paid = payment_service.finish_and_pay_session(
                                user,
                                act_map[s_pick],
                                energy_kwh=kwh_used,
                                solar_battery_kwh=ren_kwh,
                            )
                        if paid:
                            flash_toast("Session closed, invoice generated, and wallet charged (PAID).")
                        else:
                            flash_toast(
                                "Session closed and invoice generated, but wallet balance was insufficient (FAILED).",
                                kind="warning",
                            )
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

    with tab_sessions_sql:
        with st.form("ops_sessions_filter"):
            f1, f2, f3, f4, f5 = st.columns([2.0, 1.7, 1.1, 1.1, 1.0], vertical_alignment="bottom")
            cust_q = f1.text_input("Customer / Email / Plate", placeholder="Search customer or plate...")
            st_f = f2.selectbox("Station", list(station_map.keys()), key="sess_st")
            d_from = f3.date_input("From Date", value=date.today() - timedelta(days=30))
            d_to = f4.date_input("Until Date", value=date.today())
            if f5.form_submit_button("🔍 Search", type="primary", use_container_width=True):
                st.session_state["ops_sess_page"] = 0

            with st.expander("⚙️ More Filters (Payment Status, Cost, Energy & Sort)", expanded=False):
                m1, m2, m3, m4 = st.columns([1.8, 1.1, 1.1, 1.3])
                pay_st = m1.multiselect("Payment Status", [p.value for p in PaymentStatus])
                min_cost = m2.number_input("Min Cost (TRY)", min_value=0.0, value=0.0, step=25.0)
                min_kwh = m3.number_input("Min Energy (kWh)", min_value=0.0, value=0.0, step=5.0)
                sort_col = m4.selectbox("Sort By", ["start_time", "total_cost", "energy_kwh", "duration_minutes"])

        offset = int(st.session_state.get("ops_sess_page", 0)) * 25
        dt_from = datetime.combine(d_from, time.min, tzinfo=timezone.utc)
        dt_to = datetime.combine(d_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        page = session_service.search_sessions(
            user,
            date_from=dt_from,
            date_to=dt_to,
            station_id=station_map[st_f],
            customer_text=cust_q,
            payment_statuses=pay_st or None,
            min_cost=min_cost if min_cost > 0 else None,
            min_kwh=min_kwh if min_kwh > 0 else None,
            sort_by=sort_col,
            limit=25,
            offset=offset,
            include_sql=is_admin,
        )
        render_styled_table(page.rows, empty_message="No sessions match your filters.")
        render_pagination("ops_sess", page.total_count, page_size=25)
        render_sql_preview(page.rendered_sql, is_admin=is_admin)

    with tab_res:
        with st.form("ops_res_filter"):
            r1, r2, r3 = st.columns([2.2, 2.2, 1.0], vertical_alignment="bottom")
            rq = r1.text_input("Customer / Plate", placeholder="Search reservation...")
            rst = r2.multiselect(
                "Status",
                [s.value for s in ReservationStatus],
                default=[ReservationStatus.CONFIRMED.value],
            )
            if r3.form_submit_button("🔍 Filter", type="primary", use_container_width=True):
                st.session_state["ops_res_page"] = 0

        r_off = int(st.session_state.get("ops_res_page", 0)) * 15
        r_page = reservation_service.search_reservations(
            user,
            statuses=rst or None,
            customer_text=rq,
            limit=15,
            offset=r_off,
        )
        render_styled_table(r_page.rows, empty_message="No reservations found.")
        render_pagination("ops_res", r_page.total_count, page_size=15)

    with tab_cust:
        with st.form("ops_cust_search"):
            c1, c2, c3 = st.columns([2.6, 1.8, 1.0], vertical_alignment="bottom")
            cq = c1.text_input("Name / Email / Phone", placeholder="Find customer...")
            failed_only = c2.checkbox("Only customers with unpaid (`FAILED`) sessions")
            c3.form_submit_button("🔍 Search", type="primary", use_container_width=True)

        c_page = vehicle_service.search_customers(
            user,
            search_text=cq,
            only_with_failed_payments=failed_only,
            limit=20,
        )
        render_styled_table(c_page.rows, empty_message="No customers found.")

        if c_page.rows:
            st.subheader("Cash-Desk Top-Up")
            cust_choices = {
                f"#{r['customer_id']} · {r['full_name']} ({r['balance']} TRY)": int(r["customer_id"])
                for r in c_page.rows
            }
            with st.form("desk_topup_form"):
                t1, t2, t3 = st.columns([2.4, 1.2, 1.0], vertical_alignment="bottom")
                picked_c = t1.selectbox("Customer", list(cust_choices.keys()))
                amt = t2.number_input("Amount (TRY)", min_value=10.0, value=250.0, step=50.0)
                if t3.form_submit_button("💳 Top Up", type="primary", use_container_width=True):
                    try:
                        with st.spinner("Updating customer wallet..."):
                            payment_service.top_up_balance(
                                user,
                                customer_id=cust_choices[picked_c],
                                amount=amt,
                                note="Station desk top-up",
                            )
                        flash_toast(f"Added {amt:.2f} TRY to customer wallet.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

        unpaid = payment_service.list_outstanding_sessions(user)
        if unpaid:
            st.divider()
            st.subheader("Settle Failed Session Payment")
            unpaid_map = {
                f"Session #{u['session_id']} · {u['full_name']} — {u['total_cost']} TRY (wallet: {u['current_balance']} TRY)": int(u["session_id"])
                for u in unpaid
            }
            u1, u2 = st.columns([3.0, 1.0], vertical_alignment="bottom")
            picked_unpaid = u1.selectbox("Unpaid Session", list(unpaid_map.keys()))
            if u2.button("Retry Pay", type="primary", use_container_width=True):
                try:
                    with st.spinner("Retrying wallet payment..."):
                        paid = payment_service.pay_session(user, unpaid_map[picked_unpaid])
                    if paid:
                        flash_toast("Session payment completed (PAID)!")
                    else:
                        flash_toast("Customer balance is still insufficient.", kind="warning")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))

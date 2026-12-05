"""Staff & Admin Operations Console: Status Board, Start/Finish Sessions, Reservations, Customer Desk."""

from datetime import date, datetime, time, timedelta, timezone
import pandas as pd
import streamlit as st

from app import demo_data
from app.auth_guard import require_page_role
from app.components.filters import render_pagination, render_sql_preview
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

user = require_page_role(Role.ADMIN, Role.STAFF)
is_admin = user.role == Role.ADMIN

st.title("⚡ Station Operations & Sessions Console")
st.caption(
    "Live charger status board, two-step session closing & wallet payment, reservations, and SQL-filtered customer desk."
)

stations = demo_data.DEMO_STATIONS if user.is_demo else station_service.list_stations(user)
station_map: dict[str, int | None] = {"All Stations": None}
for s in stations:
    station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

tab_board, tab_live_session, tab_sessions_sql, tab_desk = st.tabs(
    [
        "Charger Status Board",
        "Start / Finish Session",
        "Sessions Search (SQL)",
        "Reservations & Customer Desk",
    ]
)

with tab_board:
    st_pick = st.selectbox("Filter Board by Station", list(station_map.keys()), key="board_st")
    board_rows = (
        demo_data.DEMO_CHARGERS
        if user.is_demo
        else charger_service.get_status_board(user, station_id=station_map[st_pick])
    )

    counts = {s.value: 0 for s in ChargerStatus}
    for r in board_rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Available", counts["AVAILABLE"])
    m2.metric("Occupied", counts["OCCUPIED"])
    m3.metric("Maintenance", counts["MAINTENANCE"])
    m4.metric("Out of Service", counts["OUT_OF_SERVICE"])

    st.dataframe(pd.DataFrame(board_rows), use_container_width=True, hide_index=True)

    if board_rows and not user.is_demo:
        st.subheader("Update Charger Operational Status")
        st.caption("Both `ADMIN` and `STAFF` can toggle operational status; tariff edits remain `ADMIN`-only.")
        ch_choices = {
            f"{r.get('charger_code', r.get('code'))} — {r['station_name']} [{r['status']}]": int(r["charger_id"])
            for r in board_rows
        }
        with st.form("ops_status_form"):
            c1, c2 = st.columns(2)
            ch_lbl = c1.selectbox("Charger", list(ch_choices.keys()))
            new_st = c2.selectbox("New Status", [s.value for s in ChargerStatus])
            if st.form_submit_button("Update Status"):
                try:
                    charger_service.set_charger_status(user, ch_choices[ch_lbl], new_st)
                    st.success("Charger status updated.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

with tab_live_session:
    col_start, col_finish = st.columns(2)

    with col_start:
        st.subheader("Start New Charging Session")
        if user.is_demo:
            st.info("Connect PostgreSQL to start live sessions.")
        else:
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
                    "Start Session",
                    type="primary",
                    disabled=not veh_map or not ch_map,
                ):
                    try:
                        sid = session_service.start_session(
                            user,
                            vehicle_id=veh_map[v_pick],
                            charger_id=ch_map[c_pick],
                            reservation_id=int(res_id_in) if res_id_in > 0 else None,
                        )
                        st.success(f"Started session #{sid} (charger marked OCCUPIED via trigger).")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with col_finish:
        st.subheader("Finish & Pay Active Session (2-Step Flow)")
        if user.is_demo:
            st.info("Connect PostgreSQL to finish active sessions.")
        else:
            active_page = session_service.search_sessions(user, only_active=True, limit=50)
            act_map = {
                f"Session #{r['session_id']} · {r['license_plate']} on {r['charger_code']} ({r['customer_name']})": int(r["session_id"])
                for r in active_page.rows
            }
            with st.form("ops_finish_session_form"):
                s_pick = st.selectbox("Active Session", list(act_map.keys()) or ["No open sessions"])
                kwh_used = st.number_input("Delivered Energy (kWh)", min_value=0.1, value=32.5, step=2.5)
                ren_kwh = st.number_input("Solar / Battery Share (kWh)", min_value=0.0, value=8.0, step=1.0)
                if st.form_submit_button(
                    "Finish Session & Charge Wallet",
                    type="primary",
                    disabled=not act_map,
                ):
                    try:
                        paid = payment_service.finish_and_pay_session(
                            user,
                            act_map[s_pick],
                            energy_kwh=kwh_used,
                            solar_battery_kwh=ren_kwh,
                        )
                        if paid:
                            st.success("Session closed, invoice generated by trigger, and wallet charged (`PAID`).")
                        else:
                            st.warning(
                                "Session closed and invoice generated, but wallet balance was insufficient (`payment_status = FAILED`). Top up the customer wallet to settle."
                            )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

with tab_sessions_sql:
    with st.form("ops_sessions_filter"):
        f1, f2, f3, f4 = st.columns(4)
        d_from = f1.date_input("Start From", value=date.today() - timedelta(days=30))
        d_to = f2.date_input("Start Until", value=date.today())
        st_f = f3.selectbox("Station", list(station_map.keys()), key="sess_st")
        cust_q = f4.text_input("Customer / Email / Plate (`ILIKE`)")

        f5, f6, f7, f8 = st.columns(4)
        pay_st = f5.multiselect("Payment Status", [p.value for p in PaymentStatus])
        min_cost = f6.number_input("Min Cost (TRY)", min_value=0.0, value=0.0, step=25.0)
        min_kwh = f7.number_input("Min Energy (kWh)", min_value=0.0, value=0.0, step=5.0)
        sort_col = f8.selectbox("Sort By", ["start_time", "total_cost", "energy_kwh", "duration_minutes"])
        if st.form_submit_button("Search Sessions (SQL)", type="primary"):
            st.session_state["ops_sess_page"] = 0

    if user.is_demo:
        st.info("Demo Stub Mode — connect PostgreSQL to execute dynamic session search.")
    else:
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
        st.dataframe(pd.DataFrame(page.rows), use_container_width=True, hide_index=True)
        render_pagination("ops_sess", page.total_count, page_size=25)
        render_sql_preview(page.rendered_sql, is_admin=is_admin)

with tab_desk:
    c_res, c_cust = st.columns(2)

    with c_res:
        st.subheader("Reservations (SQL Search)")
        with st.form("ops_res_filter"):
            rq = st.text_input("Customer / Plate (`ILIKE`)")
            rst = st.multiselect(
                "Status",
                [s.value for s in ReservationStatus],
                default=[ReservationStatus.CONFIRMED.value],
            )
            if st.form_submit_button("Filter Reservations"):
                st.session_state["ops_res_page"] = 0

        if not user.is_demo:
            r_off = int(st.session_state.get("ops_res_page", 0)) * 15
            r_page = reservation_service.search_reservations(
                user,
                statuses=rst or None,
                customer_text=rq,
                limit=15,
                offset=r_off,
            )
            st.dataframe(pd.DataFrame(r_page.rows), use_container_width=True, hide_index=True)
            render_pagination("ops_res", r_page.total_count, page_size=15)

    with c_cust:
        st.subheader("Customer Wallet Desk & Failed Payments")
        with st.form("ops_cust_search"):
            cq = st.text_input("Name / Email / Phone (`ILIKE`)")
            failed_only = st.checkbox("Only customers with unpaid (`FAILED`) sessions")
            st.form_submit_button("Search Customers")

        if not user.is_demo:
            c_page = vehicle_service.search_customers(
                user,
                search_text=cq,
                only_with_failed_payments=failed_only,
                limit=20,
            )
            st.dataframe(pd.DataFrame(c_page.rows), use_container_width=True, hide_index=True)

            if c_page.rows:
                cust_choices = {
                    f"#{r['customer_id']} · {r['full_name']} ({r['balance']} TRY)": int(r["customer_id"])
                    for r in c_page.rows
                }
                with st.form("desk_topup_form"):
                    picked_c = st.selectbox("Customer for Cash-Desk Top-Up", list(cust_choices.keys()))
                    amt = st.number_input("Top-Up Amount (TRY)", min_value=10.0, value=250.0, step=50.0)
                    if st.form_submit_button("Top Up Customer Wallet"):
                        try:
                            payment_service.top_up_balance(
                                user,
                                customer_id=cust_choices[picked_c],
                                amount=amt,
                                note="Station desk top-up",
                            )
                            st.success("Wallet topped up.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

            unpaid = payment_service.list_outstanding_sessions(user)
            if unpaid:
                st.markdown("**Settle Failed Session Payment**")
                unpaid_map = {
                    f"Session #{u['session_id']} · {u['full_name']} — {u['total_cost']} TRY (wallet: {u['current_balance']} TRY)": int(u["session_id"])
                    for u in unpaid
                }
                picked_unpaid = st.selectbox("Unpaid Session", list(unpaid_map.keys()))
                if st.button("Retry Payment Now"):
                    try:
                        if payment_service.pay_session(user, unpaid_map[picked_unpaid]):
                            st.success("Session paid!")
                        else:
                            st.warning("Customer balance is still insufficient.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

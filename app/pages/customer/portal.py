"""Customer self-service portal: Compatible Chargers, Vehicles, Reservations, Sessions, Wallet."""

from datetime import date, datetime, time, timedelta, timezone
import pandas as pd
import streamlit as st

from app import demo_data
from app.auth_guard import require_page_role
from app.components.filters import render_pagination
from backend.models import (
    BalanceTxnType,
    ConnectorType,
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

user = require_page_role(Role.CUSTOMER)

st.title("🚗 Customer Self-Service Portal")
st.caption(
    "Row-level isolated portal (`09_rls.sql`): find compatible chargers (`fn_available_chargers`), manage EVs, book slots, and track wallet & invoices."
)

if user.is_demo:
    st.warning("Running in Demo Stub Mode. Sign in with `customer@ev.local` / `Customer123!` once PostgreSQL is seeded.")
    stations = demo_data.DEMO_STATIONS
    my_vehicles = [
        {"vehicle_id": 1, "license_plate": "06 TGH 101", "model": "Togg T10X V2", "battery_capacity_kwh": 88.5, "connector_type": "CCS2"}
    ]
else:
    stations = station_service.list_stations(user, active_only=True)
    my_vehicles = vehicle_service.list_vehicles(user)

station_map: dict[str, int | None] = {"Any Station": None}
for s in stations:
    station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

tab_find, tab_vehicles, tab_activity, tab_wallet = st.tabs(
    [
        "Find Compatible Charger & Book",
        "My Vehicles",
        "Reservations & Sessions",
        "Wallet & Invoices",
    ]
)

with tab_find:
    st.subheader("Search Free Chargers Compatible with Your Vehicle")
    if not my_vehicles:
        st.info("Add a vehicle in the **My Vehicles** tab first so we can match connector types.")
    else:
        veh_choices = {
            f"{v['license_plate']} — {v['model']} ({v['connector_type']}, {v['battery_capacity_kwh']} kWh)": v
            for v in my_vehicles
        }
        now_utc = datetime.now(timezone.utc).replace(second=0, microsecond=0)

        with st.form("cust_find_charger_form"):
            c1, c2, c3 = st.columns(3)
            v_lbl = c1.selectbox("Your Vehicle", list(veh_choices.keys()))
            st_lbl = c2.selectbox("Preferred Station", list(station_map.keys()))
            max_p = c3.number_input("Max Tariff (TRY/kWh, 0 = no limit)", min_value=0.0, value=0.0, step=0.5)

            c4, c5, c6 = st.columns(3)
            slot_date = c4.date_input("Date (UTC)", value=now_utc.date())
            slot_time = c5.time_input("Start Time (UTC)", value=now_utc.time())
            duration_m = c6.slider("Duration (minutes)", min_value=30, max_value=240, value=60, step=15)

            do_search = st.form_submit_button("Find Available Chargers", type="primary")

        selected_vehicle = veh_choices[v_lbl]
        start_dt = datetime.combine(slot_date, slot_time, tzinfo=timezone.utc)
        end_dt = start_dt + timedelta(minutes=int(duration_m))

        if do_search or "cust_avail_rows" not in st.session_state:
            if user.is_demo:
                st.session_state["cust_avail_rows"] = [demo_data.DEMO_CHARGERS[0]]
            else:
                try:
                    st.session_state["cust_avail_rows"] = charger_service.find_available_chargers(
                        user,
                        vehicle_id=int(selected_vehicle["vehicle_id"]),
                        start_time=start_dt,
                        end_time=end_dt,
                        station_id=station_map[st_lbl],
                        max_price=max_p if max_p > 0 else None,
                    )
                except Exception as exc:
                    st.error(str(exc))
                    st.session_state["cust_avail_rows"] = []

        avail_rows = st.session_state.get("cust_avail_rows", [])
        if avail_rows:
            st.dataframe(pd.DataFrame(avail_rows), use_container_width=True, hide_index=True)

            if not user.is_demo:
                ch_pick_map = {
                    f"{r['charger_code']} · {r['station_name']} ({r['power_kw']} kW @ {r['cost_per_kwh']} TRY/kWh)": int(r["charger_id"])
                    for r in avail_rows
                }
                picked_ch_lbl = st.selectbox("Select Charger", list(ch_pick_map.keys()))
                b1, b2 = st.columns(2)
                if b1.button("Book Reservation for Selected Window", use_container_width=True):
                    try:
                        rid = reservation_service.create_reservation(
                            user,
                            vehicle_id=int(selected_vehicle["vehicle_id"]),
                            charger_id=ch_pick_map[picked_ch_lbl],
                            reserved_start=start_dt,
                            reserved_end=end_dt,
                        )
                        st.success(f"Reservation #{rid} confirmed!")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

                if b2.button("Start Charging Immediately", type="primary", use_container_width=True):
                    try:
                        sid = session_service.start_session(
                            user,
                            vehicle_id=int(selected_vehicle["vehicle_id"]),
                            charger_id=ch_pick_map[picked_ch_lbl],
                        )
                        st.success(f"Charging session #{sid} started!")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        else:
            st.info("No compatible free chargers match the chosen window and tariff.")

with tab_vehicles:
    st.subheader("Registered Electric Vehicles")
    if my_vehicles:
        st.dataframe(pd.DataFrame(my_vehicles), use_container_width=True, hide_index=True)

    c_add, c_del = st.columns(2)
    with c_add:
        st.markdown("**Register a New Vehicle**")
        with st.form("cust_add_vehicle_form"):
            plate = st.text_input("License Plate", placeholder="06 EV 2026")
            model = st.text_input("Make & Model", placeholder="Togg T10X V2")
            cap = st.number_input("Battery Capacity (kWh)", min_value=10.0, value=75.0, step=5.0)
            conn = st.selectbox("Connector Type", [c.value for c in ConnectorType])
            if st.form_submit_button("Add Vehicle", type="primary", disabled=user.is_demo):
                try:
                    vid = vehicle_service.add_vehicle(
                        user,
                        license_plate=plate,
                        model=model,
                        battery_capacity_kwh=cap,
                        connector_type=conn,
                    )
                    st.success(f"Added vehicle #{vid} ({plate.upper()}).")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with c_del:
        if my_vehicles and not user.is_demo:
            st.markdown("**Remove a Vehicle**")
            del_map = {f"{v['license_plate']} ({v['model']})": int(v["vehicle_id"]) for v in my_vehicles}
            del_lbl = st.selectbox("Select Vehicle", list(del_map.keys()))
            if st.button("Delete Selected Vehicle"):
                try:
                    vehicle_service.delete_vehicle(user, del_map[del_lbl])
                    st.success("Vehicle deleted.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

with tab_activity:
    if user.is_demo:
        st.info("Connect PostgreSQL to inspect and manage your reservations and charging sessions.")
    else:
        st.subheader("My Reservations")
        r_status = st.multiselect(
            "Filter Reservation Status",
            [s.value for s in ReservationStatus],
            default=[ReservationStatus.CONFIRMED.value, ReservationStatus.COMPLETED.value],
        )
        r_page = reservation_service.search_reservations(user, statuses=r_status or None, limit=15)
        st.dataframe(pd.DataFrame(r_page.rows), use_container_width=True, hide_index=True)

        confirmed_rows = [r for r in r_page.rows if r["status"] == ReservationStatus.CONFIRMED.value]
        if confirmed_rows:
            canc_map = {
                f"#{r['reservation_id']} · {r['charger_code']} at {r['reserved_start']}": int(r["reservation_id"])
                for r in confirmed_rows
            }
            c1, c2 = st.columns([3, 1])
            canc_pick = c1.selectbox("Confirmed Reservation", list(canc_map.keys()))
            if c2.button("Cancel Reservation"):
                try:
                    reservation_service.cancel_reservation(user, canc_map[canc_pick])
                    st.success("Reservation cancelled.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        st.divider()
        st.subheader("My Charging Sessions")
        with st.form("cust_sess_filter"):
            s1, s2, s3 = st.columns(3)
            sd_from = s1.date_input("From", value=date.today() - timedelta(days=90))
            sd_to = s2.date_input("Until", value=date.today())
            sp_st = s3.multiselect("Payment Status", [p.value for p in PaymentStatus])
            if st.form_submit_button("Filter My Sessions"):
                st.session_state["cust_s_page"] = 0

        s_off = int(st.session_state.get("cust_s_page", 0)) * 15
        s_page = session_service.search_sessions(
            user,
            date_from=datetime.combine(sd_from, time.min, tzinfo=timezone.utc),
            date_to=datetime.combine(sd_to + timedelta(days=1), time.min, tzinfo=timezone.utc),
            payment_statuses=sp_st or None,
            limit=15,
            offset=s_off,
        )
        st.dataframe(pd.DataFrame(s_page.rows), use_container_width=True, hide_index=True)
        render_pagination("cust_s", s_page.total_count, page_size=15)

        open_mine = [r for r in s_page.rows if r["end_time"] is None]
        if open_mine:
            st.markdown("**Finish Active Charging Session**")
            om_map = {f"Session #{r['session_id']} on {r['charger_code']}": int(r["session_id"]) for r in open_mine}
            with st.form("cust_finish_form"):
                om_lbl = st.selectbox("Open Session", list(om_map.keys()))
                used_kwh = st.number_input("Delivered Energy (kWh)", min_value=0.5, value=28.0, step=2.5)
                if st.form_submit_button("Stop Charging & Pay"):
                    try:
                        if payment_service.finish_and_pay_session(user, om_map[om_lbl], energy_kwh=used_kwh):
                            st.success("Session finished, invoice created, and paid from wallet!")
                        else:
                            st.warning("Session finished, but wallet balance was insufficient (`FAILED`). Top up in the Wallet tab to pay.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        failed_mine = [r for r in s_page.rows if r["payment_status"] == PaymentStatus.FAILED.value]
        if failed_mine:
            st.markdown("**Pay Unpaid (`FAILED`) Session**")
            fm_map = {
                f"Session #{r['session_id']} — {r['total_cost']} TRY": int(r["session_id"])
                for r in failed_mine
            }
            fm_lbl = st.selectbox("Unpaid Session", list(fm_map.keys()))
            if st.button("Pay from Wallet Now"):
                try:
                    if payment_service.pay_session(user, fm_map[fm_lbl]):
                        st.success("Payment completed!")
                    else:
                        st.warning("Insufficient wallet balance. Please top up first.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

with tab_wallet:
    st.subheader("Top Up Wallet")
    with st.form("cust_topup_form"):
        amt = st.number_input("Amount to Add (TRY)", min_value=20.0, value=300.0, step=50.0)
        if st.form_submit_button("Add Funds", type="primary", disabled=user.is_demo):
            try:
                payment_service.top_up_balance(user, amount=amt, note="Customer portal top-up")
                st.success(f"Added {amt:.2f} TRY to your wallet.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    if not user.is_demo:
        c_inv, c_txn = st.columns(2)
        with c_inv:
            st.subheader("My Invoices (`trg_create_invoice`)")
            inv_page = payment_service.search_invoices(user, limit=20)
            st.dataframe(pd.DataFrame(inv_page.rows), use_container_width=True, hide_index=True)

        with c_txn:
            st.subheader("Wallet Ledger (`balance_transactions`)")
            txn_types = st.multiselect("Transaction Type", [t.value for t in BalanceTxnType])
            txn_page = payment_service.search_wallet_transactions(
                user, txn_types=txn_types or None, limit=20
            )
            st.dataframe(pd.DataFrame(txn_page.rows), use_container_width=True, hide_index=True)

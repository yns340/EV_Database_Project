"""Customer self-service portal with full-width sub-tabs and Booking/Pegasus-style search bar."""

from datetime import date, datetime, time, timedelta, timezone
import streamlit as st

from app.auth_guard import require_page_role
from app.components.feedback import (
    flash_toast,
    render_empty_state,
    render_hero_banner,
    show_error_toast,
)
from app.components.filters import render_pagination
from app.components.header import get_customer_tab
from app.components.tables import render_styled_table
from backend.models import (
    BalanceTxnType,
    ConnectorType,
    PaymentStatus,
    ReservationStatus,
    Role,
)
from backend.queries import report_queries
from backend.services import (
    charger_service,
    payment_service,
    reservation_service,
    session_service,
    station_service,
    vehicle_service,
)


def render() -> None:
    user = require_page_role(Role.CUSTOMER)
    active_tab = get_customer_tab()

    stations = station_service.list_stations(user, active_only=True)
    my_vehicles = vehicle_service.list_vehicles(user)

    station_map: dict[str, int | None] = {"All Active Stations": None}
    for s in stations:
        station_map[f"{s['name']} ({s['city']})"] = int(s["station_id"])

    # -------------------------------------------------------------------------
    # 1. FIND COMPATIBLE CHARGER & BOOK
    # -------------------------------------------------------------------------
    if active_tab == "find":
        render_hero_banner(
            "Find & Book Your Next EV Charge",
            "Compare compatible stations, live tariffs, and power ratings — book a slot or start charging right away.",
            badge="Fast & Eco Charging",
        )

        summary = report_queries.get_customer_summary(user)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("⚡ Total Energy Charged", f"{summary['total_kwh']:,.1f} kWh")
        m2.metric("🌿 Est. CO₂ Avoided", f"{summary['co2_saved_kg']:,.1f} kg")
        m3.metric("🔋 Completed Sessions", f"{summary['completed_sessions']:,}")
        m4.metric("📅 Upcoming Reservations", f"{summary['upcoming_reservations']:,}")
        st.write("")

        if not my_vehicles:
            render_empty_state(
                "No Electric Vehicles Registered Yet",
                "Open 'My Vehicles' from the top header to add your EV so we can match compatible chargers.",
            )
            return

        veh_choices = {
            f"{v['license_plate']} · {v['model']} ({v['connector_type']})": v
            for v in my_vehicles
        }
        now_utc = datetime.now(timezone.utc).replace(second=0, microsecond=0)

        with st.form("cust_find_charger_form"):
            r1_c1, r1_c2, r1_c3, r1_c4, r1_c5 = st.columns([2.1, 2.0, 1.25, 1.15, 1.2], vertical_alignment="bottom")
            v_lbl = r1_c1.selectbox("Vehicle", list(veh_choices.keys()))
            st_lbl = r1_c2.selectbox("Station / City", list(station_map.keys()))
            slot_date = r1_c3.date_input("Date (UTC)", value=now_utc.date())
            slot_time = r1_c4.time_input("Time (UTC)", value=now_utc.time())
            do_search = r1_c5.form_submit_button("🔍 Search", type="primary", use_container_width=True)

            with st.expander("⚙️ More Filters (Duration & Max Tariff)", expanded=False):
                f_c1, f_c2 = st.columns(2)
                duration_m = f_c1.slider("Charging Duration (minutes)", min_value=30, max_value=240, value=60, step=15)
                max_p = f_c2.number_input("Max Tariff (TRY/kWh, 0 = any)", min_value=0.0, value=0.0, step=0.5)

        selected_vehicle = veh_choices[v_lbl]
        start_dt = datetime.combine(slot_date, slot_time, tzinfo=timezone.utc)
        end_dt = start_dt + timedelta(minutes=int(duration_m))

        if do_search or "cust_avail_rows" not in st.session_state:
            try:
                with st.spinner("Searching compatible free chargers..."):
                    st.session_state["cust_avail_rows"] = charger_service.find_available_chargers(
                        user,
                        vehicle_id=int(selected_vehicle["vehicle_id"]),
                        start_time=start_dt,
                        end_time=end_dt,
                        station_id=station_map[st_lbl],
                        max_price=max_p if max_p > 0 else None,
                    )
                if do_search:
                    count = len(st.session_state["cust_avail_rows"])
                    st.toast(f"Found {count} compatible charger(s).", icon="🔍")
            except Exception as exc:
                show_error_toast(str(exc))
                st.session_state["cust_avail_rows"] = []

        avail_rows = st.session_state.get("cust_avail_rows", [])
        if avail_rows:
            st.subheader(f"Available Chargers ({len(avail_rows)} found)")
            render_styled_table(avail_rows)

            ch_pick_map = {
                f"{r['charger_code']} · {r['station_name']} ({r['power_kw']} kW @ {r['cost_per_kwh']} TRY/kWh)": int(r["charger_id"])
                for r in avail_rows
            }
            st.markdown("#### Quick Action")
            act_c1, act_c2, act_c3 = st.columns([2.6, 1.3, 1.3], vertical_alignment="bottom")
            picked_ch_lbl = act_c1.selectbox("Choose Charger", list(ch_pick_map.keys()))

            if act_c2.button("📅 Book Time Slot", use_container_width=True):
                try:
                    with st.spinner("Booking reservation..."):
                        rid = reservation_service.create_reservation(
                            user,
                            vehicle_id=int(selected_vehicle["vehicle_id"]),
                            charger_id=ch_pick_map[picked_ch_lbl],
                            reserved_start=start_dt,
                            reserved_end=end_dt,
                        )
                    flash_toast(f"Reservation #{rid} confirmed!")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))

            if act_c3.button("⚡ Start Charging Now", type="primary", use_container_width=True):
                try:
                    with st.spinner("Starting charging session..."):
                        sid = session_service.start_session(
                            user,
                            vehicle_id=int(selected_vehicle["vehicle_id"]),
                            charger_id=ch_pick_map[picked_ch_lbl],
                        )
                    flash_toast(f"Charging session #{sid} started!")
                    st.rerun()
                except Exception as exc:
                    show_error_toast(str(exc))
        else:
            render_empty_state(
                "No Compatible Free Chargers Found",
                "Try expanding your time window, choosing 'All Active Stations', or increasing the max tariff filter.",
            )

    # -------------------------------------------------------------------------
    # 2. MY VEHICLES (Separated into clean full-width sub-tabs)
    # -------------------------------------------------------------------------
    elif active_tab == "vehicles":
        render_hero_banner(
            "My Electric Vehicles",
            "View your registered EVs, add a new vehicle, or remove vehicles you no longer use.",
            badge="Garage",
        )

        sub_list, sub_add, sub_del = st.tabs(
            ["🚗 Registered Vehicles", "➕ Add New Vehicle", "🗑️ Remove Vehicle"]
        )

        with sub_list:
            render_styled_table(my_vehicles, empty_message="You have no registered vehicles yet.")

        with sub_add:
            with st.form("cust_add_vehicle_form"):
                a1, a2, a3, a4 = st.columns(4)
                plate = a1.text_input("License Plate", placeholder="06 EV 2026")
                model = a2.text_input("Make & Model", placeholder="Togg T10X V2")
                cap = a3.number_input("Battery Capacity (kWh)", min_value=10.0, value=75.0, step=5.0)
                conn = a4.selectbox("Connector Type", [c.value for c in ConnectorType])
                if st.form_submit_button("➕ Add Vehicle", type="primary"):
                    try:
                        with st.spinner("Registering vehicle..."):
                            vid = vehicle_service.add_vehicle(
                                user,
                                license_plate=plate,
                                model=model,
                                battery_capacity_kwh=cap,
                                connector_type=conn,
                            )
                        flash_toast(f"Vehicle #{vid} ({plate.strip().upper()}) added.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

        with sub_del:
            if my_vehicles:
                with st.form("cust_del_vehicle_form"):
                    del_map = {f"{v['license_plate']} ({v['model']})": int(v["vehicle_id"]) for v in my_vehicles}
                    d1, d2 = st.columns([3, 1.2], vertical_alignment="bottom")
                    del_lbl = d1.selectbox("Select Vehicle to Delete", list(del_map.keys()))
                    if d2.form_submit_button("🗑️ Delete Vehicle", use_container_width=True):
                        try:
                            with st.spinner("Deleting vehicle..."):
                                vehicle_service.delete_vehicle(user, del_map[del_lbl])
                            flash_toast(f"Vehicle {del_lbl} deleted.")
                            st.rerun()
                        except Exception as exc:
                            show_error_toast(str(exc))
                    st.caption("Completed session history and invoices are safely preserved.")
            else:
                st.info("You have no registered vehicles to remove.")

    # -------------------------------------------------------------------------
    # 3. RESERVATIONS & SESSIONS (Separated into clean full-width sub-tabs)
    # -------------------------------------------------------------------------
    elif active_tab == "activity":
        render_hero_banner(
            "Reservations & Charging Sessions",
            "Track bookings, browse charging history, and manage active or unpaid sessions.",
            badge="My Activity",
        )

        sub_res, sub_sess, sub_actions = st.tabs(
            ["📅 My Reservations", "⚡ Charging Sessions", "✅ Active & Unpaid Sessions"]
        )

        with sub_res:
            r_status = st.pills(
                "Filter by Reservation Status",
                options=[s.value for s in ReservationStatus],
                selection_mode="multi",
                default=[ReservationStatus.CONFIRMED.value, ReservationStatus.COMPLETED.value],
            )
            r_page = reservation_service.search_reservations(user, statuses=r_status or None, limit=20)
            render_styled_table(r_page.rows, empty_message="No reservations found.")

            confirmed_rows = [r for r in r_page.rows if r["status"] == ReservationStatus.CONFIRMED.value]
            if confirmed_rows:
                canc_map = {
                    f"#{r['reservation_id']} · {r['charger_code']} at {r['reserved_start']}": int(r["reservation_id"])
                    for r in confirmed_rows
                }
                c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
                canc_pick = c1.selectbox("Cancel a Confirmed Reservation", list(canc_map.keys()))
                if c2.button("Cancel Booking", use_container_width=True):
                    try:
                        with st.spinner("Cancelling reservation..."):
                            reservation_service.cancel_reservation(user, canc_map[canc_pick])
                        flash_toast("Reservation cancelled.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

        with sub_sess:
            with st.form("cust_sess_filter"):
                s1, s2, s3, s4 = st.columns([1.2, 1.2, 2.2, 1.0], vertical_alignment="bottom")
                sd_from = s1.date_input("From Date", value=date.today() - timedelta(days=90))
                sd_to = s2.date_input("Until Date", value=date.today())
                sp_st = s3.multiselect("Payment Status", [p.value for p in PaymentStatus])
                if s4.form_submit_button("🔍 Filter", type="primary", use_container_width=True):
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
            render_styled_table(s_page.rows, empty_message="No charging sessions found.")
            render_pagination("cust_s", s_page.total_count, page_size=15)

        with sub_actions:
            open_page = session_service.search_sessions(user, only_active=True, limit=20)
            failed_page = session_service.search_sessions(
                user, payment_statuses=[PaymentStatus.FAILED.value], limit=20
            )

            st.subheader("Active Charging Sessions")
            if open_page.rows:
                render_styled_table(open_page.rows)
                om_map = {
                    f"Session #{r['session_id']} on {r['charger_code']}": int(r["session_id"])
                    for r in open_page.rows
                }
                with st.form("cust_finish_form"):
                    f1, f2, f3 = st.columns([2.2, 1.2, 1.2], vertical_alignment="bottom")
                    om_lbl = f1.selectbox("Open Session", list(om_map.keys()))
                    used_kwh = f2.number_input("Delivered Energy (kWh)", min_value=0.5, value=28.0, step=2.5)
                    if f3.form_submit_button("Stop & Pay", type="primary", use_container_width=True):
                        try:
                            with st.spinner("Finishing session and processing payment..."):
                                paid = payment_service.finish_and_pay_session(
                                    user, om_map[om_lbl], energy_kwh=used_kwh
                                )
                            if paid:
                                flash_toast("Session finished, invoice created, and paid from wallet!")
                            else:
                                flash_toast(
                                    "Session finished, but wallet balance was insufficient (FAILED). Top up in Wallet tab.",
                                    kind="warning",
                                )
                            st.rerun()
                        except Exception as exc:
                            show_error_toast(str(exc))
            else:
                render_empty_state(
                    "No Active Charging Sessions",
                    "Start a charging session from 'Find Compatible Charger & Book' whenever you plug in.",
                )

            st.divider()
            st.subheader("Unpaid (`FAILED`) Sessions")
            if failed_page.rows:
                render_styled_table(failed_page.rows)
                fm_map = {
                    f"Session #{r['session_id']} — {r['total_cost']} TRY": int(r["session_id"])
                    for r in failed_page.rows
                }
                p1, p2 = st.columns([3, 1], vertical_alignment="bottom")
                fm_lbl = p1.selectbox("Unpaid Session", list(fm_map.keys()))
                if p2.button("💳 Pay Now", type="primary", use_container_width=True):
                    try:
                        with st.spinner("Processing wallet payment..."):
                            paid = payment_service.pay_session(user, fm_map[fm_lbl])
                        if paid:
                            flash_toast("Payment completed!")
                        else:
                            flash_toast("Insufficient wallet balance. Please top up first.", kind="warning")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))
            else:
                st.success("All completed sessions are paid.")

    # -------------------------------------------------------------------------
    # 4. WALLET & INVOICES (Dedicated full-width sub-tabs for each table!)
    # -------------------------------------------------------------------------
    else:
        render_hero_banner(
            "Wallet & Invoices",
            "Top up your prepaid charging balance, review your invoices, and inspect your wallet ledger.",
            badge="Prepaid Wallet",
        )

        sub_invoices, sub_ledger, sub_topup = st.tabs(
            ["🧾 My Invoices", "📒 Wallet Ledger", "💳 Top Up Wallet"]
        )

        with sub_invoices:
            inv_page = payment_service.search_invoices(user, limit=25)
            render_styled_table(inv_page.rows, empty_message="No invoices yet.")

        with sub_ledger:
            txn_types = st.pills(
                "Filter Transaction Type",
                options=[t.value for t in BalanceTxnType],
                selection_mode="multi",
            )
            txn_page = payment_service.search_wallet_transactions(
                user, txn_types=txn_types or None, limit=25
            )
            render_styled_table(txn_page.rows, empty_message="No wallet transactions found.")

        with sub_topup:
            with st.form("cust_topup_form"):
                w1, w2 = st.columns([3, 1.2], vertical_alignment="bottom")
                amt = w1.number_input("Top-Up Amount (TRY)", min_value=20.0, value=300.0, step=50.0)
                if w2.form_submit_button("💳 Add Funds", type="primary", use_container_width=True):
                    try:
                        with st.spinner("Adding funds to wallet..."):
                            payment_service.top_up_balance(user, amount=amt, note="Customer portal top-up")
                        flash_toast(f"Added {amt:.2f} TRY to your wallet.")
                        st.rerun()
                    except Exception as exc:
                        show_error_toast(str(exc))

"""End-to-end PostgreSQL 19 integration tests verifying RBAC GRANTs, triggers, reservation overlap, and SQL search."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
import psycopg
import pytest

from backend.db import get_owner_connection, get_user_connection
from backend.models import ChargerStatus, ConnectorType, Role
from backend.services import (
    auth_service,
    charger_service,
    payment_service,
    reservation_service,
    session_service,
    vehicle_service,
)
from backend.queries import report_queries

pytestmark = pytest.mark.skipif(
    os.getenv("DB_PASSWORD", "YOUR_POSTGRES_PASSWORD_HERE") == "YOUR_POSTGRES_PASSWORD_HERE",
    reason="PostgreSQL .env password not configured",
)


def test_login_all_three_roles():
    admin = auth_service.login("admin@ev.local", "Admin123!")
    staff = auth_service.login("staff@ev.local", "Staff123!")
    customer = auth_service.login("customer@ev.local", "Customer123!")

    assert admin.role == Role.ADMIN
    assert staff.role == Role.STAFF
    assert customer.role == Role.CUSTOMER


def test_db_level_rbac_blocks_staff_from_tariff_and_revenue_views():
    staff = auth_service.login("staff@ev.local", "Staff123!")

    # Bypass Python service guard directly using staff's PostgreSQL connection (`ev_app_staff`)
    with get_user_connection(staff) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("UPDATE chargers SET cost_per_kwh = 0.01 WHERE charger_id = 1")

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM v_station_daily_revenue LIMIT 1")

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("SELECT password_hash FROM users LIMIT 1")


def test_customer_where_clause_isolates_sessions():
    customer = auth_service.login("customer@ev.local", "Customer123!")
    admin = auth_service.login("admin@ev.local", "Admin123!")

    all_sessions = session_service.search_sessions(admin, limit=50)
    own_sessions = session_service.search_sessions(customer, limit=50)

    assert all_sessions.total_count > own_sessions.total_count
    assert all(r["customer_id"] == customer.user_id for r in own_sessions.rows)


def test_reservation_overlap_rejected_and_session_two_step_flow():
    admin = auth_service.login("admin@ev.local", "Admin123!")

    # Create a fresh customer with 150 TRY balance (enough to start >=100 TRY, not enough for 40 kWh @ ~8.75)
    unique_email = f"e2e_{int(datetime.now().timestamp())}@evtest.local"
    cust = auth_service.register_customer("E2E Customer", unique_email, "5550001122", "Pass12345!")

    try:
        # Duplicate email registration must raise ValueError (K1 fix)
        with pytest.raises(ValueError, match="already exists"):
            auth_service.register_customer("Attacker", unique_email, None, "Pass12345!")

        payment_service.top_up_balance(cust, amount=150.0, note="Initial test deposit")

        plate = f"06 TST {int(datetime.now().timestamp()) % 10000}"
        vid = vehicle_service.add_vehicle(
            cust,
            license_plate=plate,
            model="Togg T10X",
            battery_capacity_kwh=88.5,
            connector_type=ConnectorType.CCS2,
        )

        # Find free compatible chargers for a future window
        slot_start = datetime.now(timezone.utc) + timedelta(days=10)
        slot_end = slot_start + timedelta(hours=1)
        avail = charger_service.find_available_chargers(
            cust, vehicle_id=vid, start_time=slot_start, end_time=slot_end
        )
        assert len(avail) >= 1
        ch_id = int(avail[0]["charger_id"])

        # Book reservation #1 -> succeeds
        r1 = reservation_service.create_reservation(
            cust,
            vehicle_id=vid,
            charger_id=ch_id,
            reserved_start=slot_start,
            reserved_end=slot_end,
        )
        assert r1 > 0

        # Overlapping reservation on same charger -> rejected by FOR UPDATE overlap query!
        with pytest.raises(ValueError, match="overlaps"):
            reservation_service.create_reservation(
                cust,
                vehicle_id=vid,
                charger_id=ch_id,
                reserved_start=slot_start + timedelta(minutes=30),
                reserved_end=slot_end + timedelta(minutes=30),
            )

        reservation_service.cancel_reservation(cust, r1)

        # Pick a currently AVAILABLE CCS2 charger and run full start -> finish -> FAILED -> top-up -> PAID flow
        now_utc = datetime.now(timezone.utc)
        avail_now = charger_service.find_available_chargers(
            cust,
            vehicle_id=vid,
            start_time=now_utc,
            end_time=now_utc + timedelta(minutes=45),
        )
        live_ch_id = int(avail_now[0]["charger_id"])

        sid = session_service.start_session(cust, vehicle_id=vid, charger_id=live_ch_id)

        # Charger status must have flipped to OCCUPIED via trigger
        board = {int(r["charger_id"]): r["status"] for r in charger_service.get_status_board(admin)}
        assert board[live_ch_id] == ChargerStatus.OCCUPIED.value

        # Finish with 40 kWh (~350 TRY > 150 TRY balance) -> closes session, creates invoice, returns False (FAILED)
        paid_first = payment_service.finish_and_pay_session(cust, sid, energy_kwh=40.0, solar_battery_kwh=10.0)
        assert paid_first is False

        # Charger returned to AVAILABLE, invoice exists, session is FAILED (not rolled back!)
        board_after = {int(r["charger_id"]): r["status"] for r in charger_service.get_status_board(admin)}
        assert board_after[live_ch_id] == ChargerStatus.AVAILABLE.value

        invs = payment_service.search_invoices(cust)
        assert any(int(i["session_id"]) == sid for i in invs.rows)

        # Top up 500 TRY and settle the failed session -> PAID!
        payment_service.top_up_balance(cust, amount=500.0)
        assert payment_service.pay_session(cust, sid) is True

        # Deleting a vehicle with completed sessions must succeed (ON DELETE SET NULL) while keeping session history
        vehicle_service.delete_vehicle(cust, vid)
        assert all(int(v["vehicle_id"]) != vid for v in vehicle_service.list_vehicles(cust))
        cust_sessions = session_service.search_sessions(cust, limit=20)
        assert any(int(s["session_id"]) == sid and s["license_plate"] == "Deleted Vehicle" for s in cust_sessions.rows)

        # Verify Admin Data Dictionary query returns tables, views, constraints, and indexes
        dd = report_queries.get_data_dictionary(admin)
        assert len(dd["tables"]) >= 14
        assert any(idx["index_name"] == "idx_sessions_start_time" for idx in dd["indexes"])
    finally:
        with get_owner_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM invoices WHERE customer_id = %s", (cust.user_id,))
                    cur.execute("DELETE FROM sessions WHERE customer_id = %s", (cust.user_id,))
                    cur.execute("DELETE FROM users WHERE user_id = %s", (cust.user_id,))

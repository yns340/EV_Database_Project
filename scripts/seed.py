"""Populate PostgreSQL with realistic demo data for dashboards, RBAC, and SQL search.

Demo credentials created by this script:
    ADMIN    -> admin@ev.local    / Admin123!
    STAFF    -> staff@ev.local    / Staff123!
    CUSTOMER -> customer@ev.local / Customer123!

Usage:
    python scripts/seed.py
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import math
from pathlib import Path
import random
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from faker import Faker

from backend.db import DatabaseConfigError, get_owner_connection
from backend.security import hash_password

EV_CATALOG = [
    ("Togg T10X V2", 88.5, "CCS2"),
    ("Tesla Model Y Long Range", 75.0, "CCS2"),
    ("Hyundai Ioniq 5", 77.4, "CCS2"),
    ("Kia EV6 GT-Line", 77.4, "CCS2"),
    ("Renault Megane E-Tech", 60.0, "TYPE2"),
    ("Renault Zoe ZE50", 52.0, "TYPE2"),
    ("Nissan Leaf e+", 62.0, "CHADEMO"),
    ("BYD Atto 3", 60.5, "GBT"),
]

STATIONS_SEED = [
    ("Ankara - Söğütözü Hub", "Ankara", "Dumlupınar Bulvarı No: 142, Çankaya"),
    ("Ankara - Çayyolu Solar Plaza", "Ankara", "Park Caddesi No: 38, Çankaya"),
    ("İstanbul - Ataşehir FastCharge", "İstanbul", "Barbaros Mah. Ihlamur Bulvarı No: 19"),
    ("İzmir - Alsancak Marina", "İzmir", "Atatürk Caddesi No: 210, Konak"),
]

# Rush-hour weighted hourly probabilities (0..23) so `v_station_hourly_load` shows realistic peaks
HOUR_WEIGHTS = [
    1, 1, 1, 1, 1, 2,
    4, 9, 14, 13, 8, 7,
    8, 7, 6, 7, 10, 16,
    18, 17, 12, 7, 4, 2,
]


def seed_database(session_count: int = 1200) -> int:
    rng = random.Random(454)
    fake = Faker("tr_TR")
    Faker.seed(454)

    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    today = now.date()

    # Pre-compute bcrypt hashes once so seeding 60+ accounts takes milliseconds
    admin_hash = hash_password("Admin123!")
    staff_hash = hash_password("Staff123!")
    customer_hash = hash_password("Customer123!")

    try:
        with get_owner_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    print("Clearing existing data...")
                    cur.execute(
                        """
                        TRUNCATE TABLE
                            battery_logs,
                            solar_production_logs,
                            battery_storage,
                            solar_panels,
                            maintenance_tasks,
                            balance_transactions,
                            invoices,
                            sessions,
                            reservations,
                            vehicles,
                            chargers,
                            staff,
                            customers,
                            stations,
                            users
                        RESTART IDENTITY CASCADE;
                        """
                    )

                    # 1. Stations
                    station_ids: list[int] = []
                    for name, city, address in STATIONS_SEED:
                        cur.execute(
                            """
                            INSERT INTO stations (name, city, address, status, opened_at)
                            VALUES (%s, %s, %s, 'ACTIVE', %s)
                            RETURNING station_id
                            """,
                            (name, city, address, today - timedelta(days=365)),
                        )
                        station_ids.append(int(cur.fetchone()["station_id"]))

                    # 2. Admins & Staff
                    cur.execute(
                        """
                        INSERT INTO users (email, password_hash, full_name, role)
                        VALUES
                            ('admin@ev.local', %s, 'Berke Kocakavak (Admin)', 'ADMIN'),
                            ('sude.admin@ev.local', %s, 'Sude Nur Özmen (Admin)', 'ADMIN')
                        RETURNING user_id
                        """,
                        (admin_hash, admin_hash),
                    )
                    admin_ids = [int(r["user_id"]) for r in cur.fetchall()]

                    staff_specs = [
                        ("staff@ev.local", "Yunus Recepoğlu (Lead Technician)", station_ids[0], "Lead Technician"),
                        ("tech.ankara@ev.local", "Emre Kaya", station_ids[1], "Field Technician"),
                        ("ops.ankara@ev.local", "Zeynep Demir", station_ids[0], "Station Operator"),
                        ("ops.istanbul@ev.local", "Mert Çelik", station_ids[2], "Station Operator"),
                        ("tech.izmir@ev.local", "Elif Aydın", station_ids[3], "Field Technician"),
                    ]
                    staff_ids: list[int] = []
                    for email, full_name, st_id, title in staff_specs:
                        cur.execute(
                            """
                            INSERT INTO users (email, password_hash, full_name, role)
                            VALUES (%s, %s, %s, 'STAFF')
                            RETURNING user_id
                            """,
                            (email, staff_hash, full_name),
                        )
                        sid = int(cur.fetchone()["user_id"])
                        cur.execute(
                            """
                            INSERT INTO staff (staff_id, station_id, job_title, hire_date)
                            VALUES (%s, %s, %s, %s)
                            """,
                            (sid, st_id, title, today - timedelta(days=rng.randint(90, 500))),
                        )
                        staff_ids.append(sid)

                    # 3. Customers (1 fixed demo customer + 59 realistic customers)
                    customer_ids: list[int] = []
                    cur.execute(
                        """
                        INSERT INTO users (email, password_hash, full_name, role)
                        VALUES ('customer@ev.local', %s, 'Ayşe Yılmaz', 'CUSTOMER')
                        RETURNING user_id
                        """,
                        (customer_hash,),
                    )
                    demo_cid = int(cur.fetchone()["user_id"])
                    cur.execute(
                        "INSERT INTO customers (customer_id, phone, balance) VALUES (%s, %s, %s)",
                        (demo_cid, "+90 532 100 2030", Decimal("1450.00")),
                    )
                    customer_ids.append(demo_cid)

                    for idx in range(1, 60):
                        full_name = fake.name()
                        email = f"user{idx:02d}@evdemo.com"
                        bal = Decimal(str(round(rng.uniform(250.0, 2800.0), 2)))
                        cur.execute(
                            """
                            INSERT INTO users (email, password_hash, full_name, role)
                            VALUES (%s, %s, %s, 'CUSTOMER')
                            RETURNING user_id
                            """,
                            (email, customer_hash, full_name),
                        )
                        cid = int(cur.fetchone()["user_id"])
                        cur.execute(
                            "INSERT INTO customers (customer_id, phone, balance) VALUES (%s, %s, %s)",
                            (cid, fake.phone_number()[:30], bal),
                        )
                        cur.execute(
                            """
                            INSERT INTO balance_transactions (
                                customer_id, txn_type, amount, balance_after, note, created_by, created_at
                            )
                            VALUES (%s, 'TOP_UP', %s, %s, 'Initial wallet top-up', %s, %s)
                            """,
                            (cid, bal, bal, cid, now - timedelta(days=95)),
                        )
                        customer_ids.append(cid)

                    # 4. Chargers (4 per station = 16 chargers across connector types)
                    charger_templates = [
                        ("C01", "ABB Terra 180", "CCS2", 180.0, 8.75),
                        ("C02", "Siemens Sicharge D", "CCS2", 240.0, 9.25),
                        ("C03", "Vestel EVC04 AC", "TYPE2", 22.0, 6.50),
                        ("C04", "Delta UFC 100", "CHADEMO", 100.0, 8.10),
                    ]
                    chargers_by_connector: dict[str, list[tuple[int, Decimal]]] = {
                        "CCS2": [],
                        "TYPE2": [],
                        "CHADEMO": [],
                        "GBT": [],
                    }
                    all_charger_ids: list[int] = []
                    prefixes = ["ANK1", "ANK2", "IST1", "IZM1"]

                    for s_idx, st_id in enumerate(station_ids):
                        for c_idx, (suffix, model, conn_type, kw, price) in enumerate(charger_templates):
                            actual_conn = "GBT" if (s_idx == 2 and c_idx == 3) else conn_type
                            code = f"{prefixes[s_idx]}-{suffix}"
                            last_m = today - timedelta(days=rng.randint(30, 110))
                            # Make two chargers past next_maintenance_date for overdue view
                            next_m = (
                                today - timedelta(days=rng.randint(3, 12))
                                if (s_idx in {1, 3} and c_idx == 2)
                                else last_m + timedelta(days=90)
                            )
                            cur.execute(
                                """
                                INSERT INTO chargers (
                                    station_id, code, model, connector_type, power_kw, cost_per_kwh,
                                    status, maintenance_interval_days, last_maintenance_date, next_maintenance_date
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, 'AVAILABLE', 90, %s, %s)
                                RETURNING charger_id
                                """,
                                (st_id, code, model, actual_conn, kw, price, last_m, next_m),
                            )
                            ch_id = int(cur.fetchone()["charger_id"])
                            all_charger_ids.append(ch_id)
                            chargers_by_connector[actual_conn].append((ch_id, Decimal(str(price))))

                    # 5. Vehicles (~80 vehicles)
                    vehicles: list[tuple[int, int, str]] = []  # (vehicle_id, customer_id, connector_type)
                    city_codes = ["06", "34", "35", "16", "07"]
                    plate_seq = 100
                    for cid in customer_ids:
                        count = 2 if cid == demo_cid or rng.random() < 0.30 else 1
                        for _ in range(count):
                            plate_seq += 1
                            model_name, cap_kwh, conn_type = (
                                EV_CATALOG[0] if cid == demo_cid and plate_seq == 101 else rng.choice(EV_CATALOG)
                            )
                            if not chargers_by_connector[conn_type]:
                                conn_type = "CCS2"
                            letters = "".join(rng.choices("ABCDEFGHJKLMNPRSTUVYZ", k=2))
                            plate = f"{rng.choice(city_codes)} {letters} {plate_seq}"
                            cur.execute(
                                """
                                INSERT INTO vehicles (
                                    customer_id, license_plate, model, battery_capacity_kwh, connector_type
                                )
                                VALUES (%s, %s, %s, %s, %s)
                                RETURNING vehicle_id
                                """,
                                (cid, plate, model_name, cap_kwh, conn_type),
                            )
                            vid = int(cur.fetchone()["vehicle_id"])
                            vehicles.append((vid, cid, conn_type))

                    # 6. Historical Charging Sessions (~1,200 sessions over 90 days)
                    print(f"Generating {session_count} historical sessions...")
                    hours_population = list(range(24))
                    for i in range(session_count):
                        vid, cid, conn_type = rng.choice(vehicles)
                        ch_id, tariff = rng.choice(chargers_by_connector[conn_type])

                        days_ago = rng.randint(1, 89)
                        chosen_hour = rng.choices(hours_population, weights=HOUR_WEIGHTS, k=1)[0]
                        minute_offset = rng.randint(0, 55)
                        duration_min = rng.randint(18, 75)

                        start_ts = (now - timedelta(days=days_ago)).replace(
                            hour=chosen_hour, minute=minute_offset
                        )
                        end_ts = start_ts + timedelta(minutes=duration_min)
                        energy = Decimal(str(round(rng.uniform(12.0, 68.0), 3)))
                        solar_kwh = Decimal(
                            str(round(float(energy) * rng.uniform(0.15, 0.45), 3))
                            if 8 <= chosen_hour <= 17
                            else 0.0
                        )
                        total_cost = (energy * tariff).quantize(Decimal("0.01"))
                        pay_status = "FAILED" if i < 6 else "PAID"

                        cur.execute(
                            """
                            INSERT INTO sessions (
                                customer_id, vehicle_id, charger_id, start_time, end_time,
                                duration_minutes, energy_kwh, solar_battery_kwh,
                                applied_tariff, total_cost, payment_status
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                cid,
                                vid,
                                ch_id,
                                start_ts,
                                end_ts,
                                duration_min,
                                energy,
                                solar_kwh,
                                tariff,
                                total_cost,
                                pay_status,
                            ),
                        )

                    # 7. Future & Past Reservations (non-overlapping slots)
                    print("Generating reservations...")
                    for idx in range(48):
                        vid, cid, conn_type = vehicles[idx % len(vehicles)]
                        ch_id, _ = chargers_by_connector[conn_type][0]
                        r_start = now + timedelta(hours=2 + idx * 2)
                        r_end = r_start + timedelta(minutes=60)
                        status = "CANCELLED" if idx % 9 == 0 else "CONFIRMED"
                        cur.execute(
                            """
                            INSERT INTO reservations (
                                customer_id, vehicle_id, charger_id, reserved_start, reserved_end, status
                            )
                            VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (cid, vid, ch_id, r_start, r_end, status),
                        )

                    # 8. Maintenance Tasks (including overdue, in-progress, and completed)
                    print("Generating maintenance tasks...")
                    for idx, ch_id in enumerate(all_charger_ids):
                        assigned = staff_ids[idx % len(staff_ids)]
                        if idx < 4:
                            # Overdue scheduled tasks (`v_overdue_maintenance`)
                            cur.execute(
                                """
                                INSERT INTO maintenance_tasks (
                                    charger_id, assigned_staff_id, created_by, task_type,
                                    description, scheduled_date, status
                                )
                                VALUES (%s, %s, %s, 'INSPECTION', %s, %s, 'SCHEDULED')
                                """,
                                (
                                    ch_id,
                                    assigned,
                                    admin_ids[0],
                                    "Overdue connector thermal sensor inspection",
                                    today - timedelta(days=idx + 2),
                                ),
                            )
                        elif idx == 4:
                            # Active IN_PROGRESS maintenance -> trigger sets charger to MAINTENANCE
                            cur.execute(
                                """
                                INSERT INTO maintenance_tasks (
                                    charger_id, assigned_staff_id, created_by, task_type,
                                    description, scheduled_date, started_at, status
                                )
                                VALUES (%s, %s, %s, 'REPAIR', %s, %s, %s, 'IN_PROGRESS')
                                """,
                                (
                                    ch_id,
                                    staff_ids[0],
                                    admin_ids[0],
                                    "DC contactor replacement in progress",
                                    today,
                                    now - timedelta(hours=3),
                                ),
                            )
                        else:
                            cur.execute(
                                """
                                INSERT INTO maintenance_tasks (
                                    charger_id, assigned_staff_id, created_by, task_type,
                                    description, scheduled_date, status
                                )
                                VALUES (%s, %s, %s, 'ROUTINE', %s, %s, 'SCHEDULED')
                                """,
                                (
                                    ch_id,
                                    assigned,
                                    admin_ids[0],
                                    "Quarterly preventive inspection",
                                    today + timedelta(days=7 + idx * 3),
                                ),
                            )

                    # 9. Solar Panels, Battery Storage, and 14 days of hourly telemetry logs
                    print("Generating solar and battery telemetry...")
                    solar_rows: list[tuple] = []
                    battery_rows: list[tuple] = []

                    for s_idx, st_id in enumerate(station_ids):
                        cap_kw = 80.0 + s_idx * 20.0
                        cur.execute(
                            """
                            INSERT INTO solar_panels (
                                station_id, code, capacity_kw, current_output_kw, status, installed_at
                            )
                            VALUES (%s, %s, %s, %s, 'ACTIVE', %s)
                            RETURNING panel_id
                            """,
                            (
                                st_id,
                                f"{prefixes[s_idx]}-SOL01",
                                cap_kw,
                                round(cap_kw * 0.42, 2),
                                today - timedelta(days=300),
                            ),
                        )
                        panel_id = int(cur.fetchone()["panel_id"])

                        bat_cap = 250.0 + s_idx * 50.0
                        cur.execute(
                            """
                            INSERT INTO battery_storage (
                                station_id, code, capacity_kwh, current_charge_kwh, status
                            )
                            VALUES (%s, %s, %s, %s, 'DISCHARGING')
                            RETURNING battery_id
                            """,
                            (st_id, f"{prefixes[s_idx]}-BAT01", bat_cap, round(bat_cap * 0.68, 2)),
                        )
                        battery_id = int(cur.fetchone()["battery_id"])

                        charge_lvl = bat_cap * 0.55
                        for h_back in range(14 * 24, 0, -1):
                            ts = now - timedelta(hours=h_back)
                            hr = ts.hour
                            if 6 <= hr <= 19:
                                sun_curve = math.sin(math.pi * (hr - 6) / 13.0)
                                out_kw = round(cap_kw * sun_curve * rng.uniform(0.75, 0.98), 2)
                            else:
                                out_kw = 0.0
                            solar_rows.append((panel_id, ts, out_kw, out_kw))

                            delta = (out_kw * 0.25) - (14.0 if 17 <= hr <= 21 else 4.0)
                            charge_lvl = min(bat_cap, max(bat_cap * 0.15, charge_lvl + delta))
                            b_status = (
                                "CHARGING"
                                if delta > 1.0
                                else ("DISCHARGING" if delta < -1.0 else "IDLE")
                            )
                            battery_rows.append((battery_id, ts, round(charge_lvl, 2), b_status))

                    cur.executemany(
                        """
                        INSERT INTO solar_production_logs (panel_id, recorded_at, output_kw, energy_kwh)
                        VALUES (%s, %s, %s, %s)
                        """,
                        solar_rows,
                    )
                    cur.executemany(
                        """
                        INSERT INTO battery_logs (battery_id, recorded_at, charge_level_kwh, status)
                        VALUES (%s, %s, %s, %s)
                        """,
                        battery_rows,
                    )

    except DatabaseConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    print("Seed complete!")
    print("  Demo accounts:")
    print("    ADMIN    : admin@ev.local    / Admin123!")
    print("    STAFF    : staff@ev.local    / Staff123!")
    print("    CUSTOMER : customer@ev.local / Customer123!")
    return 0


if __name__ == "__main__":
    raise SystemExit(seed_database())

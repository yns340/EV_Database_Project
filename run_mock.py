from datetime import datetime, timedelta, timezone
import db_service as db


def seed_and_test():
    # 1. schema.sql ile tabloları, indexleri, view'i, procedure ve trigger'ı kur ve temizle
    db.init_schema("schema.sql")
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                TRUNCATE TABLE invoices, sessions, reservations, vehicles,
                               chargers, customers, solar_panels, battery_storage
                RESTART IDENTITY CASCADE;
                """
            )
    now = datetime.now(timezone.utc)

    # 2. Gerçek fonksiyonları kullanarak mock müşteri, araç ve şarj ünitesi ekle
    c1 = db.register_customer("Yunus Recepoglu", "yunus@test.com", "5551112233", "Sifre123!", 1500.00)
    c2 = db.register_customer("Berke Kocakavak", "berke@test.com", "5552223344", "Sifre456!", 700.00)

    v1 = db.add_vehicle(c1, "06 YNS 01", "Togg T10X", 88.5, "CCS2")
    v2 = db.add_vehicle(c2, "06 BRK 02", "Tesla Model Y", 75.0, "CCS2")

    ch1 = db.add_charger("Ankara - Gazi Merkez", "ABB Terra 180", "CCS2", 180.0, 8.50,
                         "AVAILABLE", (now - timedelta(days=30)).date(), (now + timedelta(days=60)).date())
    ch2 = db.add_charger("Ankara - Akıncı", "Delta UFC 200", "CCS2", 200.0, 9.00,
                         "AVAILABLE", (now - timedelta(days=80)).date(), (now - timedelta(days=5)).date())

    # 3. Rezervasyon, enerji tabloları ve örnek seanslar
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO reservations (customer_id, vehicle_id, charger_id, reserved_start, reserved_end, status)
                VALUES (%s, %s, %s, %s, %s, 'COMPLETED')
                RETURNING reservation_id
                """,
                (c1, v1, ch1, now - timedelta(hours=2), now - timedelta(hours=1)),
            )
            res_id = cur.fetchone()[0]

            cur.execute(
                """
                INSERT INTO solar_panels (location, capacity_kw, current_output_kw, status, last_maintenance_date)
                VALUES ('Ankara - Gazi Merkez', 50.00, 34.50, 'ACTIVE', %s)
                """,
                ((now - timedelta(days=15)).date(),),
            )
            cur.execute(
                """
                INSERT INTO battery_storage (location, capacity_kwh, current_charge_kwh, status)
                VALUES ('Ankara - Gazi Merkez', 200.00, 140.00, 'DISCHARGING')
                """
            )

    # 4. Seans başlat, bitir (Procedure + Trigger + Transaction tetiklenir) ve login/şifre değişimi test et
    s1 = db.start_session(c1, v1, ch1, reservation_id=res_id)
    db.finish_session_and_pay(s1, duration_minutes=35, energy_kwh=40.0, solar_battery_kwh=12.0)

    db.change_customer_password(c1, "YeniSifre999!")
    print("Login testi:", db.login_customer("yunus@test.com", "YeniSifre999!"))

    # 5. Tablo ve View içeriklerini ekrana yazdır
    queries = [
        ("customers", "SELECT customer_id, full_name, email, balance FROM customers"),
        ("vehicles", "SELECT * FROM vehicles"),
        ("chargers", "SELECT charger_id, location, connector_type, cost_per_kwh, next_maintenance_date FROM chargers"),
        ("reservations", "SELECT * FROM reservations"),
        ("sessions", "SELECT session_id, customer_id, energy_kwh, solar_battery_kwh, total_cost, payment_status FROM sessions"),
        ("invoices (TRIGGER)", "SELECT * FROM invoices"),
        ("solar_panels", "SELECT * FROM solar_panels"),
        ("battery_storage", "SELECT * FROM battery_storage"),
        ("v_monthly_customer_revenue (VIEW)", "SELECT * FROM v_monthly_customer_revenue"),
    ]
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for title, q in queries:
                cur.execute(q)
                print(f"\n--- {title} ---")
                for row in cur.fetchall():
                    print(row)


if __name__ == "__main__":
    seed_and_test()
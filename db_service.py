import os
from pathlib import Path
import bcrypt
import psycopg
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return psycopg.connect(
        dbname=os.getenv("DB_NAME", "ev_charging"),
        user=os.getenv("DB_USER", "yunusrecepoglu"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
    )


# --- Şifre Hashleme ve Doğrulama ---
def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))


# --- DDL Kurulumu ---
def init_schema(schema_path: str = "schema.sql"):
    sql_script = Path(schema_path).read_text(encoding="utf-8")
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_script)


# --- Müşteri Kayıt, Giriş ve Şifre Değiştirme ---
def register_customer(full_name: str, email: str, phone: str, plain_password: str, balance: float = 0.0) -> int:
    pw_hash = hash_password(plain_password)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO customers (full_name, email, phone, password_hash, balance)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (email) DO UPDATE SET full_name = EXCLUDED.full_name
                RETURNING customer_id
                """,
                (full_name, email, phone, pw_hash, balance),
            )
            return cur.fetchone()[0]


def login_customer(email: str, plain_password: str) -> dict | None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT customer_id, full_name, password_hash, balance FROM customers WHERE email = %s",
                (email,),
            )
            row = cur.fetchone()
            if row and verify_password(plain_password, row[2]):
                return {"customer_id": row[0], "full_name": row[1], "balance": row[3]}
            return None


def change_customer_password(customer_id: int, new_plain_password: str):
    new_hash = hash_password(new_plain_password)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE customers SET password_hash = %s WHERE customer_id = %s",
                (new_hash, customer_id),
            )


# --- Araç, Şarj Ünitesi, Rezervasyon ve Seans İşlemleri ---
def add_vehicle(customer_id: int, plate: str, model: str, battery_kwh: float, connector: str) -> int:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO vehicles (customer_id, license_plate, model, battery_capacity_kwh, connector_type)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (license_plate) DO UPDATE SET model = EXCLUDED.model
                RETURNING vehicle_id
                """,
                (customer_id, plate, model, battery_kwh, connector),
            )
            return cur.fetchone()[0]


def add_charger(
    location: str, model: str, connector: str, power_kw: float, cost_per_kwh: float,
    status: str = "AVAILABLE", last_maint=None, next_maint=None
) -> int:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chargers (
                    location, model, connector_type, power_kw, cost_per_kwh,
                    status, last_maintenance_date, next_maintenance_date
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING charger_id
                """,
                (location, model, connector, power_kw, cost_per_kwh, status, last_maint, next_maint),
            )
            return cur.fetchone()[0]


def start_session(customer_id: int, vehicle_id: int, charger_id: int, reservation_id: int | None = None) -> int:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO sessions (reservation_id, customer_id, vehicle_id, charger_id)
                VALUES (%s, %s, %s, %s)
                RETURNING session_id
                """,
                (reservation_id, customer_id, vehicle_id, charger_id),
            )
            return cur.fetchone()[0]


def finish_session_and_pay(session_id: int, duration_minutes: int, energy_kwh: float, solar_battery_kwh: float = 0.0):
    """Procedure -> Trigger (fatura) -> Transaction (bakiye düşme) akışını çalıştırır."""
    with get_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE sessions
                    SET duration_minutes = %s, energy_kwh = %s, solar_battery_kwh = %s
                    WHERE session_id = %s
                    """,
                    (duration_minutes, energy_kwh, solar_battery_kwh, session_id),
                )
                cur.execute("CALL calculate_session_cost(%s)", (session_id,))
                cur.execute("SELECT customer_id, total_cost FROM sessions WHERE session_id = %s", (session_id,))
                customer_id, total_cost = cur.fetchone()

                cur.execute(
                    """
                    UPDATE customers
                    SET balance = balance - %s
                    WHERE customer_id = %s AND balance >= %s
                    RETURNING balance
                    """,
                    (total_cost, customer_id, total_cost),
                )
                if cur.fetchone() is None:
                    raise ValueError("Yetersiz bakiye!")

                cur.execute("UPDATE sessions SET payment_status = 'PAID' WHERE session_id = %s", (session_id,))
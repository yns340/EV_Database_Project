"""Sample fallback data used ONLY when previewing the UI in `DEMO STUB` mode before DB setup."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import math

NOW = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
TODAY = NOW.date()

DEMO_STATIONS = [
    {"station_id": 1, "name": "Ankara - Söğütözü Hub", "city": "Ankara", "address": "Dumlupınar Bulvarı No: 142", "status": "ACTIVE"},
    {"station_id": 2, "name": "Ankara - Çayyolu Solar Plaza", "city": "Ankara", "address": "Park Caddesi No: 38", "status": "ACTIVE"},
    {"station_id": 3, "name": "İstanbul - Ataşehir FastCharge", "city": "İstanbul", "address": "Ihlamur Bulvarı No: 19", "status": "ACTIVE"},
]

DEMO_CHARGERS = [
    {"charger_id": 1, "code": "ANK1-C01", "station_id": 1, "station_name": "Ankara - Söğütözü Hub", "city": "Ankara", "model": "ABB Terra 180", "connector_type": "CCS2", "power_kw": 180.0, "cost_per_kwh": 8.75, "status": "AVAILABLE", "maintenance_interval_days": 90, "last_maintenance_date": TODAY - timedelta(days=30), "next_maintenance_date": TODAY + timedelta(days=60), "active_session_id": None, "active_vehicle_plate": None, "next_reservation_start": NOW + timedelta(hours=2)},
    {"charger_id": 2, "code": "ANK1-C02", "station_id": 1, "station_name": "Ankara - Söğütözü Hub", "city": "Ankara", "model": "Siemens Sicharge D", "connector_type": "CCS2", "power_kw": 240.0, "cost_per_kwh": 9.25, "status": "OCCUPIED", "maintenance_interval_days": 90, "last_maintenance_date": TODAY - timedelta(days=40), "next_maintenance_date": TODAY + timedelta(days=50), "active_session_id": 101, "active_vehicle_plate": "06 TGH 101", "next_reservation_start": None},
    {"charger_id": 3, "code": "ANK2-C01", "station_id": 2, "station_name": "Ankara - Çayyolu Solar Plaza", "city": "Ankara", "model": "Vestel EVC04 AC", "connector_type": "TYPE2", "power_kw": 22.0, "cost_per_kwh": 6.50, "status": "MAINTENANCE", "maintenance_interval_days": 90, "last_maintenance_date": TODAY - timedelta(days=98), "next_maintenance_date": TODAY - timedelta(days=8), "active_session_id": None, "active_vehicle_plate": None, "next_reservation_start": None},
]


def demo_daily_revenue() -> list[dict]:
    rows = []
    for d in range(14, -1, -1):
        day = TODAY - timedelta(days=d)
        for st in DEMO_STATIONS:
            sessions = 10 + ((d * 3 + st["station_id"] * 5) % 14)
            kwh = round(sessions * 34.5, 2)
            rows.append(
                {
                    "station_id": st["station_id"],
                    "station_name": st["name"],
                    "city": st["city"],
                    "revenue_date": day,
                    "session_count": sessions,
                    "total_kwh": Decimal(str(kwh)),
                    "renewable_kwh": Decimal(str(round(kwh * 0.28, 2))),
                    "total_revenue": Decimal(str(round(kwh * 8.75, 2))),
                }
            )
    return rows


def demo_busiest_hours() -> list[dict]:
    rows = []
    for dow in range(1, 8):
        for hr in range(24):
            peak = 18 if hr in {8, 9, 18, 19} else (9 if 10 <= hr <= 17 else 2)
            cnt = max(1, peak - (3 if dow >= 6 else 0) + ((dow + hr) % 4))
            rows.append(
                {
                    "iso_day_of_week": dow,
                    "hour_of_day": hr,
                    "session_count": cnt,
                    "avg_duration_minutes": Decimal("41.5"),
                    "total_kwh": Decimal(str(cnt * 36)),
                }
            )
    return rows


def demo_overdue_maintenance() -> list[dict]:
    return [
        {
            "task_id": 1,
            "station_id": 2,
            "station_name": "Ankara - Çayyolu Solar Plaza",
            "charger_id": 3,
            "charger_code": "ANK2-C01",
            "charger_model": "Vestel EVC04 AC",
            "task_type": "INSPECTION",
            "due_date": TODAY - timedelta(days=5),
            "days_overdue": 5,
            "task_status": "SCHEDULED",
            "assigned_staff_id": 2,
            "assigned_staff_name": "Demo Staff (Ankara Station)",
            "description": "Overdue connector thermal sensor inspection",
        }
    ]


def demo_solar_and_battery_series() -> tuple[list[dict], list[dict]]:
    solar, bat = [], []
    lvl = 140.0
    for h in range(48, 0, -1):
        ts = NOW - timedelta(hours=h)
        out = round(80.0 * math.sin(math.pi * (ts.hour - 6) / 13.0), 2) if 6 <= ts.hour <= 19 else 0.0
        out = max(0.0, out)
        solar.append({"recorded_at": ts, "station_name": "Ankara - Söğütözü Hub", "panel_code": "ANK1-SOL01", "output_kw": out, "energy_kwh": out})
        lvl = min(250.0, max(45.0, lvl + out * 0.2 - (12.0 if 17 <= ts.hour <= 21 else 3.5)))
        bat.append({"recorded_at": ts, "station_name": "Ankara - Söğütözü Hub", "battery_code": "ANK1-BAT01", "capacity_kwh": 250.0, "charge_level_kwh": round(lvl, 2), "status": "CHARGING" if out > 20 else "DISCHARGING"})
    return solar, bat

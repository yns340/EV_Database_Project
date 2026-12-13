"""User-friendly HTML table renderer with readable column aliases, crisp cell borders, and status badges."""

from datetime import date, datetime
from decimal import Decimal
import html
from typing import Any, Sequence

import pandas as pd
import streamlit as st

from app.components.feedback import render_empty_state

COLUMN_LABELS: dict[str, str] = {
    # Stations & Chargers
    "station_id": "Station ID",
    "station_name": "Station Name",
    "name": "Name",
    "city": "City",
    "address": "Address",
    "opened_at": "Opened Date",
    "charger_id": "Charger ID",
    "charger_code": "Charger Code",
    "code": "Code",
    "model": "Model",
    "charger_model": "Charger Model",
    "connector_type": "Connector Type",
    "power_kw": "Power (kW)",
    "cost_per_kwh": "Tariff (TRY/kWh)",
    "applied_tariff": "Applied Tariff (TRY/kWh)",
    "maintenance_interval_days": "Maint. Interval (Days)",
    "last_maintenance_date": "Last Maintenance",
    "next_maintenance_date": "Next Maintenance",
    # Users, Staff, Customers, Vehicles
    "user_id": "User ID",
    "customer_id": "Customer ID",
    "customer_name": "Customer Name",
    "full_name": "Full Name",
    "email": "Email",
    "phone": "Phone",
    "role": "Role",
    "is_active": "Account Status",
    "job_title": "Job Title",
    "hire_date": "Hire Date",
    "staff_id": "Staff ID",
    "assigned_staff_id": "Staff ID",
    "assigned_staff_name": "Assigned Technician",
    "owner_name": "Owner",
    "owner_email": "Owner Email",
    "vehicle_id": "Vehicle ID",
    "vehicle_count": "Vehicles",
    "license_plate": "License Plate",
    "active_vehicle_plate": "Active Vehicle",
    "battery_capacity_kwh": "Battery Capacity (kWh)",
    # Reservations & Sessions
    "reservation_id": "Reservation ID",
    "reserved_start": "Reserved Start",
    "reserved_end": "Reserved End",
    "session_id": "Session ID",
    "active_session_id": "Active Session",
    "active_session_start": "Session Started",
    "start_time": "Start Time",
    "end_time": "End Time",
    "duration_minutes": "Duration (min)",
    "avg_duration_minutes": "Avg Duration (min)",
    "energy_kwh": "Energy (kWh)",
    "solar_battery_kwh": "Solar/Battery (kWh)",
    "total_kwh": "Total Energy (kWh)",
    "renewable_kwh": "Renewable Energy (kWh)",
    "total_cost": "Total Cost (TRY)",
    "total_revenue": "Total Revenue (TRY)",
    "session_count": "Sessions",
    "total_sessions": "Total Sessions",
    "revenue_date": "Date",
    "revenue_month": "Month",
    "payment_status": "Payment Status",
    # Invoices & Wallet
    "invoice_id": "Invoice ID",
    "invoice_no": "Invoice No",
    "issued_at": "Issued At",
    "txn_id": "Transaction ID",
    "txn_type": "Transaction Type",
    "amount": "Amount (TRY)",
    "balance": "Balance (TRY)",
    "current_balance": "Current Balance (TRY)",
    "balance_after": "Balance After (TRY)",
    "note": "Note",
    # Maintenance
    "task_id": "Task ID",
    "task_type": "Task Type",
    "task_status": "Task Status",
    "due_date": "Due Date",
    "scheduled_date": "Scheduled Date",
    "days_overdue": "Days Overdue",
    "priority_level": "Priority",
    "started_at": "Started At",
    "completed_at": "Completed At",
    "description": "Description",
    # Energy Assets
    "panel_id": "Panel ID",
    "panel_code": "Panel Code",
    "battery_id": "Battery ID",
    "battery_code": "Battery Code",
    "capacity_kw": "Capacity (kW)",
    "current_output_kw": "Current Output (kW)",
    "output_kw": "Output (kW)",
    "capacity_kwh": "Capacity (kWh)",
    "current_charge_kwh": "Current Charge (kWh)",
    "charge_level_kwh": "Charge Level (kWh)",
    "installed_at": "Installed Date",
    "recorded_at": "Recorded At",
    "updated_at": "Updated At",
    "created_at": "Created At",
    "last_login_at": "Last Login",
    "status": "Status",
    # Data Dictionary
    "table_name": "Table Name",
    "table_type": "Table Type",
    "table_comment": "Description",
    "view_name": "View Name",
    "index_name": "Index Name",
    "index_definition": "Index Definition",
    "constraint_name": "Constraint Name",
    "constraint_type": "Constraint Type",
}

_STATUS_BADGE_MAP: dict[str, str] = {
    "PAID": "ev-badge-green",
    "AVAILABLE": "ev-badge-green",
    "ACTIVE": "ev-badge-green",
    "DONE": "ev-badge-green",
    "COMPLETED": "ev-badge-green",
    "CONFIRMED": "ev-badge-green",
    "NORMAL": "ev-badge-green",
    "TOP_UP": "ev-badge-green",
    "OCCUPIED": "ev-badge-blue",
    "IN_PROGRESS": "ev-badge-blue",
    "CHARGING": "ev-badge-blue",
    "SCHEDULED": "ev-badge-amber",
    "PENDING": "ev-badge-amber",
    "MAINTENANCE": "ev-badge-amber",
    "DISCHARGING": "ev-badge-amber",
    "SESSION_PAYMENT": "ev-badge-amber",
    "FAILED": "ev-badge-red",
    "HIGH": "ev-badge-red",
    "OUT_OF_SERVICE": "ev-badge-red",
    "OFFLINE": "ev-badge-red",
    "CANCELLED": "ev-badge-gray",
    "INACTIVE": "ev-badge-gray",
    "IDLE": "ev-badge-gray",
    "NO_SHOW": "ev-badge-gray",
}

_BADGE_COLUMNS = {
    "status",
    "payment_status",
    "task_status",
    "priority_level",
    "txn_type",
    "role",
}


def friendly_column_name(col: str) -> str:
    if col in COLUMN_LABELS:
        return COLUMN_LABELS[col]
    return col.replace("_", " ").title()


def _format_cell(col: str, val: Any) -> str:
    if val is None:
        return '<span style="color:#94A3B8;">—</span>'
    try:
        if pd.isna(val):
            return '<span style="color:#94A3B8;">—</span>'
    except (TypeError, ValueError):
        pass

    if isinstance(val, bool):
        if val:
            return '<span class="ev-badge ev-badge-green">Active</span>'
        return '<span class="ev-badge ev-badge-red">Inactive</span>'

    if isinstance(val, pd.Timestamp):
        if val.hour == 0 and val.minute == 0 and val.second == 0 and col.endswith("date"):
            return html.escape(val.strftime("%Y-%m-%d"))
        return html.escape(val.strftime("%Y-%m-%d %H:%M"))

    if isinstance(val, datetime):
        return html.escape(val.strftime("%Y-%m-%d %H:%M"))

    if isinstance(val, date):
        return html.escape(val.strftime("%Y-%m-%d"))

    if isinstance(val, Decimal):
        if col in {"cost_per_kwh", "applied_tariff"}:
            return html.escape(f"{val:,.4f}".rstrip("0").rstrip("."))
        return html.escape(f"{val:,.2f}")

    if isinstance(val, float):
        if col in {"cost_per_kwh", "applied_tariff"}:
            return html.escape(f"{val:,.4f}".rstrip("0").rstrip("."))
        return html.escape(f"{val:,.2f}")

    text = str(val)
    if col in _BADGE_COLUMNS and text in _STATUS_BADGE_MAP:
        css = _STATUS_BADGE_MAP[text]
        label = text.replace("_", " ").title()
        return f'<span class="ev-badge {css}">{html.escape(label)}</span>'

    if col == "role":
        return f'<span class="ev-badge ev-badge-blue">{html.escape(text)}</span>'

    return html.escape(text)


def render_styled_table(
    rows: Sequence[dict[str, Any]] | pd.DataFrame,
    *,
    empty_message: str = "No records found.",
    empty_subtitle: str = "Try adjusting your filters or create a new record.",
) -> None:
    """Render a bordered, user-friendly HTML table with readable column headers."""
    if isinstance(rows, pd.DataFrame):
        if rows.empty:
            render_empty_state(empty_message, empty_subtitle)
            return
        columns = list(rows.columns)
        records = rows.to_dict(orient="records")
    else:
        if not rows:
            render_empty_state(empty_message, empty_subtitle)
            return
        columns = list(rows[0].keys())
        records = list(rows)

    header_cells = "".join(f"<th>{html.escape(friendly_column_name(c))}</th>" for c in columns)
    body_rows: list[str] = []
    for row in records:
        tds = "".join(f"<td>{_format_cell(c, row.get(c))}</td>" for c in columns)
        body_rows.append(f"<tr>{tds}</tr>")

    table_html = (
        '<div class="ev-table-wrap">'
        '<table class="ev-table">'
        f"<thead><tr>{header_cells}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
        "</div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)

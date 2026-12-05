"""Unit tests verifying service-layer RBAC enforcement across all services."""

from datetime import date
import pytest

from backend.models import ChargerStatus, ConnectorType, CurrentUser, Role
from backend.security import AuthorizationError
from backend.services import (
    charger_service,
    maintenance_service,
    station_service,
    user_service,
    vehicle_service,
)

STAFF_USER = CurrentUser(
    user_id=2,
    email="staff@ev.local",
    full_name="Staff User",
    role=Role.STAFF,
)

CUSTOMER_USER = CurrentUser(
    user_id=3,
    email="customer@ev.local",
    full_name="Customer User",
    role=Role.CUSTOMER,
)


def test_staff_cannot_manage_tariffs_or_create_chargers():
    with pytest.raises(AuthorizationError):
        charger_service.create_charger(
            STAFF_USER,
            station_id=1,
            code="ANK1-C99",
            model="ABB",
            connector_type=ConnectorType.CCS2,
            power_kw=180.0,
            cost_per_kwh=8.5,
        )

    with pytest.raises(AuthorizationError):
        charger_service.update_charger_tariff_and_specs(
            STAFF_USER,
            1,
            model="ABB",
            connector_type=ConnectorType.CCS2,
            power_kw=180.0,
            cost_per_kwh=1.0,
            maintenance_interval_days=90,
        )


def test_customer_cannot_change_charger_status_or_search_customers():
    with pytest.raises(AuthorizationError):
        charger_service.set_charger_status(CUSTOMER_USER, 1, ChargerStatus.OUT_OF_SERVICE)

    with pytest.raises(AuthorizationError):
        vehicle_service.search_customers(CUSTOMER_USER)


def test_staff_cannot_create_users_stations_or_maintenance_tasks():
    with pytest.raises(AuthorizationError):
        user_service.create_staff_or_admin(
            STAFF_USER,
            full_name="New Staff",
            email="new@ev.local",
            plain_password="Password123!",
            role=Role.STAFF,
        )

    with pytest.raises(AuthorizationError):
        station_service.create_station(STAFF_USER, name="Test Station", city="Ankara")

    with pytest.raises(AuthorizationError):
        maintenance_service.create_task(
            STAFF_USER,
            charger_id=1,
            task_type="ROUTINE",
            scheduled_date=date.today(),
        )

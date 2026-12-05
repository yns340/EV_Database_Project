"""Domain enums and shared data models (Schema v2 contract)."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Generic, TypeVar

T = TypeVar("T")


class Role(StrEnum):
    ADMIN = "ADMIN"
    STAFF = "STAFF"
    CUSTOMER = "CUSTOMER"


class ConnectorType(StrEnum):
    TYPE2 = "TYPE2"
    CCS2 = "CCS2"
    CHADEMO = "CHADEMO"
    GBT = "GBT"


class StationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class ChargerStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    OCCUPIED = "OCCUPIED"
    MAINTENANCE = "MAINTENANCE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"


class ReservationStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    NO_SHOW = "NO_SHOW"


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"
    FAILED = "FAILED"


class BalanceTxnType(StrEnum):
    TOP_UP = "TOP_UP"
    SESSION_PAYMENT = "SESSION_PAYMENT"
    REFUND = "REFUND"
    ADJUSTMENT = "ADJUSTMENT"


class MaintenanceType(StrEnum):
    ROUTINE = "ROUTINE"
    REPAIR = "REPAIR"
    INSPECTION = "INSPECTION"


class MaintenanceStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class CurrentUser:
    """Authenticated user stored in session state and passed to all services."""

    user_id: int
    email: str
    full_name: str
    role: Role
    is_active: bool = True
    station_id: int | None = None
    balance: Decimal | None = None
    is_demo: bool = False


@dataclass(frozen=True)
class PageResult(Generic[T]):
    """Paginated SQL query result with total row count before LIMIT/OFFSET."""

    rows: list[T]
    total_count: int
    limit: int
    offset: int
    rendered_sql: str | None = None

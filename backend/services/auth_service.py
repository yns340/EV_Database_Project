"""Authentication and customer self-registration service."""

from decimal import Decimal

import psycopg

from backend.db import get_auth_connection
from backend.models import CurrentUser, Role
from backend.security import (
    AuthenticationError,
    hash_password,
    require_role,
    verify_password,
)


def login(email: str, plain_password: str) -> CurrentUser:
    """Authenticate any user (`ADMIN`, `STAFF`, `CUSTOMER`) against `users`."""
    normalized_email = email.strip().lower()
    if not normalized_email or not plain_password:
        raise AuthenticationError("Email and password are required.")

    with get_auth_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT u.user_id,
                           u.email,
                           u.full_name,
                           u.password_hash,
                           u.role,
                           u.is_active,
                           s.station_id,
                           c.balance
                    FROM   users u
                    LEFT JOIN staff s     ON (s.staff_id = u.user_id)
                    LEFT JOIN customers c ON (c.customer_id = u.user_id)
                    WHERE  LOWER(u.email) = %s
                    """,
                    (normalized_email,),
                )
                row = cur.fetchone()
                if row is None or not verify_password(plain_password, row["password_hash"]):
                    raise AuthenticationError("Invalid email or password.")
                if not row["is_active"]:
                    raise AuthenticationError("This account has been deactivated.")

                cur.execute(
                    "UPDATE users SET last_login_at = CURRENT_TIMESTAMP WHERE user_id = %s",
                    (row["user_id"],),
                )

    return CurrentUser(
        user_id=int(row["user_id"]),
        email=row["email"],
        full_name=row["full_name"],
        role=Role(row["role"]),
        is_active=bool(row["is_active"]),
        station_id=row["station_id"],
        balance=Decimal(row["balance"]) if row["balance"] is not None else None,
    )


def register_customer(
    full_name: str,
    email: str,
    phone: str | None,
    plain_password: str,
) -> CurrentUser:
    """Register a new `CUSTOMER` atomically in `users` + `customers`."""
    clean_name = full_name.strip()
    clean_email = email.strip().lower()
    clean_phone = phone.strip() if phone and phone.strip() else None

    if not clean_name:
        raise ValueError("Full name is required.")
    if "@" not in clean_email:
        raise ValueError("A valid email address is required.")

    pw_hash = hash_password(plain_password)

    try:
        with get_auth_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO users (email, password_hash, full_name, role)
                        VALUES (%s, %s, %s, 'CUSTOMER')
                        RETURNING user_id
                        """,
                        (clean_email, pw_hash, clean_name),
                    )
                    user_id = int(cur.fetchone()["user_id"])

                    cur.execute(
                        """
                        INSERT INTO customers (customer_id, phone, balance)
                        VALUES (%s, %s, 0.00)
                        """,
                        (user_id, clean_phone),
                    )
    except psycopg.errors.UniqueViolation as exc:
        raise ValueError("An account with this email already exists.") from exc

    return CurrentUser(
        user_id=user_id,
        email=clean_email,
        full_name=clean_name,
        role=Role.CUSTOMER,
        is_active=True,
        balance=Decimal("0.00"),
    )


def change_password(user: CurrentUser, current_password: str, new_password: str) -> None:
    """Update the authenticated user's own password after verifying `current_password`."""
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    new_hash = hash_password(new_password)

    with get_auth_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT password_hash FROM users WHERE user_id = %s",
                    (user.user_id,),
                )
                row = cur.fetchone()
                if row is None or not verify_password(current_password, row["password_hash"]):
                    raise AuthenticationError("Current password is incorrect.")

                cur.execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s",
                    (new_hash, user.user_id),
                )

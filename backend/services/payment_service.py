"""Wallet top-ups, atomic session payment transactions (`FOR UPDATE`), and invoice/ledger queries."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Sequence

from backend.db import user_transaction
from backend.models import CurrentUser, PageResult, Role
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import require_role
from backend.services.session_service import finish_session

WALLET_SORTABLE_COLUMNS = {
    "created_at": "bt.created_at",
    "amount": "bt.amount",
}

INVOICE_SORTABLE_COLUMNS = {
    "issued_at": "inv.issued_at",
    "amount": "inv.amount",
}


def pay_session(user: CurrentUser, session_id: int) -> bool:
    """Deduct session cost from customer wallet in an atomic transaction (`SELECT ... FOR UPDATE`).

    Returns True when PAID, or False when balance is insufficient (setting `payment_status = 'FAILED'`
    without rolling back the finished session or its invoice).
    """
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)

    with user_transaction(user) as cur:
        cur.execute(
            """
            SELECT customer_id, end_time, total_cost, payment_status
            FROM   sessions
            WHERE  session_id = %s
            FOR UPDATE
            """,
            (session_id,),
        )
        sess = cur.fetchone()
        if sess is None:
            raise ValueError(f"Session {session_id} not found.")

        customer_id = int(sess["customer_id"])
        if user.role == Role.CUSTOMER and customer_id != user.user_id:
            raise ValueError("Customers can only pay for their own sessions.")
        if sess["end_time"] is None or sess["total_cost"] is None:
            raise ValueError(f"Session {session_id} must be finished before payment.")
        if sess["payment_status"] == "PAID":
            return True

        total_cost = Decimal(sess["total_cost"])
        if total_cost == Decimal("0.00"):
            cur.execute(
                "UPDATE sessions SET payment_status = 'PAID' WHERE session_id = %s",
                (session_id,),
            )
            return True

        cur.execute(
            "SELECT balance FROM customers WHERE customer_id = %s FOR UPDATE",
            (customer_id,),
        )
        cust = cur.fetchone()
        current_balance = Decimal(cust["balance"])

        if current_balance < total_cost:
            cur.execute(
                "UPDATE sessions SET payment_status = 'FAILED' WHERE session_id = %s",
                (session_id,),
            )
            return False

        new_balance = current_balance - total_cost
        cur.execute(
            "UPDATE customers SET balance = %s WHERE customer_id = %s",
            (new_balance, customer_id),
        )
        cur.execute(
            """
            INSERT INTO balance_transactions (
                customer_id, session_id, txn_type, amount, balance_after, note, created_by
            )
            VALUES (%s, %s, 'SESSION_PAYMENT', %s, %s, %s, %s)
            """,
            (
                customer_id,
                session_id,
                total_cost,
                new_balance,
                f"Charging session #{session_id}",
                user.user_id,
            ),
        )
        cur.execute(
            "UPDATE sessions SET payment_status = 'PAID' WHERE session_id = %s",
            (session_id,),
        )
        return True


def finish_and_pay_session(
    user: CurrentUser,
    session_id: int,
    *,
    energy_kwh: float,
    solar_battery_kwh: float = 0.0,
) -> bool:
    """Execute Step 1 (`finish_session`) and Step 2 (`pay_session`) as two sequential transactions."""
    finish_session(
        user,
        session_id,
        energy_kwh=energy_kwh,
        solar_battery_kwh=solar_battery_kwh,
    )
    return pay_session(user, session_id)


def top_up_balance(
    user: CurrentUser,
    *,
    amount: float,
    customer_id: int | None = None,
    note: str = "Wallet top-up",
) -> None:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)
    if amount <= 0:
        raise ValueError("Top-up amount must be greater than zero.")

    target_customer = user.user_id if user.role == Role.CUSTOMER else (customer_id or user.user_id)
    dec_amount = Decimal(str(round(amount, 2)))

    with user_transaction(user) as cur:
        cur.execute(
            "SELECT balance FROM customers WHERE customer_id = %s FOR UPDATE",
            (target_customer,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError(f"Customer {target_customer} not found.")

        new_balance = Decimal(row["balance"]) + dec_amount
        cur.execute(
            "UPDATE customers SET balance = %s WHERE customer_id = %s",
            (new_balance, target_customer),
        )
        cur.execute(
            """
            INSERT INTO balance_transactions (
                customer_id, session_id, txn_type, amount, balance_after, note, created_by
            )
            VALUES (%s, NULL, 'TOP_UP', %s, %s, %s, %s)
            """,
            (target_customer, dec_amount, new_balance, note, user.user_id),
        )


def search_wallet_transactions(
    user: CurrentUser,
    *,
    customer_id: int | None = None,
    txn_types: Sequence[str] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    min_amount: float | None = None,
    sort_by: str = "created_at",
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)

    wb = WhereBuilder()
    if user.role == Role.CUSTOMER:
        wb.eq("bt.customer_id", user.user_id)
    elif customer_id is not None:
        wb.eq("bt.customer_id", customer_id)

    wb.in_list("bt.txn_type", txn_types)
    wb.gte("bt.created_at", date_from)
    wb.lt("bt.created_at", date_to)
    wb.gte("bt.amount", min_amount)

    query = build_paginated_query(
        select_columns="""
            bt.txn_id,
            bt.customer_id,
            u.full_name AS customer_name,
            bt.session_id,
            bt.txn_type,
            bt.amount,
            bt.balance_after,
            bt.note,
            bt.created_at
        """,
        from_clause="balance_transactions bt JOIN users u ON (u.user_id = bt.customer_id)",
        where=wb,
        sortable_columns=WALLET_SORTABLE_COLUMNS,
        default_sort="created_at",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, include_sql=include_sql)


def search_invoices(
    user: CurrentUser,
    *,
    customer_text: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    min_amount: float | None = None,
    sort_by: str = "issued_at",
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF, Role.CUSTOMER)

    wb = WhereBuilder()
    if user.role == Role.CUSTOMER:
        wb.eq("inv.customer_id", user.user_id)

    wb.ilike_any(["inv.invoice_no", "u.full_name", "u.email"], customer_text)
    wb.gte("inv.issued_at", date_from)
    wb.lt("inv.issued_at", date_to)
    wb.gte("inv.amount", min_amount)

    query = build_paginated_query(
        select_columns="""
            inv.invoice_id,
            inv.invoice_no,
            inv.session_id,
            inv.customer_id,
            u.full_name AS customer_name,
            inv.amount,
            s.payment_status,
            inv.issued_at
        """,
        from_clause="""
            invoices inv
            JOIN sessions s ON (s.session_id = inv.session_id)
            JOIN users u    ON (u.user_id = inv.customer_id)
        """,
        where=wb,
        sortable_columns=INVOICE_SORTABLE_COLUMNS,
        default_sort="issued_at",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, include_sql=include_sql)


def list_outstanding_sessions(user: CurrentUser) -> list[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)
    with user_transaction(user) as cur:
        cur.execute("SELECT * FROM v_customer_outstanding ORDER BY end_time DESC")
        return [dict(r) for r in cur.fetchall()]

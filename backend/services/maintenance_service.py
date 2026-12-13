"""Maintenance task creation, assignment, status progression, and SQL search."""

from datetime import date
from typing import Any, Sequence

from backend.db import user_transaction
from backend.models import (
    CurrentUser,
    MaintenanceStatus,
    MaintenanceType,
    PageResult,
    Role,
)
from backend.queries.builder import (
    WhereBuilder,
    build_paginated_query,
    execute_paginated_query,
)
from backend.security import AuthorizationError, require_role

MAINTENANCE_SORTABLE_COLUMNS = {
    "scheduled_date": "mt.scheduled_date",
    "created_at": "mt.created_at",
}


def search_tasks(
    user: CurrentUser,
    *,
    station_id: int | None = None,
    assigned_staff_id: int | None = None,
    statuses: Sequence[str] | None = None,
    task_types: Sequence[str] | None = None,
    overdue_only: bool = False,
    scheduled_from: date | None = None,
    scheduled_to: date | None = None,
    search_text: str | None = None,
    sort_by: str = "scheduled_date",
    descending: bool = False,
    limit: int = 25,
    offset: int = 0,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    require_role(user, Role.ADMIN, Role.STAFF)

    wb = (
        WhereBuilder()
        .eq("ch.station_id", station_id)
        .eq("mt.assigned_staff_id", assigned_staff_id)
        .in_list("mt.status", statuses)
        .in_list("mt.task_type", task_types)
        .gte("mt.scheduled_date", scheduled_from)
        .lte("mt.scheduled_date", scheduled_to)
        .ilike_any(["ch.code", "ch.model", "COALESCE(mt.description, '')"], search_text)
    )
    if overdue_only:
        wb.add_raw("mt.status IN ('SCHEDULED', 'IN_PROGRESS') AND mt.scheduled_date < CURRENT_DATE")

    query = build_paginated_query(
        select_columns="""
            mt.task_id,
            mt.charger_id,
            ch.code AS charger_code,
            st.name AS station_name,
            mt.assigned_staff_id,
            su.full_name AS assigned_staff_name,
            mt.task_type,
            mt.description,
            mt.scheduled_date,
            mt.started_at,
            mt.completed_at,
            mt.status
        """,
        from_clause="""
            maintenance_tasks mt
            JOIN chargers ch   ON ch.charger_id = mt.charger_id
            JOIN stations st   ON st.station_id = ch.station_id
            LEFT JOIN users su ON su.user_id = mt.assigned_staff_id
        """,
        where=wb,
        sortable_columns=MAINTENANCE_SORTABLE_COLUMNS,
        default_sort="scheduled_date",
        sort_by=sort_by,
        descending=descending,
        limit=limit,
        offset=offset,
    )

    with user_transaction(user) as cur:
        return execute_paginated_query(cur, query, include_sql=include_sql)


def create_task(
    user: CurrentUser,
    *,
    charger_id: int,
    task_type: MaintenanceType | str,
    scheduled_date: date,
    description: str | None = None,
    assigned_staff_id: int | None = None,
) -> int:
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            """
            INSERT INTO maintenance_tasks (
                charger_id, assigned_staff_id, created_by, task_type, description, scheduled_date
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING task_id
            """,
            (
                charger_id,
                assigned_staff_id,
                user.user_id,
                MaintenanceType(task_type).value,
                description.strip() if description else None,
                scheduled_date,
            ),
        )
        return int(cur.fetchone()["task_id"])


def assign_task(user: CurrentUser, task_id: int, staff_id: int | None) -> None:
    require_role(user, Role.ADMIN)
    with user_transaction(user) as cur:
        cur.execute(
            "UPDATE maintenance_tasks SET assigned_staff_id = %s WHERE task_id = %s",
            (staff_id, task_id),
        )
        if cur.rowcount == 0:
            raise ValueError(f"Maintenance task {task_id} not found.")


def update_task_status(
    user: CurrentUser,
    task_id: int,
    new_status: MaintenanceStatus | str,
    *,
    notes: str | None = None,
) -> None:
    """Update task status (`STAFF` may only update tasks assigned to themselves)."""
    require_role(user, Role.ADMIN, Role.STAFF)
    target_status = MaintenanceStatus(new_status)

    with user_transaction(user) as cur:
        cur.execute(
            "SELECT assigned_staff_id, description FROM maintenance_tasks WHERE task_id = %s FOR UPDATE",
            (task_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError(f"Maintenance task {task_id} not found.")

        if user.role == Role.STAFF and row["assigned_staff_id"] != user.user_id:
            raise AuthorizationError("Staff members can only update tasks assigned to them.")

        updated_desc = notes.strip() if notes and notes.strip() else row["description"]

        if target_status == MaintenanceStatus.IN_PROGRESS:
            cur.execute(
                """
                UPDATE maintenance_tasks
                SET status = %s,
                    started_at = COALESCE(started_at, CURRENT_TIMESTAMP),
                    description = %s
                WHERE task_id = %s
                """,
                (target_status.value, updated_desc, task_id),
            )
        elif target_status == MaintenanceStatus.DONE:
            cur.execute(
                """
                UPDATE maintenance_tasks
                SET status = %s,
                    started_at = COALESCE(started_at, CURRENT_TIMESTAMP),
                    completed_at = CURRENT_TIMESTAMP,
                    description = %s
                WHERE task_id = %s
                """,
                (target_status.value, updated_desc, task_id),
            )
        else:
            cur.execute(
                """
                UPDATE maintenance_tasks
                SET status = %s,
                    description = %s
                WHERE task_id = %s
                """,
                (target_status.value, updated_desc, task_id),
            )

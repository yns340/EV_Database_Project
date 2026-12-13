"""Standard parameterized SQL WHERE / ORDER BY / pagination builder.

Uses plain SQL constructs taught in CENG454 Lectures 3, 4, and 7:
`WHERE`, `AND`, `OR`, `IN (...)`, `UPPER(col) LIKE UPPER(%s) ESCAPE '\\'`,
`SELECT COUNT(*)`, and `ORDER BY ... ASC / DESC`.
"""

from dataclasses import dataclass
from typing import Any, Sequence

import psycopg

from backend.models import PageResult


@dataclass(frozen=True)
class PaginatedSQL:
    count_sql: str
    data_sql: str
    count_params: list[Any]
    data_params: list[Any]


class WhereBuilder:
    """Collects parameterized SQL WHERE conditions using standard `%s` placeholders."""

    def __init__(self) -> None:
        self._clauses: list[str] = []
        self._params: list[Any] = []

    def add_raw(self, clause_sql: str, *params: Any) -> "WhereBuilder":
        self._clauses.append(clause_sql)
        self._params.extend(params)
        return self

    def eq(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None or value == "":
            return self
        self._clauses.append(f"{column_expr} = %s")
        self._params.append(value)
        return self

    def gte(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None:
            return self
        self._clauses.append(f"{column_expr} >= %s")
        self._params.append(value)
        return self

    def lt(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None:
            return self
        self._clauses.append(f"{column_expr} < %s")
        self._params.append(value)
        return self

    def lte(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None:
            return self
        self._clauses.append(f"{column_expr} <= %s")
        self._params.append(value)
        return self

    def in_list(self, column_expr: str, values: Sequence[Any] | None) -> "WhereBuilder":
        if not values:
            return self
        items = list(values)
        placeholders = ", ".join(["%s"] * len(items))
        self._clauses.append(f"{column_expr} IN ({placeholders})")
        self._params.extend(items)
        return self

    def ilike_any(self, column_exprs: Sequence[str], search_text: str | None) -> "WhereBuilder":
        """Case-insensitive substring search using `UPPER(col) LIKE UPPER(%s) ESCAPE '\\'` (Lectures 3 & 4)."""
        if not search_text or not search_text.strip():
            return self
        if not column_exprs:
            raise ValueError("column_exprs must not be empty.")

        escaped = (
            search_text.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        pattern = f"%{escaped}%"
        or_parts = [f"UPPER({col}) LIKE UPPER(%s) ESCAPE '\\'" for col in column_exprs]
        self._clauses.append("(" + " OR ".join(or_parts) + ")")
        self._params.extend([pattern] * len(column_exprs))
        return self

    def build(self) -> tuple[str, list[Any]]:
        if not self._clauses:
            return "", []
        return " WHERE " + " AND ".join(self._clauses), list(self._params)


def build_paginated_query(
    *,
    select_columns: str,
    from_clause: str,
    where: WhereBuilder,
    sortable_columns: dict[str, str],
    default_sort: str,
    sort_by: str | None = None,
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
) -> PaginatedSQL:
    """Build standard `SELECT COUNT(*)` and `SELECT ... ORDER BY ... LIMIT ... OFFSET ...` queries."""
    if default_sort not in sortable_columns:
        raise ValueError(f"default_sort '{default_sort}' must exist in sortable_columns.")
    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500.")
    if offset < 0:
        raise ValueError("offset must be >= 0.")

    chosen_key = sort_by if sort_by in sortable_columns else default_sort
    order_expr = sortable_columns[chosen_key]
    direction = "DESC" if descending else "ASC"

    where_clause, where_params = where.build()

    count_sql = f"SELECT COUNT(*) AS total_count FROM {from_clause}{where_clause}"
    data_sql = (
        f"SELECT {select_columns}\n"
        f"FROM {from_clause}"
        f"{where_clause}\n"
        f"ORDER BY {order_expr} {direction}\n"
        f"LIMIT %s OFFSET %s"
    )

    return PaginatedSQL(
        count_sql=count_sql,
        data_sql=data_sql,
        count_params=where_params,
        data_params=[*where_params, limit, offset],
    )


def execute_paginated_query(
    cur: psycopg.Cursor,
    query: PaginatedSQL,
    params: Any = None,
    *,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    """Execute count + page queries and return a `PageResult`."""
    cur.execute(query.count_sql, query.count_params)
    total_count = int(cur.fetchone()["total_count"])

    cur.execute(query.data_sql, query.data_params)
    rows = [dict(r) for r in cur.fetchall()]

    limit_val = int(query.data_params[-2])
    offset_val = int(query.data_params[-1])

    return PageResult(
        rows=rows,
        total_count=total_count,
        limit=limit_val,
        offset=offset_val,
        rendered_sql=query.data_sql if include_sql else None,
    )

"""Dynamic, SQL-injection-safe WHERE / ORDER BY / pagination builder (Decision D-08)."""

from typing import Any, Sequence

import psycopg
from psycopg import sql

from backend.models import PageResult


class WhereBuilder:
    """Collects constant SQL predicates and named parameters for dynamic filtering."""

    def __init__(self) -> None:
        self._clauses: list[sql.Composable] = []
        self._params: dict[str, Any] = {}
        self._counter = 0

    def _next_param(self, prefix: str = "p") -> str:
        self._counter += 1
        return f"{prefix}_{self._counter}"

    def add_raw(self, clause_template: str, **named_params: Any) -> "WhereBuilder":
        """Append a static SQL predicate string with `%(name)s` placeholders."""
        self._clauses.append(sql.SQL(clause_template))
        self._params.update(named_params)
        return self

    def eq(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None or value == "":
            return self
        key = self._next_param("eq")
        self._clauses.append(sql.SQL(f"{column_expr} = %({key})s"))
        self._params[key] = value
        return self

    def gte(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None:
            return self
        key = self._next_param("gte")
        self._clauses.append(sql.SQL(f"{column_expr} >= %({key})s"))
        self._params[key] = value
        return self

    def lt(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None:
            return self
        key = self._next_param("lt")
        self._clauses.append(sql.SQL(f"{column_expr} < %({key})s"))
        self._params[key] = value
        return self

    def lte(self, column_expr: str, value: Any | None) -> "WhereBuilder":
        if value is None:
            return self
        key = self._next_param("lte")
        self._clauses.append(sql.SQL(f"{column_expr} <= %({key})s"))
        self._params[key] = value
        return self

    def in_list(self, column_expr: str, values: Sequence[Any] | None) -> "WhereBuilder":
        if not values:
            return self
        key = self._next_param("in")
        self._clauses.append(sql.SQL(f"{column_expr} = ANY(%({key})s)"))
        self._params[key] = list(values)
        return self

    def ilike_any(self, column_exprs: Sequence[str], search_text: str | None) -> "WhereBuilder":
        """Case-insensitive substring match (`ILIKE`) across one or more columns."""
        if not search_text or not search_text.strip():
            return self
        if not column_exprs:
            raise ValueError("column_exprs must not be empty.")
        key = self._next_param("q")
        escaped = (
            search_text.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        parts = [sql.SQL(f"{col} ILIKE %({key})s ESCAPE '\\\\'") for col in column_exprs]
        self._clauses.append(sql.SQL("(") + sql.SQL(" OR ").join(parts) + sql.SQL(")"))
        self._params[key] = f"%{escaped}%"
        return self

    def build(self) -> tuple[sql.Composable, dict[str, Any]]:
        if not self._clauses:
            return sql.SQL("TRUE"), dict(self._params)
        return sql.SQL(" AND ").join(self._clauses), dict(self._params)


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
) -> tuple[sql.Composed, dict[str, Any]]:
    """Compose a parameterized `SELECT ..., COUNT(*) OVER () AS _total_count ... LIMIT/OFFSET` query."""
    if default_sort not in sortable_columns:
        raise ValueError(f"default_sort '{default_sort}' must exist in sortable_columns.")
    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500.")
    if offset < 0:
        raise ValueError("offset must be >= 0.")

    chosen_key = sort_by if sort_by in sortable_columns else default_sort
    order_expr = sortable_columns[chosen_key]
    direction = "DESC" if descending else "ASC"

    where_sql, params = where.build()
    params["_limit"] = limit
    params["_offset"] = offset

    query = sql.SQL(
        """
        SELECT {select_cols},
               COUNT(*) OVER () AS _total_count
        FROM {from_part}
        WHERE {where_part}
        ORDER BY {order_col} {direction}
        LIMIT %(_limit)s OFFSET %(_offset)s
        """
    ).format(
        select_cols=sql.SQL(select_columns),
        from_part=sql.SQL(from_clause),
        where_part=where_sql,
        order_col=sql.SQL(order_expr),
        direction=sql.SQL(direction),
    )
    return query, params


def execute_paginated_query(
    cur: psycopg.Cursor,
    query: sql.Composed,
    params: dict[str, Any],
    *,
    include_sql: bool = False,
) -> PageResult[dict[str, Any]]:
    """Execute a query produced by `build_paginated_query` and return a `PageResult`."""
    cur.execute(query, params)
    raw_rows = cur.fetchall()

    total_count = 0
    clean_rows: list[dict[str, Any]] = []
    for row in raw_rows:
        item = dict(row)
        total_count = int(item.pop("_total_count", 0))
        clean_rows.append(item)

    rendered = query.as_string(cur) if include_sql else None
    return PageResult(
        rows=clean_rows,
        total_count=total_count,
        limit=int(params["_limit"]),
        offset=int(params["_offset"]),
        rendered_sql=rendered,
    )

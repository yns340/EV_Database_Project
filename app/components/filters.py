"""Reusable pagination bar and SQL query preview expander (Feedback F2)."""

import streamlit as st


def render_pagination(key_prefix: str, total_count: int, page_size: int = 25) -> int:
    """Render Previous / Next pagination controls and return `offset`."""
    page_key = f"{key_prefix}_page"
    current_page = int(st.session_state.get(page_key, 0))
    max_page = max(0, (total_count - 1) // page_size) if total_count > 0 else 0
    current_page = min(current_page, max_page)

    start_row = current_page * page_size + 1 if total_count > 0 else 0
    end_row = min((current_page + 1) * page_size, total_count)

    col_info, col_prev, col_next = st.columns([6, 1, 1])
    col_info.caption(f"Showing **{start_row}–{end_row}** of **{total_count}** matching records")

    if col_prev.button("◀ Prev", key=f"{key_prefix}_prev", disabled=current_page <= 0):
        st.session_state[page_key] = current_page - 1
        st.rerun()
    if col_next.button("Next ▶", key=f"{key_prefix}_next", disabled=current_page >= max_page):
        st.session_state[page_key] = current_page + 1
        st.rerun()

    return current_page * page_size


def render_sql_preview(rendered_sql: str | None, *, is_admin: bool = False) -> None:
    """Optionally display the executed parameterized SQL statement during demos."""
    if is_admin and rendered_sql:
        with st.expander("Executed SQL Query (Admin Inspector)"):
            st.code(rendered_sql.strip(), language="sql")

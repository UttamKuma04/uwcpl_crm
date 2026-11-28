"""Cursor pagination, 25 per page.

Offset pagination makes Postgres walk and discard every row before the offset,
so page 400 costs 400x page 1. A keyset cursor stays flat as the table grows.

The trade-off worth naming: a cursor response has no total count (counting
would reintroduce the full scan). Screens that need totals read them from
/dashboard/summary/, which is one conditional-aggregation query.
"""

from rest_framework.pagination import CursorPagination


class StandardCursorPagination(CursorPagination):
    page_size = 25
    max_page_size = 100
    page_size_query_param = "page_size"
    cursor_query_param = "cursor"
    # Tuple ordering: created_at alone is not unique, and a non-unique cursor
    # key can skip or repeat rows at a page boundary.
    ordering = ("-created_at", "-id")

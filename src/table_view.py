"""Search and pagination for large tables (pure, no Streamlit).
MODULE: table_view
PURPOSE: The rules behind every table with more than PAGE_SIZE rows: a case-insensitive search, 25-row pages,
         the "rows X-Y of N" label and the reset to page 1 when a filter or the search changes.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Sequence, TypeVar
T = TypeVar("T")
PAGE_SIZE = 25                 # rows per page
LARGE_TABLE_ROWS = 25          # a table with more rows than this gets search, pages and a scroll container
VISIBLE_ROWS = 12              # rows visible in the scroll container before it scrolls
def is_large(n_rows: int) -> bool:
    """True when a table needs the large-table treatment (more than 25 rows)."""
    return n_rows > LARGE_TABLE_ROWS
def normalize_query(query: Optional[str]) -> str:
    """Trimmed, case-folded search text ("" for None)."""
    return " ".join(str(query or "").split()).casefold()
def matches_query(texts: Sequence[Any], query: Optional[str]) -> bool:
    """True when the query is empty or is contained, ignoring case, in any of the texts."""
    q = normalize_query(query)
    return not q or any(q in str(x).casefold() for x in texts if x is not None)
def search(items: Sequence[T], query: Optional[str], fields: Callable[[T], Sequence[Any]]) -> list[T]:
    """Items whose `fields(item)` contain the query (case-insensitive). The input order is kept."""
    return [i for i in items if matches_query(fields(i), query)]
def search_dict_rows(rows: Sequence[Mapping[str, Any]], query: Optional[str]) -> list[Mapping[str, Any]]:
    """Search over every cell of display rows (used by the generic large-table helper)."""
    return search(rows, query, lambda r: list(r.values()))
@dataclass(frozen=True)
class PageInfo:
    page: int          # 1-based, clamped into 1..pages
    pages: int         # at least 1
    total: int
    start: int         # index of the first row of the page in the full list (0-based)
    end: int           # index after the last row (exclusive)
    @property
    def first_shown(self) -> int:
        """1-based number of the first row shown, 0 for an empty table."""
        return self.start + 1 if self.total else 0
    @property
    def has_prev(self) -> bool:
        return self.page > 1
    @property
    def has_next(self) -> bool:
        return self.page < self.pages
def paginate(total: int, page: int = 1, size: int = PAGE_SIZE) -> PageInfo:
    """Bounds of `page` (clamped) for `total` rows."""
    size = max(1, int(size))
    total = max(0, int(total))
    pages = max(1, -(-total // size))
    page = min(max(1, int(page)), pages)
    start = (page - 1) * size
    return PageInfo(page, pages, total, start, min(total, start + size))
def page_slice(items: Sequence[T], page: int = 1, size: int = PAGE_SIZE) -> tuple[list[T], PageInfo]:
    """(rows of the page, page info)."""
    info = paginate(len(items), page, size)
    return list(items[info.start:info.end]), info
def range_label_values(info: PageInfo) -> dict[str, int]:
    """Values for the "rows {first}-{last} of {total}" text."""
    return {"first": info.first_shown, "last": info.end, "total": info.total}
def page_after_change(state: dict, key: str, signature: Any, requested: Optional[int] = None) -> int:
    """Page to show. A new `signature` (filters + search) resets to page 1; otherwise the requested/stored page.
    The signature and page are kept in `state` (st.session_state) under `key`."""
    sig_key, page_key = f"{key}__sig", f"{key}__page"
    if state.get(sig_key) != signature:
        state[sig_key] = signature
        state[page_key] = 1
    if requested is not None:
        state[page_key] = max(1, int(requested))
    return int(state.get(page_key, 1))

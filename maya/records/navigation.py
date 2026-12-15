"""Previous and next record links for a one-based position in a search."""

from typing import TypedDict

from starlette.requests import Request

from maya.core import api, cookie
from maya.core.dataclasses import RecordPagination
from maya.core.search_query import prepare_search_query
from maya.core.search_validation import SearchQueryError

SESSION_KEY = "record_navigation_cache"


class SearchPage(TypedDict):
    query_params: list[list[str]]
    start: int
    size: int
    total: int
    record_ids: list[str]


def _query_key(items: list) -> list[list[str]]:
    """Match the JSON representation stored in existing session cookies."""
    return [list(item) for item in items if item[0] != "start"]


def remember_search_page(request: Request, result: dict, items: list, *, start=0, size=None, total=0) -> SearchPage:
    """Store only one page of IDs, before search results are normalized for display."""
    records = result.get("result", [])
    page: SearchPage = {
        "query_params": _query_key(items),
        "start": int(result.get("start", start)),
        "size": int(result.get("size", len(records) if size is None else size)),
        "total": int(result.get("total", total)),
        "record_ids": [str(record["id"]) for record in records if record.get("id")],
    }
    request.session[SESSION_KEY] = page
    return page


async def get_record_pagination(request: Request) -> RecordPagination | None:
    try:
        position = int(request.query_params.get("search", "0"))
    except ValueError:
        return None
    if position < 1:
        return None

    search = cookie.get_search_cookie(request)
    if type(search.total) is not int or not position <= search.total <= 10000:
        return None

    # A stale or malformed search cookie must not prevent a direct record lookup.
    if any(len(pair) != 2 or not all(isinstance(part, str) for part in pair) for pair in search.query_params):
        return None
    try:
        items = prepare_search_query([(key, value) for key, value in search.query_params if key != "start"])
        size = int(dict(items).get("size", "20"))
    except (SearchQueryError, ValueError):
        return None

    pages: dict[int, list[str]] = {}
    cached = request.session.get(SESSION_KEY)
    if (
        isinstance(cached, dict)
        and cached.get("query_params") == _query_key(items)
        and cached.get("size") == size
        and isinstance(cached.get("total"), int)
        and type(cached.get("start")) is int
        and isinstance(cached.get("record_ids"), list)
    ):
        pages[cached["start"]] = cached["record_ids"]

    async def record_at(number: int) -> str | None:
        if not number:
            return None
        start = ((number - 1) // size) * size
        if start not in pages:
            result = await api.proxies_records(request, [*items, ("start", str(start))])
            try:
                page = remember_search_page(request, result, items, start=start, size=size, total=search.total)
            except (TypeError, ValueError, AttributeError):
                return None
            pages[start] = page["record_ids"] if page["start"] == start else []
        ids = pages[start]
        index = number - start - 1
        return str(ids[index]) if index < len(ids) else None

    next_page = position + 1 if position < search.total else 0
    prev_page = position - 1 if position > 1 else 0
    return RecordPagination(
        search_query_str=search.search_query_str,
        total=search.total,
        current_page=position,
        next_page=next_page,
        prev_page=prev_page,
        next_record=await record_at(next_page),
        prev_record=await record_at(prev_page),
    )

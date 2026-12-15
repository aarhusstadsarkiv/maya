"""Search, autocomplete and cursor-based ID lists."""

from urllib.parse import quote

from starlette.requests import Request

from maya.api import client
from maya.core import query
from maya.core.search_query import get_api_search_query, prepare_search_request


async def _search(items: list, *, ids_view: bool = False):
    params = get_api_search_query(items, ids_view=ids_view)
    encoded = quote(query.get_str_from_list(params))
    return await client.get_json(f"/proxy/records?params={encoded}")


async def proxies_records(request: Request, query_params_before_search: list | None = None):
    return await _search(query_params_before_search or [])


async def proxies_records_from_list(request, query_params):
    return await proxies_records(request, query_params)


async def proxies_auto_complete(request: Request, query_params: list | None = None):
    items = [*(query_params or []), ("t", request.query_params["q"])]
    query_str = query.get_str_from_list(items)
    payload = await client.get_json(f"https://aarhusiana.appspot.com/autocomplete_v3?{query_str}")
    return payload["result"]


async def proxies_view_ids(request: Request):
    items = await prepare_search_request(request, ids_view=True)
    return await proxies_view_ids_from_list(items)


async def proxies_view_ids_from_list(items: list):
    records = await _search(items, ids_view=True)
    records["status_code"] = 0
    return records

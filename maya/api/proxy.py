"""Anonymous cache policy shared by public records and resources."""

import httpx2
from starlette.exceptions import HTTPException
from starlette.requests import Request

from maya.api import client
from maya.api.errors import InvalidApiResponse
from maya.core import proxy_cache


async def get_public_proxy(request: Request, path: str, key: str):
    from maya.core.api import is_logged_in

    enabled = bool(proxy_cache.database_url) and proxy_cache.cache_lifetime(key) is not None
    use_cache = enabled and not await is_logged_in(request)
    if use_cache:
        cached = await proxy_cache.proxy_cache_get(key)
        request.state.proxy_cache = "hit" if cached is not None else "miss"
        if cached is not None:
            return cached

    try:
        data = await client.get_json(path, headers={"Accept": "application/json"})
    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(404) from None
        raise
    if not isinstance(data, dict):
        raise InvalidApiResponse("Expected an API object for a public lookup")
    if use_cache:
        await proxy_cache.proxy_cache_set(key, data)
    return data

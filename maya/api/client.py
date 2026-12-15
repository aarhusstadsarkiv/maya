"""HTTP calls using the worker's existing pool, request hooks and timing context."""

from typing import Any

import httpx2

from maya.api.errors import InvalidApiResponse, raise_openaws_exception
from maya.core import api_client
from maya.core.dynamic_settings import settings

base_url = settings["api_base_url"]


async def request(method: str, url: str, **kwargs) -> httpx2.Response:
    """Accept an API path or an explicit URL for versioned and external services."""
    if url.startswith("/"):
        url = base_url + url
    async with api_client.get_async_client() as client:
        return await client.request(method, url, **kwargs)


def decode_json(response: httpx2.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        # Never put the upstream body in a browser error or a traceback.
        raise InvalidApiResponse("Invalid JSON response from API") from None


def error_details(response: httpx2.Response) -> dict:
    data = decode_json(response)
    if not isinstance(data, dict):
        raise InvalidApiResponse("Expected an API error object")
    return data


async def request_json(method: str, url: str, *, form_errors: bool = False, **kwargs) -> Any:
    """Translate expected form errors and propagate other HTTP failures to Starlette."""
    response = await request(method, url, **kwargs)
    if form_errors and not response.is_success:
        raise_openaws_exception(response.status_code, error_details(response))
    response.raise_for_status()
    if response.status_code == 204 and method != "GET":
        return None
    return decode_json(response)


async def get_json(url: str, **kwargs) -> Any:
    return await request_json("GET", url, **kwargs)

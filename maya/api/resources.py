"""Public resource lookups."""

from maya.api.proxy import get_public_proxy
from maya.cache import resource_key
from maya.core.proxy_validation import validate_resource_path


async def proxies_get_resource(request, type: str, id: str):
    validate_resource_path(type, id)
    return await get_public_proxy(request, f"/proxy/{type}/{id}", resource_key(type, id))

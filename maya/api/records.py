"""Record lookups and batch resolution."""

import json

from starlette.requests import Request

from maya.api import client
from maya.api.proxy import get_public_proxy
from maya.cache import record_key
from maya.core.proxy_validation import validate_proxy_id


async def proxies_record_get_by_id(request: Request, record_id: str):
    validate_proxy_id(record_id)
    return await get_public_proxy(request, f"/proxy/records/{record_id}", record_key(record_id))


async def proxies_resolve(request: Request, ids=None):
    """Resolve records in the requested order, skipping absent records."""
    padded = [str(i).zfill(9) for i in (ids or [])]
    data = {"view": "record", "oasid": json.dumps(padded)}
    payload = await client.request_json("POST", "https://openaws.appspot.com/resolve_records_v2", data=data)
    order = {key: index for index, key in enumerate(dict.fromkeys(padded))}
    return sorted(payload.get("result", []), key=lambda item: order.get(item["id"], len(order)))

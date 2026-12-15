"""Read and manage relations without using the public record cache."""

from starlette.requests import Request

from maya.api import client
from maya.core.api_request import get_auth_headers
from maya.core.proxy_validation import validate_resource_path


async def proxies_get_relations(request: Request, type: str, id: str):
    validate_resource_path(type, id, allow_records=True)
    return await client.get_json(f"/proxy/{type}/{id}/relations")


async def proxies_post_relations(request: Request):
    form_data = await request.form()
    headers = get_auth_headers(request, {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    return await client.request_json("POST", "/proxy/relations", data=form_data, headers=headers, form_errors=True)


async def proxies_delete_relations(request: Request):
    rel_id = request.path_params.get("rel_id", "")
    headers = get_auth_headers(request, {"Accept": "application/json"})
    return await client.request_json("DELETE", f"/proxy/relations/{rel_id}", headers=headers, form_errors=True)

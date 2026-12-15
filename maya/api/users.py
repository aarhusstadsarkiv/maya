"""
Version-specific user adapters for the external API.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from starlette.requests import Request

from maya.api import client
from maya.core.api_client import get_api_profile
from maya.api.errors import OpenAwsException
from maya.core.api_request import get_auth_headers
from maya.core.translate import translate


class UserAdapter(ABC):
    def __init__(self, base_url: str):
        self.base_url = base_url

    @abstractmethod
    async def me(self, request: Request) -> dict:
        raise NotImplementedError


class V1UserAdapter(UserAdapter):
    async def me(self, request: Request) -> dict:
        """
        Get the current user through the v1 `/users/me` endpoint.
        """
        return await _fetch_me(request, self.base_url)


class V2UserAdapter(UserAdapter):
    async def me(self, request: Request) -> dict:
        """
        Get the current user through the v2 `/users/me` endpoint.
        """
        return await _fetch_me(request, self.base_url)


def get_user_adapter() -> UserAdapter:
    profile = get_api_profile()
    if profile.name == "v2":
        return V2UserAdapter(profile.base_url)
    return V1UserAdapter(profile.base_url)


async def _fetch_me(request: Request, base_url: str) -> dict:
    if hasattr(request.state, "me"):
        return request.state.me

    headers = get_auth_headers(request, {"Accept": "application/json"})
    url = base_url + "/users/me"

    response = await client.request("GET", url, follow_redirects=True, headers=headers)
    if response.is_success:
        request.state.me = client.decode_json(response)
        return request.state.me

    raise OpenAwsException(
        422,
        translate("You need to be logged in to view this page."),
    )


async def users_data_post(request: Request, id: str, data: dict):
    headers = get_auth_headers(request, {"Content-Type": "application/json", "Accept": "application/json"})
    return await client.request_json("POST", f"/users/{id}/data", json=data, headers=headers, form_errors=True)


async def _get_users(request: Request, path: str):
    headers = get_auth_headers(request, {"Accept": "application/json"})
    return await client.get_json(path, follow_redirects=True, headers=headers, form_errors=True)


async def users_get(request: Request, query_str: str) -> dict:
    return await _get_users(request, f"/users/?{query_str}")


async def users_permissions(request: Request) -> dict:
    return await _get_users(request, "/users/permissions")


async def user_get(request: Request) -> dict:
    return await user_get_by_uuid(request, request.path_params["uuid"])


async def user_get_by_uuid(request: Request, uuid: str) -> dict:
    return await _get_users(request, f"/users/{uuid}")


async def user_permissions_subset(request: Request):
    """
    Only a subset of permissions are editable. This function returns the editable permissions as a list.\n
     [{'name': 'read', 'grant_id': 7, 'entity_id': None}, {'name': 'hard_delete', 'grant_id': 9, 'entity_id': None}]
    """
    permissions = await users_permissions(request)
    editable_permissions: list = ["guest", "user", "researcher", "admin", "employee", "root"]
    used_permissions = [p for p in permissions if p["name"] in editable_permissions]
    used_permissions = sorted(used_permissions, key=lambda x: x["grant_id"], reverse=False)
    return used_permissions


async def users_patch_permissions(request: Request):
    """
    PATCH a user from the api
    """
    used_permissions = await user_permissions_subset(request)
    data = await request.form()

    uuid = request.path_params["uuid"]
    grant_id = data.get("grant_id", "0")

    # assert grant_id is a string. To satisfy mypy
    assert isinstance(grant_id, str)

    user_permission = [p for p in used_permissions if p["grant_id"] == int(grant_id)]
    headers = get_auth_headers(request, {"Content-Type": "application/json", "Accept": "application/json"})
    return await client.request_json("PATCH", f"/users/{uuid}/permissions", follow_redirects=True, headers=headers, json=user_permission)


async def users_delete(request: Request):
    headers = get_auth_headers(request, {"Accept": "application/json"})
    return await client.request_json("DELETE", f"/users/{request.path_params['uuid']}", headers=headers)

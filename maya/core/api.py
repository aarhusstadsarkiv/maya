"""Stable API for endpoints, site hooks and jobs.

Domain modules implement the HTTP operations. Keep authentication adapter
selection and request-local identity helpers here for existing callers.
"""

from time import time

from starlette.requests import Request

from maya.api.auth import get_auth_adapter
from maya.api.client import base_url
from maya.api.errors import raise_openaws_exception
from maya.api.mail import mail_post
from maya.api.records import proxies_record_get_by_id, proxies_resolve
from maya.api.relations import (
    proxies_delete_relations,
    proxies_get_relations,
    proxies_post_relations,
)
from maya.api.resources import proxies_get_resource
from maya.api.search import (
    proxies_auto_complete,
    proxies_records,
    proxies_records_from_list,
    proxies_view_ids,
    proxies_view_ids_from_list,
)
from maya.api.users import (
    get_user_adapter,
    user_get,
    user_get_by_uuid,
    user_permissions_subset,
    users_data_post,
    users_delete,
    users_get,
    users_patch_permissions,
    users_permissions,
)
from maya.core import api_client, user
from maya.core.api_request import get_auth_headers


__all__ = [
    "auth_forgot_password",
    "auth_login_post",
    "auth_logout",
    "auth_register_post",
    "auth_request_verify_post",
    "auth_reset_password_post",
    "auth_verify_post",
    "base_url",
    "get_auth_adapter",
    "get_auth_headers",
    "get_time_used",
    "get_user_adapter",
    "has_permission",
    "is_logged_in",
    "mail_post",
    "me_get",
    "me_permissions",
    "me_verified",
    "proxies_auto_complete",
    "proxies_delete_relations",
    "proxies_get_relations",
    "proxies_get_resource",
    "proxies_post_relations",
    "proxies_record_get_by_id",
    "proxies_records",
    "proxies_records_from_list",
    "proxies_resolve",
    "proxies_view_ids",
    "proxies_view_ids_from_list",
    "raise_openaws_exception",
    "update_request_state_me",
    "user_get",
    "user_get_by_uuid",
    "user_permissions_subset",
    "users_data_post",
    "users_delete",
    "users_get",
    "users_me_get",
    "users_patch_permissions",
    "users_permissions",
]


def get_time_used(request: Request) -> dict:
    """Combine API timings with elapsed request time."""
    return {"api_calls": api_client.get_time_used(), "total_time_request": time() - request.state.time_begin}


async def auth_login_post(request: Request):
    """
    POST an email and password to the api in order to login
    """
    return await get_auth_adapter().login(request)


async def auth_register_post(request: Request):
    """
    POST an email and password to the api in order to register a new user
    """
    return await get_auth_adapter().register(request)


async def auth_verify_post(request: Request):
    """
    POST a token to the api in order to verify an email
    """
    await get_auth_adapter().verify(request)


def auth_logout(request: Request) -> None:
    """
    Clear authentication state for the active API profile.
    """
    get_auth_adapter().logout(request)


async def users_me_get(request: Request) -> dict:
    """
    GET the current user from the api. If already found in the request state
    then return the user dict without calling the API. If not then call the API
    and store the user in the request state.
    """
    return await get_user_adapter().me(request)


def update_request_state_me(request: Request, me: dict) -> dict:
    """
    Update the request state with the current user.
    """
    request.state.me = me
    return me


async def auth_forgot_password(request: Request) -> None:
    """
    POST an email to the api in order to reset the password
    """
    await get_auth_adapter().forgot_password(request)


async def auth_reset_password_post(request: Request) -> None:
    """
    POST a new password to the api in order to reset the password
    """
    await get_auth_adapter().reset_password(request)


async def auth_request_verify_post(request: Request) -> None:
    """
    Sends an email with a token to the user. Used to verify email.
    """
    await get_auth_adapter().request_verify(request)


async def _current_user(request: Request) -> dict | None:
    """Optional identity for public pages when a session is unavailable."""
    try:
        return await users_me_get(request)
    except Exception:
        return None


async def is_logged_in(request: Request) -> bool:
    return await _current_user(request) is not None


async def me_get(request: Request) -> dict:
    return await _current_user(request) or {}


async def me_permissions(request: Request) -> list[str]:
    me = await _current_user(request)
    if not me:
        return []
    try:
        return user.permissions_from_me(me)
    except (KeyError, TypeError, ValueError):
        return []


async def me_verified(request: Request) -> bool:
    return bool((await me_get(request)).get("is_verified"))


async def has_permission(request: Request, permission: str) -> bool:
    return permission in await me_permissions(request)

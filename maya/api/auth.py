"""Authentication always uses the v1 JWT backend, including for v2 profiles."""

from starlette.requests import Request

from maya.api import client
from maya.api.errors import OpenAwsException, raise_openaws_exception
from maya.api.validation import validate_captcha, validate_passwords, validate_user_name
from maya.core.dynamic_settings import settings
from maya.core.hooks import get_hooks
from maya.core.logging import get_log
from maya.core.translate import translate

log = get_log()


class V1AuthAdapter:
    def __init__(self, base_url: str):
        self.base_url = base_url

    async def login(self, request: Request) -> dict:
        hooks = get_hooks(request=request)
        form = await request.form()
        username = str(form.get("email", ""))
        password = str(form.get("password", ""))
        if not username or not password:
            raise OpenAwsException(400, translate("Email and password are required to login."))

        headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
        log.info(f"User login attempt: email={username} backend=v1")
        response = await client.request(
            "POST", self.base_url + "/auth/jwt/login", data={"username": username, "password": password}, headers=headers
        )
        if not response.is_success:
            error = client.error_details(response)
            log.info(f"User login failed: email={username} backend=v1 status_code={response.status_code}")
            await hooks.after_login_failure(error)
            raise_openaws_exception(response.status_code, error)

        data = client.decode_json(response)
        self._store_login_state(request, data["access_token"], data["token_type"])
        log.info(f"User login success: email={username} backend=v1")
        await hooks.after_login_success(data)
        return data

    async def _post(self, path: str, data: dict, action: str, *, read_body: bool = False):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        log.info("User %s attempt: backend=v1", action)
        response = await client.request("POST", self.base_url + "/auth/" + path, json=data, headers=headers)
        if not response.is_success:
            log.info("User %s failed: backend=v1 status_code=%s", action, response.status_code)
            raise_openaws_exception(response.status_code, client.error_details(response))
        log.info("User %s success: backend=v1", action)
        if read_body:
            return client.decode_json(response)

    async def register(self, request: Request) -> dict:
        await validate_captcha(request)
        await validate_user_name(request)
        await validate_passwords(request)
        form = await request.form()
        data = {"email": str(form.get("email")), "password": str(form.get("password")), "display_name": _get_display_name(form)}
        return await self._post("register", data, "registration", read_body=True)

    async def forgot_password(self, request: Request) -> None:
        form = await request.form()
        await self._post("forgot-password", {"email": str(form.get("email"))}, "password reset request")

    async def verify(self, request: Request) -> None:
        await self._post("verify", {"token": request.path_params["token"]}, "verification")

    async def request_verify(self, request: Request) -> None:
        from maya.core.api import users_me_get

        me = await users_me_get(request)
        await self._post("request-verify-token", {"email": me["email"]}, "verification request")

    async def reset_password(self, request: Request) -> None:
        await validate_passwords(request)
        form = await request.form()
        data = {"password": str(form.get("password")), "token": request.path_params["token"]}
        await self._post("reset-password", data, "password reset")

    def logout(self, request: Request) -> None:
        log.info("User logout: backend=v1")
        _clear_auth_session(request)

    def _store_login_state(self, request: Request, access_token: str, token_type: str) -> None:
        request.session["access_token"] = access_token
        request.session["token_type"] = token_type


def get_auth_adapter() -> V1AuthAdapter:
    return V1AuthAdapter(str(settings["api_base_url"]))


def _get_display_name(form) -> str:
    first_name = str(form.get("first_name")).strip()
    last_name = str(form.get("last_name")).strip()
    return f"{first_name} {last_name}".strip()


def _clear_auth_session(request: Request) -> None:
    request.session.pop("access_token", None)
    request.session.pop("token_type", None)

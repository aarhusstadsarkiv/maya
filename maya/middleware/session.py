from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware

from maya.settings_types import Settings


def session_middleware(settings: Settings) -> Middleware:
    cookie = settings["cookie"]
    return Middleware(
        SessionMiddleware,
        session_cookie=cookie["name"],
        secret_key=settings["session_secret"],
        https_only=cookie["secure"],
        max_age=cookie["lifetime"],
        same_site=cookie["samesite"],
    )

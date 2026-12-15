import os

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from maya.core.api_error import OpenAwsException
from maya.core.logging import get_log
from maya.core.logging_context import get_request_client_ip

log = get_log()


class CSPMiddleware(BaseHTTPMiddleware):
    """
    Content Security Policy middleware.
    Adds a Content-Security-Policy header to each response.
    """

    async def dispatch(self, request: Request, call_next):
        # Set nonce on request state for use in templates
        nonce = os.urandom(16).hex()
        request.state.csp_nonce = nonce

        response = await call_next(request)

        asset_src = [
            "'self'",
            "data:",
            "https://storage.googleapis.com",
            "https://acastorage.blob.core.windows.net",
            "https://nbg1.your-objectstorage.com",
        ]

        csp_policy = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}'; "
            f"script-src-elem 'self' 'nonce-{nonce}'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            f"img-src {' '.join(asset_src)}; "
            f"media-src {' '.join(asset_src)}; "
            "font-src 'self' https://fonts.gstatic.com; "
            "connect-src 'self' https://analytics.aarhusstadsarkiv.dk;"
        )

        response.headers["Content-Security-Policy"] = csp_policy
        return response


class SameOriginMiddleware(BaseHTTPMiddleware):
    """
    Control same-origin policy for state-changing requests
    """

    def __init__(
        self,
        app,
        allowed_origins: list | None = None,
        allow_same_origin: bool = True,
        exempt_path_prefixes: list | None = None,
    ):
        super().__init__(app)
        self.allowed_origins = allowed_origins or []
        self.allow_same_origin = allow_same_origin
        self.exempt_path_prefixes = exempt_path_prefixes or []

    async def dispatch(self, request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if any(request.url.path.startswith(prefix) for prefix in self.exempt_path_prefixes):
                return await call_next(request)

            origin = request.headers.get("origin")

            try:
                if not origin or origin == "null":
                    raise OpenAwsException(403, "Forbidden. Bad Origin.")

                allowed = set(self.allowed_origins)
                if self.allow_same_origin:
                    same_origin = f"{request.url.scheme}://{request.url.netloc}"
                    allowed.add(same_origin)

                if origin not in allowed:
                    raise OpenAwsException(403, "Forbidden. Bad Origin.")
            except OpenAwsException as exc:
                extra = {
                    "client_ip": get_request_client_ip(request),
                    "error_code": exc.status_code,
                    "error_url": str(request.url),
                }
                log.warning(f"Forbidden request from origin: {origin}", extra=extra)
                return JSONResponse({"error": True, "message": exc.message}, status_code=exc.status_code)

        return await call_next(request)

"""
Custom exception handlers for the Starlette-based application.

This module defines centralized handlers for common error scenarios such as:
- 404 Not Found
- 500 Internal Server Error
- HTTP status errors raised by external API calls
- Authentication-related errors with support for both HTML and JSON responses

Each handler is responsible for logging, generating a user-friendly error page or response,
and providing relevant context to the frontend or API client.
"""

from maya.api.errors import InvalidApiResponse
from starlette.exceptions import HTTPException
from starlette.responses import RedirectResponse, JSONResponse
from starlette.requests import Request
from maya.core.templates import templates
from maya.core.context import get_context, get_error_context
from maya.core.translate import translate
from maya.core.logging import get_log
from maya.core.logging_context import get_request_client_ip
from maya.core import flash
from maya.core.auth import AuthException, AuthExceptionJSON
from maya.core.search_validation import SearchQueryError
from httpx2 import ConnectError, HTTPStatusError, TimeoutException
import traceback

HTML_404_PAGE = "404"
HTML_500_PAGE = "500"

log = get_log()


async def not_found(request: Request, exc: HTTPException):
    """
    404 Not Found error.
    """
    context_values = {
        "title": f"404 {translate('Error. Not Found')}",
        "status_code": 404,
        "human_error": "Siden du leder efter findes ikke. ",
    }

    # No need to log full exception. It's a 404
    log.warning(
        "Not found",
        extra={
            "client_ip": get_request_client_ip(request),
            "error_code": 404,
            "error_url": str(request.url),
        },
    )
    context = await get_context(request, context_values=context_values)
    return templates.TemplateResponse(request, "errors/default.html", context, status_code=404)


async def invalid_search_query(request: Request, exc: SearchQueryError):
    log.warning(
        "Invalid search query",
        extra={
            "client_ip": get_request_client_ip(request),
            "error_code": 400,
            "error_url": str(request.url),
            "exception": exc.detail,
        },
    )
    # Building the normal template context can fetch the current user from the
    # API. Reject malformed searches without making any backend requests.
    headers = {"Cache-Control": "no-store"}
    if request.url.path == "/search/json" or "ids" in request.query_params.getlist("view"):
        return JSONResponse({"error": True, "message": exc.detail}, status_code=400, headers=headers)
    context = get_error_context(
        request,
        {
            "title": f"400 {translate('Invalid search')}",
            "status_code": 400,
            "human_error": translate("The link contains invalid search information."),
        },
    )
    return templates.TemplateResponse(request, "errors/default.html", context, status_code=400, headers=headers)


def _api_failure(request: Request, exc: Exception, status: int, title: str, message: str, event: str):
    """Render upstream failures without depending on another API call."""
    log.exception(event, extra={"client_ip": get_request_client_ip(request), "error_code": status, "error_url": str(request.url)})
    context = get_error_context(
        request,
        {
            "title": title,
            "status_code": status,
            "human_error": message,
            "exc": exc,
            "exc_traceback": traceback.format_exc(),
        },
    )
    return templates.TemplateResponse(request, "errors/default.html", context, status_code=status)


async def http_status_error(request: Request, exc: HTTPStatusError):
    status = exc.response.status_code
    return _api_failure(
        request,
        exc,
        status,
        f"{status}. {translate('Error. Request Error')}",
        "Der skete en fejl, da systemet hentede data fra et API. Fejlen er blevet logget, og vi vil kigge på det hurtigst muligt.",
        "HTTP status error",
    )


async def http_connect_error(request: Request, exc: ConnectError):
    return _api_failure(
        request,
        exc,
        502,
        "502 Bad Gateway",
        "Der kunne ikke oprettes forbindelse til et API. Fejlen er blevet logget, og vi vil kigge på det hurtigst muligt.",
        "HTTP connection error",
    )


async def invalid_api_response(request: Request, exc: InvalidApiResponse):
    return _api_failure(
        request,
        exc,
        502,
        "502 Bad Gateway",
        "Systemet modtog et ugyldigt svar fra et API. Prøv igen senere.",
        "Invalid API response",
    )


async def http_timeout_error(request: Request, exc: TimeoutException):
    return _api_failure(
        request,
        exc,
        504,
        f"504. {translate('Error. Request Timeout')}",
        "Der skete en fejl, da systemet hentede data fra et API. Forespørgslen tog for lang tid og blev afbrudt. "
        "Fejlen er blevet logget, og vi vil kigge på det hurtigst muligt.",
        "HTTP timeout error",
    )


async def server_error(request: Request, exc: Exception):
    """
    Any 500 error that is not caught by the application.
    """

    exc_traceback = traceback.format_exc()
    context_values = {
        "title": f"500 {translate('Error. Server Error')}",
        "status_code": 500,
        "human_error": "Der skete en system fejl. Fejlen er blevet logget og vi vil kigge på det hurtigst muligt.",
        "exc": exc,
        "exc_traceback": exc_traceback,
    }

    extra = {
        "client_ip": get_request_client_ip(request),
        "error_code": 500,
        "error_url": str(request.url),
    }
    log.exception("Server error", extra=extra)
    context = await get_context(request, context_values=context_values)
    return templates.TemplateResponse(request, "errors/default.html", context, status_code=500)


async def auth_exception_handler(request: Request, exc: AuthException):
    """
    AuthException handler for 403 Forbidden.
    """
    flash.set_message(request, exc.message, type="error")
    return RedirectResponse(url=exc.redirect_url, status_code=302)


async def auth_exception_json_handler(request: Request, exc: AuthExceptionJSON):
    """
    AuthException handler for 403 Forbidden with JSON response.
    """
    return JSONResponse({"error": True, "message": exc.message}, status_code=401)


exception_handlers = {
    404: not_found,
    500: server_error,
    SearchQueryError: invalid_search_query,
    InvalidApiResponse: invalid_api_response,
    HTTPStatusError: http_status_error,
    ConnectError: http_connect_error,
    TimeoutException: http_timeout_error,
    AuthException: auth_exception_handler,
    AuthExceptionJSON: auth_exception_json_handler,
}

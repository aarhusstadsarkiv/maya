from starlette.middleware.base import BaseHTTPMiddleware

from maya.core.hooks import get_hooks


class BeforeResponseMiddleware(BaseHTTPMiddleware):
    """
    Apply before_response hooks to the response before sending it to the client
    """

    async def dispatch(self, request, call_next):

        response = await call_next(request)
        hooks = get_hooks(request)
        response = await hooks.before_response(response)
        return response


class NoCacheMiddleware(BaseHTTPMiddleware):
    """
    Control caching behavior based on URL patterns
    """

    async def dispatch(self, request, call_next):
        response = await call_next(request)

        path = request.url.path
        ignore_paths = ["/records", "/search"]
        for ignore_path in ignore_paths:
            if path.startswith(ignore_path):
                # Default cache. No cache directives are sent, so the browser
                # will cache the response as it sees fit.
                return response

        # cache static files for 1 year. There should be versioning on the static files
        # so they will be reloaded when version is changed
        if path.startswith("/static"):
            response.headers["Cache-Control"] = "public, max-age=31536000"
            return response

        # Ensure no cache. Do not store any part of the response in the cache
        # Will force the browser to always request a new version of the page
        response.headers["Cache-Control"] = "no-store"
        return response

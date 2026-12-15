import json
from time import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from maya.core import api, api_client
from maya.core.logging import get_log

log = get_log()


class RequestBeginMiddleware(BaseHTTPMiddleware):
    """Record the request start time for API timing logs."""

    async def dispatch(self, request: Request, call_next):
        request.state.time_begin = time()
        return await call_next(request)


class ApiLogMiddleware(BaseHTTPMiddleware):
    """
    Logs time spent on all API calls made during the request
    """

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/static"):
            return await call_next(request)

        with api_client.collect_timings():
            response = await call_next(request)
            total_response_time = api.get_time_used(request)
            log.debug(json.dumps(total_response_time, indent=4, ensure_ascii=False))
            return response

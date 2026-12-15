import json
from time import time

from starlette.middleware.base import BaseHTTPMiddleware

from maya.core.logging import get_access_log
from maya.core.logging_context import reset_client_ip, set_client_ip
from maya.middleware.challenge import VERIFY_PATH

access_log = get_access_log()


class AccessLogMiddleware(BaseHTTPMiddleware):
    """
    Log all access information for each request
    """

    async def dispatch(self, request, call_next):

        # Generate logging info from request
        method = request.method
        path = request.url.path
        query_string = request.url.query
        if path == VERIFY_PATH:
            # Verification belongs in the POST body. Do not log tokens even
            # when a client accidentally sends them in a query string.
            query_string = ""
        if query_string:
            query_string = f"?{query_string}"
        user_agent = request.headers.get("user-agent", "-")

        if request.client:
            client_ip = request.client.host
            client_port = request.client.port
        else:
            client_ip = "unknown"
            client_port = "unknown"

        client_ip_token = set_client_ip(client_ip)
        try:
            start_time = time()

            # Process the request and get the response
            response = await call_next(request)

            # Log response details after it's processed
            status_code = response.status_code
            duration = time() - start_time
            state = getattr(request, "state", None)
            cache = getattr(state, "proxy_cache", None)
            cache_fields = f" cache={cache}" if cache else ""
            outcome = getattr(state, "challenge_outcome", None)
            reason = getattr(state, "challenge_reason", None)
            challenge_fields = f" challenge={outcome}" if outcome else ""
            if outcome and reason:
                challenge_fields += f" reason={reason}"

            # Log the access information to access.log, including client IP and port
            access_log.info(
                f'{client_ip}:{client_port} - "{method} {path}{query_string}" '
                f"{status_code} {duration:.4f}s ua={json.dumps(user_agent, ensure_ascii=False)}{cache_fields}{challenge_fields}"
            )

            return response
        finally:
            reset_client_ip(client_ip_token)

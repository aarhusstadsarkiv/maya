import asyncio

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from maya.core.configuration import validate_limit
from maya.settings_types import ConcurrencyLimitSettings


class _ConcurrencyLimitRule:
    def __init__(self, config: ConcurrencyLimitSettings):
        validate_limit(config)
        self.paths = config["paths"]
        self.exclude_paths = config.get("exclude_paths", [])
        self.max_concurrency = config["max"]
        self.retry_after = config["retry_after"]
        self.active_requests = 0

    @staticmethod
    def _matches_any(path: str, patterns: list[str]) -> bool:
        for pattern in patterns:
            if pattern == "*" or pattern == path:
                return True
            if pattern.endswith("*") and path.startswith(pattern[:-1]):
                return True
        return False

    def matches(self, path: str) -> bool:
        return self._matches_any(path, self.paths) and not self._matches_any(path, self.exclude_paths)


class ConcurrencyLimitMiddleware(BaseHTTPMiddleware):
    """
    Apply independent, overlapping concurrency limits within this process.

    Exact paths, trailing wildcards such as ``/records/*``, and the global ``*``
    wildcard are supported for included and excluded paths. A request counts
    against every matching rule and is rejected when any matching rule is
    exhausted.
    """

    def __init__(self, app, limits: list[ConcurrencyLimitSettings]):
        super().__init__(app)

        if not limits:
            raise ValueError("limits must contain at least one concurrency limit")

        self._limits = [_ConcurrencyLimitRule(config) for config in limits]
        self._counter_lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next):
        matching_limits = [limit for limit in self._limits if limit.matches(request.url.path)]
        if not matching_limits:
            return await call_next(request)

        async with self._counter_lock:
            exhausted_limits = [limit for limit in matching_limits if limit.active_requests >= limit.max_concurrency]
            if exhausted_limits:
                return PlainTextResponse(
                    "Too Many Requests",
                    status_code=429,
                    headers={
                        "Retry-After": str(max(limit.retry_after for limit in exhausted_limits)),
                        "Cache-Control": "no-store",
                    },
                )

            for limit in matching_limits:
                limit.active_requests += 1

        try:
            return await call_next(request)
        finally:
            async with self._counter_lock:
                for limit in matching_limits:
                    limit.active_requests -= 1

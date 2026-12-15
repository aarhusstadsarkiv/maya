"""Compatibility imports for sites using the original middleware module."""

from maya.core.dynamic_settings import settings
from maya.middleware import build_middleware
from maya.middleware.access_log import AccessLogMiddleware, access_log
from maya.middleware.challenge import SearchChallengeMiddleware, VERIFY_PATH
from maya.middleware.concurrency import ConcurrencyLimitMiddleware
from maya.middleware.request import ApiLogMiddleware, RequestBeginMiddleware, log
from maya.middleware.response import BeforeResponseMiddleware, NoCacheMiddleware
from maya.middleware.security import CSPMiddleware, SameOriginMiddleware

middleware = build_middleware(settings)

__all__ = [
    "AccessLogMiddleware",
    "ApiLogMiddleware",
    "BeforeResponseMiddleware",
    "ConcurrencyLimitMiddleware",
    "CSPMiddleware",
    "NoCacheMiddleware",
    "RequestBeginMiddleware",
    "SameOriginMiddleware",
    "SearchChallengeMiddleware",
    "VERIFY_PATH",
    "access_log",
    "log",
    "middleware",
    "build_middleware",
]

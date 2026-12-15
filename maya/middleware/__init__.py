"""Build the Starlette middleware stack in incoming request order."""

from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from maya.settings_types import Settings


def build_middleware(settings: Settings) -> list[Middleware]:
    # Standalone challenge and concurrency imports must not initialize a site.
    from maya.middleware.access_log import AccessLogMiddleware
    from maya.middleware.challenge import SearchChallengeMiddleware
    from maya.middleware.concurrency import ConcurrencyLimitMiddleware
    from maya.middleware.request import ApiLogMiddleware, RequestBeginMiddleware
    from maya.middleware.response import BeforeResponseMiddleware, NoCacheMiddleware
    from maya.middleware.security import CSPMiddleware, SameOriginMiddleware
    from maya.middleware.session import session_middleware

    # Log early responses too, and limit concurrency before issuing challenges.
    stack = [
        Middleware(AccessLogMiddleware),
        Middleware(ConcurrencyLimitMiddleware, limits=settings["concurrency_limits"]),
        Middleware(RequestBeginMiddleware),
    ]
    if settings["search_challenge_enabled"]:
        from maya.core.open_graph import challenge_head

        stack.append(
            Middleware(
                SearchChallengeMiddleware,
                secret=settings["session_secret"],
                allowed_ips=settings["search_challenge_allowed_ips"],
                trusted_crawlers=settings["record_challenge_trusted_crawlers"],
                record_head=challenge_head,
            )
        )
    if settings["log_api_calls"]:
        stack.append(Middleware(ApiLogMiddleware))

    stack.extend(
        [
            Middleware(GZipMiddleware),
            Middleware(CORSMiddleware, allow_origins=settings["cors_allow_origins"]),
            Middleware(CSPMiddleware),
            Middleware(
                SameOriginMiddleware,
                allowed_origins=settings["same_origin_allow_origins"],
                allow_same_origin=True,
                exempt_path_prefixes=settings["same_origin_exempt_path_prefixes"],
            ),
            session_middleware(settings),
            Middleware(BeforeResponseMiddleware),
            Middleware(NoCacheMiddleware),
        ]
    )
    return stack

"""Coordinate search and record verification across workers.

The record page can include metadata from the local Open Graph cache.
"""

import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import parse_qs, quote

from itsdangerous import BadData, SignatureExpired, URLSafeTimedSerializer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response

from maya.core.trusted_crawlers import crawler_names
from maya.middleware.challenge_page import DIFFICULTY, MIN_WAIT, VERIFY_PATH, challenge_page, failure_page
from maya.middleware.clearance import CLEARANCE_TTL, COOKIE, NONCE_COOKIE, RECORD_COOKIE, rejection_reason, set_cookie
from maya.middleware.exemptions import client_ip, exemption_reason, normalize_ip

RECORD_PATH = re.compile(r"/records/([^/]+)(/(?:json|html)/[^/]+)?/?")
TOKEN_TTL = 300


class _ChallengeRejected(ValueError):
    """Contains only a fixed, non-sensitive reason code."""


def record_challenge_outcome(request, outcome, reason=None):
    # AccessLogMiddleware is outside this middleware and logs this once, after
    # the final response status and duration are known. Never attach tokens.
    request.state.challenge_outcome = outcome
    request.state.challenge_reason = reason


class SearchChallengeMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        secret: str,
        allowed_ips: list[str] | None = None,
        trusted_crawlers: list[str] | None = None,
        record_head=None,
    ):
        super().__init__(app)
        if not secret or secret.strip() == "None":
            raise ValueError("Search challenge requires a persistent session_secret")
        self.challenge = URLSafeTimedSerializer(secret, salt="maya-search-challenge-v2")
        self.clearance = URLSafeTimedSerializer(secret, salt="maya-search-clearance-v2")
        self.record_clearance = URLSafeTimedSerializer(secret, salt="maya-record-clearance-v1")
        self.ip_key = hmac.digest(secret.encode(), b"maya-search-ip-v1", "sha256")
        if allowed_ips is not None and (not isinstance(allowed_ips, list) or not all(isinstance(ip, str) for ip in allowed_ips)):
            raise ValueError("search_challenge_allowed_ips must be a list of IP address strings")
        self.record_head = record_head
        self.trusted_crawlers = crawler_names([] if trusted_crawlers is None else trusted_crawlers)
        self.allowed_ips = frozenset(self.normalize_ip(ip) for ip in (allowed_ips or []))

    normalize_ip = staticmethod(normalize_ip)
    client_ip = staticmethod(client_ip)
    set_cookie = staticmethod(set_cookie)

    def ip_fingerprint(self, request):
        address = self.client_ip(request)
        if address is None:
            return None
        return hmac.new(self.ip_key, str(address).encode(), hashlib.sha256).hexdigest()

    def clearance_rejection_reason(self, request, name=COOKIE):
        cookie = request.cookies.get(name, "")
        if not cookie:
            return "missing_cookie"
        signer = self.record_clearance if name == RECORD_COOKIE else self.clearance
        return rejection_reason(cookie, signer, self.ip_fingerprint(request))

    async def dispatch(self, request, call_next):
        path = request.scope["path"]
        if path == VERIFY_PATH:
            return await self.verify(request)
        record = RECORD_PATH.fullmatch(path)
        if not record and path != "/search" and not path.startswith("/search/"):
            return await call_next(request)
        exemption = exemption_reason(
            request, self.client_ip(request), self.allowed_ips, self.trusted_crawlers, record_page=bool(record and not record[2])
        )
        reason = None if exemption else self.clearance_rejection_reason(request)
        if record and reason and RECORD_COOKIE in request.cookies:
            reason = self.clearance_rejection_reason(request, RECORD_COOKIE)
        if reason is None:
            record_challenge_outcome(request, "allowed", exemption)
            response = await call_next(request)
            response.headers["Cache-Control"] = "private, no-store"
            return response
        target = "/records/" + quote(record[1], safe="") if record else "/search"
        subpath = record[2] if record else path not in ("/search", "/search/")
        if subpath:
            record_challenge_outcome(request, "failed", reason)
            error = "record_verification_required" if record else "search_verification_required"
            return JSONResponse(
                {"error": error, "challenge_url": target},
                status_code=403,
                headers={"Cache-Control": "no-store"},
            )
        if request.method not in ("GET", "HEAD"):
            record_challenge_outcome(request, "failed", "invalid_method")
            return PlainTextResponse("Method not allowed", status_code=405, headers={"Allow": "GET, HEAD"})
        fingerprint = self.ip_fingerprint(request)
        if fingerprint is None:
            record_challenge_outcome(request, "failed", "missing_client_ip")
            return PlainTextResponse("Unable to verify client address", status_code=503, headers={"Cache-Control": "no-store"})
        nonce = request.cookies.get(NONCE_COOKIE, "")
        if len(nonce) != 32:
            nonce = secrets.token_hex(16)
        if request.url.query:
            target += "?" + request.url.query
        token = self.challenge.dumps(
            {"nonce": nonce, "target": target, "issued": time.time(), "random": secrets.token_hex(16), "ip": fingerprint}
        )
        response = await challenge_page(request, token, record[1] if record else None, self.record_head)
        self.set_cookie(response, request, NONCE_COOKIE, nonce, TOKEN_TTL)
        record_challenge_outcome(request, "issued", reason)
        return response

    async def verify(self, request):
        headers = {"Cache-Control": "no-store"}
        if request.method != "POST":
            record_challenge_outcome(request, "failed", "invalid_method")
            return PlainTextResponse("Method not allowed", status_code=405, headers={**headers, "Allow": "POST"})
        # The signed token and matching HttpOnly nonce are required even when
        # Origin is absent. Reject explicitly cross-origin submissions.
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            record_challenge_outcome(request, "failed", "invalid_origin")
            return PlainTextResponse("Forbidden", status_code=403, headers=headers)
        body = bytearray()
        try:
            async for chunk in request.stream():
                if len(body) + len(chunk) > 16384:
                    record_challenge_outcome(request, "failed", "request_too_large")
                    return PlainTextResponse("Request too large", status_code=413, headers=headers)
                body.extend(chunk)
        except ClientDisconnect:
            record_challenge_outcome(request, "failed", "client_disconnect")
            return Response(status_code=499, headers=headers)
        retry = "/search"
        try:
            fields = parse_qs(body.decode("utf-8"), max_num_fields=4)
            (token,) = fields["token"]
            (solution,) = fields["solution"]
            if not solution.isascii() or not solution.isdecimal() or len(solution) > 12:
                raise _ChallengeRejected("invalid_proof")
            data = self.challenge.loads(token, max_age=TOKEN_TTL)
            target = data["target"]
            path = target.partition("?")[0]
            record = re.fullmatch(r"/records/[^/]+", path)
            if not record and path != "/search":
                raise _ChallengeRejected("invalid_redirect")
            retry = target
            fingerprint = self.ip_fingerprint(request)
            if fingerprint is None:
                raise _ChallengeRejected("missing_client_ip")
            if not secrets.compare_digest(data["ip"], fingerprint):
                raise _ChallengeRejected("ip_mismatch")
            if not secrets.compare_digest(data["nonce"], request.cookies.get(NONCE_COOKIE, "")):
                raise _ChallengeRejected("nonce_mismatch")
            age = time.time() - data["issued"]
            if age < (0 if record else MIN_WAIT):
                raise _ChallengeRejected("too_early")
            if age > TOKEN_TTL:
                raise _ChallengeRejected("expired_challenge")
            digest = hashlib.sha256(f"{token}:{solution}".encode()).hexdigest()
            if not digest.startswith("0" * DIFFICULTY):
                raise _ChallengeRejected("invalid_proof")
        except SignatureExpired:
            return self.verification_failed(request, "expired_challenge")
        except BadData:
            return self.verification_failed(request, "invalid_signature")
        except _ChallengeRejected as exc:
            return self.verification_failed(request, str(exc), retry)
        except (ValueError, KeyError, TypeError):
            return self.verification_failed(request, "invalid_request")
        response = RedirectResponse(target, status_code=303, headers=headers)
        name, signer = (RECORD_COOKIE, self.record_clearance) if record else (COOKIE, self.clearance)
        self.set_cookie(response, request, name, signer.dumps({"ip": fingerprint}), CLEARANCE_TTL)
        record_challenge_outcome(request, "passed")
        return response

    @staticmethod
    def verification_failed(request, reason, retry="/search"):
        record_challenge_outcome(request, "failed", reason)
        return failure_page(request, retry)

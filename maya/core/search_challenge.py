"""Cheap search and record admission check; no API, database, or server-side waiting.

This discourages basic crawlers, not determined browser automation. Signed
tokens work across workers. Both tokens are bound to the client IP; a browser
nonce also prevents exchanging a solved challenge without its nonce cookie.
"""

import hashlib
import hmac
import html
import ipaddress
import re
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qs, quote

from itsdangerous import BadData, SignatureExpired, URLSafeTimedSerializer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from maya.core.trusted_crawlers import crawler_names, verified_crawler

VERIFY_PATH = "/_search-challenge"
COOKIE = "maya_search_verified"
RECORD_COOKIE = "maya_record_verified"
RECORD_PATH = re.compile(r"/records/([^/]+)(/(?:json|html)/[^/]+)?/?")
NONCE_COOKIE = "maya_search_nonce"
MIN_WAIT = 2
TOKEN_TTL = 300
CLEARANCE_TTL = 1800
DIFFICULTY = 3  # SHA-256 hexadecimal zeroes: approximately 4096 attempts.
SCRIPT = (Path(__file__).resolve().parent.parent / "static/js/search-challenge.js").read_text(encoding="utf-8")
STYLE = (Path(__file__).resolve().parent.parent / "static/css/search-challenge.css").read_text(encoding="utf-8")

MESSAGES = {
    "en": {
        "title": "Checking your browser",
        "record_wait": "The page will open automatically.",
        "record_noscript": "Enable JavaScript and cookies and reload the page.",
        "wait": "Please wait a moment before continuing to search.",
        "noscript": "JavaScript and cookies are required to search. Please enable them and reload this page.",
        "button": "Continue to search",
        "ready": "Your browser is ready. Select “Continue to search” to proceed.",
        "continuing": "Continuing to search…",
        "error": "Unable to verify this browser. Enable JavaScript and cookies, use HTTPS, and reload to try again.",
        "failed_title": "Unable to verify your browser",
        "failed": "Verification failed or expired. Enable cookies and",
        "retry": "try again",
    },
    "da": {
        "title": "Vi tjekker din browser",
        "record_wait": "Siden åbner automatisk.",
        "record_noscript": "Aktivér JavaScript og cookies, og genindlæs siden.",
        "wait": "Vent et øjeblik, før du fortsætter til søgningen.",
        "noscript": "JavaScript og cookies er nødvendige for at søge. Aktivér dem, og genindlæs siden.",
        "button": "Fortsæt til søgning",
        "ready": "Din browser er klar. Vælg “Fortsæt til søgning” for at fortsætte.",
        "continuing": "Fortsætter til søgningen…",
        "error": "Vi kunne ikke bekræfte din browser. Aktivér JavaScript og cookies, brug HTTPS, og genindlæs siden for at prøve igen.",
        "failed_title": "Vi kunne ikke bekræfte din browser",
        "failed": "Bekræftelsen mislykkedes eller er udløbet. Aktivér cookies, og",
        "retry": "prøv igen",
    },
}


def challenge_language(request):
    """Use Danish only when the browser's highest-priority language is Danish."""
    preferred, best_quality = "en", 0.0
    for entry in request.headers.get("accept-language", "").split(","):
        language, *parameters = entry.strip().lower().split(";")
        quality = 1.0
        try:
            for parameter in parameters:
                key, _, value = parameter.strip().partition("=")
                if key == "q":
                    quality = float(value)
        except ValueError:
            continue
        if language and best_quality < quality <= 1:
            preferred, best_quality = language.strip(), quality
    return "da" if preferred.split("-")[0] == "da" else "en"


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

    @staticmethod
    def normalize_ip(value):
        address = ipaddress.ip_address(value)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        return address

    def client_ip(self, request):
        # Only use the ASGI server's client address. Forwarded headers must be
        # resolved by the server using its trusted-proxy configuration.
        if request.client is None:
            return None
        try:
            return self.normalize_ip(request.client.host)
        except ValueError:
            return None

    def ip_fingerprint(self, request):
        address = self.client_ip(request)
        if address is None:
            return None
        return hmac.new(self.ip_key, str(address).encode(), hashlib.sha256).hexdigest()

    def clearance_rejection_reason(self, request, name=COOKIE):
        cookie = request.cookies.get(name, "")
        if not cookie:
            return "missing_cookie"
        try:
            fingerprint = self.ip_fingerprint(request)
            signer = self.record_clearance if name == RECORD_COOKIE else self.clearance
            data = signer.loads(cookie, max_age=CLEARANCE_TTL)
            if fingerprint is None:
                return "missing_client_ip"
            if not isinstance(data, dict) or not isinstance(data.get("ip"), str) or not data["ip"].isascii():
                return "invalid_cookie"
            if not secrets.compare_digest(data["ip"], fingerprint):
                return "ip_mismatch"
            return None
        except SignatureExpired:
            return "expired_cookie"
        except BadData:
            return "invalid_signature"

    @staticmethod
    def set_cookie(response, request, name, value, max_age):
        response.set_cookie(name, value, max_age=max_age, httponly=True, secure=request.url.scheme == "https", samesite="lax")

    async def dispatch(self, request, call_next):
        path = request.scope["path"]
        if path == VERIFY_PATH:
            return await self.verify(request)
        record = RECORD_PATH.fullmatch(path)
        if not record and path != "/search" and not path.startswith("/search/"):
            return await call_next(request)
        address = self.client_ip(request)
        exemption = None
        if address in self.allowed_ips:
            exemption = "allowlisted_ip"
        elif record and not record[2] and request.method in ("GET", "HEAD") and self.trusted_crawlers:
            crawler = verified_crawler(self.trusted_crawlers, address, request.headers.get("user-agent", ""))
            if crawler:
                exemption = f"verified_{crawler}"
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
        script_nonce = secrets.token_hex(16)
        language = challenge_language(request)
        messages = {key: html.escape(value, quote=True) for key, value in MESSAGES[language].items()}
        head = f'<title>{messages["title"]}</title>'
        wait_ms = MIN_WAIT * 1000 + 250
        button = f'<button id="continue-search" type="submit" disabled>{messages["button"]}</button>'
        if record:
            if self.record_head:
                head = await self.record_head(record[1])
            wait_ms = 0
            button = ""
            messages.update(wait=messages["record_wait"], noscript=messages["record_noscript"], ready="", continuing="")
        response = HTMLResponse(
            f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'{head}<style nonce="{script_nonce}">{STYLE}</style></head>'
            f'<body><main><h1>{messages["title"]}</h1>'
            '<div id="loader" class="loadingspinner" aria-hidden="true" hidden></div>'
            f'<p id="status" role="status" data-ready="{messages["ready"]}" '
            f'data-continuing="{messages["continuing"]}" data-error="{messages["error"]}">{messages["wait"]}</p>'
            f'<noscript>{messages["noscript"]}</noscript>'
            f'<form id="challenge" method="post" action="{VERIFY_PATH}">'
            f'<input type="hidden" name="token" value="{html.escape(token, quote=True)}">'
            '<input type="hidden" name="solution" value="">'
            f'<input type="hidden" id="difficulty" value="{DIFFICULTY}">'
            f'<input type="hidden" id="wait" value="{wait_ms}">'
            f'{button}</form>'
            f'<script nonce="{script_nonce}">{SCRIPT}</script></main></body></html>',
            headers={
                "Cache-Control": "no-store",
                "Content-Language": language,
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": (
                    f"default-src 'none'; script-src 'nonce-{script_nonce}'; style-src 'nonce-{script_nonce}'; "
                    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
                ),
            },
        )
        if not record:
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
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
        async for chunk in request.stream():
            if len(body) + len(chunk) > 16384:
                record_challenge_outcome(request, "failed", "request_too_large")
                return PlainTextResponse("Request too large", status_code=413, headers=headers)
            body.extend(chunk)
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
        language = challenge_language(request)
        messages = {key: html.escape(value, quote=True) for key, value in MESSAGES[language].items()}
        style_nonce = secrets.token_hex(16)
        return HTMLResponse(
            f'<!doctype html><html lang="{language}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{messages["failed_title"]}</title><style nonce="{style_nonce}">{STYLE}</style>'
            f'<body><main><h1>{messages["failed_title"]}</h1>'
            f'<p>{messages["failed"]} <a href="{html.escape(retry, quote=True)}">{messages["retry"]}</a>.</p></main></body></html>',
            status_code=400,
            headers={
                "Cache-Control": "no-store",
                "Content-Language": language,
                "X-Robots-Tag": "noindex, nofollow",
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": (
                    f"default-src 'none'; style-src 'nonce-{style_nonce}'; "
                    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
                ),
            },
        )

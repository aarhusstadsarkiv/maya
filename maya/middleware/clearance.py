"""Signed browser cookies shared by the search and record challenges."""

import secrets

from itsdangerous import BadData, SignatureExpired

COOKIE = "maya_search_verified"
RECORD_COOKIE = "maya_record_verified"
NONCE_COOKIE = "maya_search_nonce"
CLEARANCE_TTL = 1800


def rejection_reason(cookie, signer, fingerprint):
    try:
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


def set_cookie(response, request, name, value, max_age):
    response.set_cookie(name, value, max_age=max_age, httponly=True, secure=request.url.scheme == "https", samesite="lax")

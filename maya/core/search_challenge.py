"""Compatibility exports for the original search challenge API."""

from maya.middleware.challenge import (
    RECORD_PATH,
    TOKEN_TTL,
    SearchChallengeMiddleware,
    record_challenge_outcome,
    time,
)
from maya.middleware.challenge_page import DIFFICULTY, MESSAGES, MIN_WAIT, SCRIPT, STYLE, VERIFY_PATH, challenge_language
from maya.middleware.clearance import CLEARANCE_TTL, COOKIE, NONCE_COOKIE, RECORD_COOKIE

__all__ = [
    "CLEARANCE_TTL",
    "COOKIE",
    "DIFFICULTY",
    "MESSAGES",
    "MIN_WAIT",
    "NONCE_COOKIE",
    "RECORD_COOKIE",
    "RECORD_PATH",
    "SCRIPT",
    "STYLE",
    "SearchChallengeMiddleware",
    "TOKEN_TTL",
    "VERIFY_PATH",
    "challenge_language",
    "record_challenge_outcome",
    "time",
]

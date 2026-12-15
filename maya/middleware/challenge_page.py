"""Localized browser verification pages and their response headers."""

import html
import secrets
from pathlib import Path

from starlette.responses import HTMLResponse

VERIFY_PATH = "/_search-challenge"
MIN_WAIT = 2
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


async def challenge_page(request, token, record_id, record_head):
    script_nonce = secrets.token_hex(16)
    language = challenge_language(request)
    messages = {key: html.escape(value, quote=True) for key, value in MESSAGES[language].items()}
    head = f'<title>{messages["title"]}</title>'
    wait_ms = MIN_WAIT * 1000 + 250
    button = f'<button id="continue-search" type="submit" disabled>{messages["button"]}</button>'
    if record_id is not None:
        if record_head:
            head = await record_head(record_id)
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
        f"{button}</form>"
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
    if record_id is None:
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


def failure_page(request, retry):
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
                f"default-src 'none'; style-src 'nonce-{style_nonce}'; " "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
            ),
        },
    )

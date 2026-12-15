"""Public link previews for HTML pages and the lightweight record challenge."""

from urllib.parse import quote, urljoin, urlsplit

from maya.core.dynamic_settings import settings
from maya.core.proxy_cache import proxy_cache_get, proxy_record_cache_key
from maya.core.templates import templates
from maya.records.meta_data_record import public_record_preview
from maya.records.record_utils import meaningful_substring


def _public_image(url):
    if not isinstance(url, str) or not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    # Object storage paths need a temporary signature. Never publish signed URLs.
    if parts.query or parts.username or parts.hostname == "nbg1.your-objectstorage.com":
        return None
    if parts.scheme in ("https", "http") and parts.hostname:
        return url
    return None


def page_preview(path, title="", description="", image=None, *, canonical_base=None):
    site = settings["client_name"]
    base = settings["client_url"].rstrip("/")
    language = settings["language"].replace("-", "_")
    default_image = settings.get("open_graph_image")
    summary = description or settings.get("open_graph_description") or title or site
    return {
        "title": title or site,
        "description": meaningful_substring(summary, 200),
        "url": (canonical_base or base).rstrip("/") + quote(path),
        "site_name": site,
        "type": "website",
        "locale": {"da": "da_DK", "en": "en_US"}.get(language, language),
        "image": _public_image(image) or (urljoin(base + "/", default_image) if default_image else None),
    }


def record_preview(record_id, record):
    fields = public_record_preview(record) if record else {}
    return page_preview(f"/records/{record_id}", **fields, canonical_base=settings.get("canonical_url"))


async def challenge_head(record_id):
    # This runs before admission. Only read an existing anonymous snapshot.
    record = None
    if record_id.isascii() and record_id.isdigit():
        record = await proxy_cache_get(proxy_record_cache_key(record_id))
    preview = record_preview(record_id, record)
    return templates.env.get_template("includes/preview.html").render(open_graph=preview, challenge=True)

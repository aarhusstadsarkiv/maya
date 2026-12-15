"""Client address normalization and exceptions to browser verification."""

import ipaddress

from maya.core.trusted_crawlers import verified_crawler


def normalize_ip(value):
    address = ipaddress.ip_address(value)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address


def client_ip(request):
    # Only use the ASGI server's client address. Forwarded headers must be
    # resolved by the server using its trusted-proxy configuration.
    if request.client is None:
        return None
    try:
        return normalize_ip(request.client.host)
    except ValueError:
        return None


def exemption_reason(request, address, allowed_ips, trusted_crawlers, *, record_page):
    if address in allowed_ips:
        return "allowlisted_ip"
    if record_page and request.method in ("GET", "HEAD") and trusted_crawlers:
        crawler = verified_crawler(trusted_crawlers, address, request.headers.get("user-agent", ""))
        if crawler:
            return f"verified_{crawler}"
    return None

"""Verify record crawlers using locally cached, provider-specific IP ranges."""

import ipaddress
import json
import re
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx2

from maya.core.paths import get_data_dir_path

SOURCES = {
    "googlebot": "https://developers.google.com/static/crawling/ipranges/common-crawlers.json",
    "bingbot": "https://www.bing.com/toolbox/bingbot.json",
}
AGENTS = {
    "googlebot": re.compile(r"(?:^|[\s(;])(?:Googlebot|Google-InspectionTool)/\d", re.I),
    "bingbot": re.compile(r"(?:^|[\s(;])bingbot/\d", re.I),
}


def crawler_names(names):
    if not isinstance(names, list) or any(not isinstance(name, str) or name not in SOURCES for name in names):
        raise ValueError("record_challenge_trusted_crawlers must be a list containing googlebot or bingbot")
    return tuple(dict.fromkeys(names))


def _networks(content):
    data = json.loads(content)
    if not isinstance(data, dict) or not isinstance(data.get("prefixes"), list) or not data["prefixes"]:
        raise ValueError("Missing or empty crawler prefixes")
    networks = []
    for item in data["prefixes"]:
        if not isinstance(item, dict) or len(item) != 1:
            raise ValueError("Invalid crawler prefix")
        key, value = next(iter(item.items()))
        if not isinstance(value, str) or "/" not in value:
            raise ValueError("Expected a CIDR prefix")
        network = ipaddress.ip_network(value)
        if key != f"ipv{network.version}Prefix" or not network.prefixlen:
            raise ValueError("Invalid crawler network")
        networks.append(network)
    return networks


def _path(name):
    return Path(get_data_dir_path("crawlers", f"{name}.json"))


def update_ranges(name):
    response = httpx2.get(SOURCES[name], timeout=15)
    response.raise_for_status()
    networks = _networks(response.content)
    path = _path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish only complete, validated files. Workers may run as a different user.
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as tmp:
        tmp.write(response.content)
        tmp.close()
        Path(tmp.name).chmod(0o644)
        Path(tmp.name).replace(path)
    return len(networks)


@lru_cache(maxsize=8)
def _load_ranges(path, inode, modified_ns):
    # Atomic replacement changes the cache key for every running worker.
    return _networks(path.read_bytes())


def verified_crawler(names, address, user_agent):
    if address is None:
        return None
    for name in names:
        if not AGENTS[name].search(user_agent):
            continue
        path = _path(name)
        try:
            stat = path.stat()
            networks = _load_ranges(path, stat.st_ino, stat.st_mtime_ns)
        except (OSError, ValueError):
            continue
        if any(address in network for network in networks):
            return name
    return None

"""Public proxy cache configuration and persistent key formats."""

from dataclasses import dataclass

RECORD_PREFIX = "proxy_record:"
RESOURCE_PREFIX = "proxy_resource:"


def record_key(record_id: str) -> str:
    return RECORD_PREFIX + record_id


def resource_key(resource_type: str, resource_id: str) -> str:
    return f"{RESOURCE_PREFIX}{resource_type}:{resource_id}"


@dataclass(frozen=True)
class CacheConfig:
    database: str
    dedicated: bool
    records: int | None
    resources: int | None

    @classmethod
    def from_settings(cls, settings):
        databases = settings.get("sqlite3", {})
        options = settings.get("cache", {})
        if not isinstance(options, dict) or not isinstance(options.get("enabled", True), bool):
            raise ValueError("cache must be a mapping with an optional boolean enabled flag")
        database = options.get("database", databases.get("cache", databases.get("default", "")))
        if not isinstance(database, str):
            raise ValueError("cache.database must be a file path")
        records = options.get("records", settings.get("proxy_cache_expire"))
        resources = options.get("resources")
        for name, ttl in (("records", records), ("resources", resources)):
            if ttl is not None and (type(ttl) is not int or ttl < 0):
                raise ValueError(f"cache.{name} must be a non-negative number of seconds or null")
        if not options.get("enabled", True):
            records = resources = None
        return cls(database, database != databases.get("default"), records, resources)

import json
import sqlite3
import time
import typing
from pathlib import Path

from maya.core.dynamic_settings import settings
from maya.core.logging import get_log
from maya.database.cache import DatabaseCache
from maya.database.utils import DatabaseConnection


def _get_proxy_cache_expire() -> typing.Optional[int]:
    proxy_cache_expire = settings.get("proxy_cache_expire")
    if proxy_cache_expire is None:
        return None

    if not isinstance(proxy_cache_expire, int):
        raise TypeError("settings['proxy_cache_expire'] must be an int")

    return proxy_cache_expire


PROXY_CACHE_EXPIRE = _get_proxy_cache_expire()
log = get_log()
databases = settings.get("sqlite3", {})
database_url = databases.get("cache", databases.get("default", ""))
dedicated_cache = database_url != databases.get("default")
database_connection = DatabaseConnection(database_url)


async def proxy_cache_get(key: str) -> typing.Any:
    if not database_url or PROXY_CACHE_EXPIRE is None:
        return None

    try:
        if dedicated_cache and not Path(database_url).exists():
            return None
        async with database_connection.transaction_scope_async() as connection:
            return await DatabaseCache(connection).get(key, expire_in=PROXY_CACHE_EXPIRE)
    except (OSError, sqlite3.Error, ValueError):
        log.warning("Could not read the record cache", exc_info=True)
        return None


async def proxy_cache_set(key: str, data: typing.Any) -> None:
    if not database_url or PROXY_CACHE_EXPIRE is None:
        return None

    try:
        async with database_connection.write_transaction_scope_async() as connection:
            if dedicated_cache:
                await connection.execute(
                    "CREATE TABLE IF NOT EXISTS cache (id INTEGER PRIMARY KEY, key TEXT UNIQUE, value TEXT, unix_timestamp INTEGER)"
                )
                await connection.execute("CREATE INDEX IF NOT EXISTS idx_cache_unix_timestamp ON cache (unix_timestamp)")
                if PROXY_CACHE_EXPIRE > 0:
                    # Bound cleanup work per write, even after a long idle period.
                    await connection.execute(
                        "DELETE FROM cache WHERE id IN (SELECT id FROM cache WHERE unix_timestamp <= ? LIMIT 100)",
                        (int(time.time()) - PROXY_CACHE_EXPIRE,),
                    )
            await DatabaseCache(connection).set(key, data)
    except sqlite3.Error:
        log.warning("Could not update the record cache", exc_info=True)


def proxy_record_cache_key(record_id: str) -> str:
    return f"proxy_record:{record_id}"


def proxy_records_cache_key(query_params_before_search: list) -> str:
    normalized_params = [[str(key), str(value)] for key, value in query_params_before_search]
    return "proxy_records:" + json.dumps(normalized_params, sort_keys=False, separators=(",", ":"))

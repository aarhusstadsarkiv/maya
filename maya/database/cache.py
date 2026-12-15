"""JSON cache entries stored in a caller-owned SQLite transaction."""

import aiosqlite
import json
import time
from typing import Any


class DatabaseCache:
    def __init__(self, connection: aiosqlite.Connection):
        """
        Initialize the DatabaseCache with a connection.
        The connection is expected to be managed externally (e.g., with async with).
        """
        self.connection = connection

    async def set(self, key: str, data: Any) -> bool:
        """
        Set a cache value for a key using a single-row upsert.
        """
        json_data = json.dumps(data)
        await self.connection.execute(
            """
            INSERT INTO cache (key, value, unix_timestamp)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                unix_timestamp = excluded.unix_timestamp
            """,
            (key, json_data, int(time.time())),
        )
        return True

    async def get(self, key: str, expire_in: int = 0) -> Any:
        """
        Will return the value if the key exists and is not expired.
        Will return None if the key does not exist or if the key is expired.
        If expire_in is 0, the value will never expire.
        Expired values are left in place for set() or delete_expired() to
        replace or remove, keeping cache reads read-only under concurrency.
        """
        async with self.connection.execute(
            "SELECT value, unix_timestamp FROM cache WHERE key = ?",
            (key,),
        ) as cursor:
            result = await cursor.fetchone()

        if result:
            if expire_in == 0:
                return json.loads(result["value"])

            current_time = int(time.time())
            if current_time - result["unix_timestamp"] < expire_in:
                return json.loads(result["value"])
        return None

    async def delete(self, id: int) -> None:
        """
        Delete a cache value by id
        """
        await self.connection.execute("DELETE FROM cache WHERE id = ?", (id,))
        return None

    async def delete_expired(self, expire_in: int) -> int:
        """
        Delete cache values older than the provided TTL.
        """
        if expire_in <= 0:
            return 0

        cutoff = int(time.time()) - expire_in
        async with self.connection.execute(
            "DELETE FROM cache WHERE unix_timestamp <= ?",
            (cutoff,),
        ) as cursor:
            return cursor.rowcount

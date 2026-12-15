import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from click.testing import CliRunner

os.environ.setdefault("BASE_DIR", "sites/aarhus")
os.environ.setdefault("TEST", "TRUE")

from maya.cache import CacheConfig
from maya.commands.cli import cli
from maya.core.dynamic_settings import settings


class CacheMaintenanceTest(TestCase):
    def setUp(self):
        self.site = self.enterContext(TemporaryDirectory())
        self.path = Path(self.site) / "database.db"
        self.runner = CliRunner()
        self.enterContext(patch.dict(os.environ))
        self.enterContext(patch.dict(settings, {
            "sqlite3": {"default": str(self.path)},
            "proxy_cache_expire": 100,
            "cache": {"resources": 10},
        }))

    def command(self, *args, **kwargs):
        return self.runner.invoke(cli, [*args, self.site], **kwargs)

    def seed(self):
        self.db = self.enterContext(closing(sqlite3.connect(self.path, isolation_level=None)))
        self.db.execute("CREATE TABLE cache (key TEXT PRIMARY KEY, value TEXT, unix_timestamp INTEGER)")
        self.db.execute("CREATE TABLE bookmarks (id INTEGER PRIMARY KEY)")
        self.db.execute("INSERT INTO bookmarks VALUES (1)")
        now = int(time.time())
        rows = [
            ("proxy_record:001", now - 50),
            ("proxy_record:1", now - 150),
            ("proxy_resource:people:001", now - 50),
            ("boto3_private", 0),
            ("proxyXrecord:1", 0),
        ]
        self.db.executemany("INSERT INTO cache VALUES (?, 'secret', ?)", rows)

    def keys(self):
        return {row[0] for row in self.db.execute("SELECT key FROM cache")}

    def test_missing_database_is_not_created(self):
        for command in ["cache-status", "cache-cleanup", "cache-clear"]:
            result = self.command(command, input="y\n")
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertFalse(self.path.exists())

    def test_status_and_cleanup_use_independent_lifetimes(self):
        self.seed()
        result = self.command("cache-status")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Records: 2 stored, 1 valid, 1 expired", result.output)
        self.assertIn("Resources: 1 stored, 0 valid, 1 expired", result.output)
        self.assertNotIn("secret", result.output)
        self.assertEqual(len(self.keys()), 5)
        self.assertEqual(self.command("cache-cleanup").exit_code, 0)
        self.assertEqual(self.keys(), {"proxy_record:001", "boto3_private", "proxyXrecord:1"})
        self.assertIn("Deleted 0", self.command("cache-cleanup").output)

    def test_delete_exact_id_and_clear_only_proxy_entries(self):
        self.seed()
        self.assertNotEqual(self.command("cache-delete-record", "*").exit_code, 0)
        self.assertEqual(self.command("cache-delete-record", "001").exit_code, 0)
        self.assertNotIn("proxy_record:001", self.keys())
        self.assertIn("proxy_record:1", self.keys())
        self.assertIn("Deleted 0", self.command("cache-delete-record", "001").output)
        self.assertNotEqual(self.command("cache-clear", input="n\n").exit_code, 0)
        self.assertEqual(len(self.keys()), 4)
        self.assertEqual(self.command("cache-clear", "--yes").exit_code, 0)
        self.assertEqual(self.keys(), {"boto3_private", "proxyXrecord:1"})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0], 1)

    def test_clear_rolls_back_both_groups_on_error(self):
        self.seed()
        self.db.execute("""CREATE TRIGGER stop_delete BEFORE DELETE ON cache
                           WHEN OLD.key GLOB 'proxy_resource:*'
                           BEGIN SELECT RAISE(ABORT, 'stop'); END""")
        self.assertNotEqual(self.command("cache-clear", "--yes").exit_code, 0)
        self.assertEqual(len(self.keys()), 5)

    def test_disabled_and_no_expiration(self):
        self.seed()
        settings["cache"] = {"records": 0, "resources": None}
        self.assertEqual(self.command("cache-cleanup").exit_code, 0)
        self.assertEqual(len(self.keys()), 5)
        settings["cache"] = {"database": str(self.path.with_name("cache.db")), "enabled": False}
        config = CacheConfig.from_settings(settings)
        self.assertIsNone(config.records)
        self.assertTrue(config.dedicated)
        self.assertIn("cache.db", self.command("cache-status").output)
        for invalid in (-1, True, "100"):
            with self.assertRaises(ValueError):
                CacheConfig.from_settings({"cache": {"records": invalid}})

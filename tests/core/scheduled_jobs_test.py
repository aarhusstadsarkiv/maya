import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from click.testing import CliRunner

os.environ.setdefault("BASE_DIR", "sites/aarhus")
os.environ.setdefault("TEST", "TRUE")

from maya.commands.cli import cli
from maya.commands.jobs import scheduled_job
from maya.core import sitemap
from maya.core.dynamic_settings import settings


class ScheduledJobsTest(unittest.TestCase):
    def setUp(self):
        self.site = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ))

    def invoke(self, name, *args):
        return CliRunner().invoke(cli, [name, *args, self.site])

    def test_expiry_failure_does_not_skip_renewals(self):
        with (
            patch("maya.orders.service.cron_orders_expire", side_effect=RuntimeError("unavailable")),
            patch("maya.orders.service.cron_renewal_emails", return_value=2) as renew,
            self.assertLogs("cron") as logs,
        ):
            result = self.invoke("cron")
        self.assertEqual(result.exit_code, 1, result.output)
        renew.assert_awaited_once()
        self.assertIn("job=cron status=failed duration=", logs.output[-1])
        self.assertIn("renewal_emails=2", logs.output[-1])

    def test_partial_refresh_fails_and_releases_lock(self):
        with patch("maya.orders.refresh.cron_refresh_records", side_effect=[{"updated": 3, "failed": 1}, {"updated": 4, "failed": 0}]):
            with self.assertLogs("cron") as logs:
                self.assertEqual(self.invoke("refresh-order-records").exit_code, 1)
            self.assertIn("failed=1 updated=3", logs.output[-1])
            with self.assertLogs("cron") as logs:
                self.assertEqual(self.invoke("refresh-order-records").exit_code, 0)
            self.assertIn("status=completed", logs.output[-1])
            self.assertIn("failed=0 updated=4", logs.output[-1])

    def test_provider_failure_does_not_skip_next_crawler(self):
        with (
            patch.dict(settings, record_challenge_trusted_crawlers=["googlebot", "bingbot"]),
            patch("maya.core.trusted_crawlers.update_ranges", side_effect=[ValueError("Invalid data"), 12]) as update,
            self.assertLogs("cron") as logs,
        ):
            self.assertEqual(self.invoke("update-crawler-ips").exit_code, 1)
        self.assertEqual(update.call_count, 2)
        self.assertIn("failed=1 updated=1 networks=12", logs.output[-1])

    def test_same_job_is_rejected_only_at_the_same_site(self):
        with (
            tempfile.TemporaryDirectory() as other,
            self.assertLogs("cron") as logs,
            scheduled_job(self.site, "cron"),
            scheduled_job(other, "cron"),
            scheduled_job(self.site, "sitemap"),
            patch("maya.orders.service.cron_orders_expire") as expire,
        ):
            result = self.invoke("cron")
            self.assertEqual(result.exit_code, 1)
            self.assertIn("already running", result.output)
            expire.assert_not_awaited()
        self.assertIn("status=locked", "\n".join(logs.output))

    def test_lock_released_after_abrupt_process_exit(self):
        script = """
import os, sys
from maya.commands.jobs import scheduled_job
with scheduled_job(sys.argv[1], 'cron'):
    os._exit(17)
"""
        result = subprocess.run([sys.executable, "-c", script, self.site], timeout=10, capture_output=True)
        self.assertEqual(result.returncode, 17, result.stderr)
        with scheduled_job(self.site, "cron"):
            self.assertTrue(Path(self.site, "data/locks/cron.lock").exists())

    def test_cli_with_real_site_and_empty_order_database(self):
        from contextlib import closing
        from maya.database.migration import Migration
        from maya.migrations.orders import migrations_orders

        site = Path(self.site)
        db = str(site / "orders.db")
        with closing(Migration(db, migrations_orders)) as migration:
            migration.run_migrations()
        options = {
            "sqlite3": {"orders": db, "default": str(site / "default.db")},
            "log_handlers": ["rotating_file"],
            "send_mail_disabled": True,
        }
        (site / "settings.py").write_text(f"settings = {options!r}")
        env = os.environ.copy()
        env.pop("TEST", None)
        for command in ["cron", "refresh-order-records", "cache-cleanup", "update-crawler-ips"]:
            result = subprocess.run([sys.executable, "-m", "maya", command, self.site], env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            messages = [json.loads(line)["message"] for line in (site / "data/logs/cron.log").read_text().splitlines()]
            self.assertIn(f"job={command} status=completed duration=", messages[-1])
            self.assertIn("failed=0", messages[-1])

    def test_internal_order_failure_reaches_cli(self):
        from maya.orders import runtime

        with (
            patch.object(runtime, "orders_url", str(Path(self.site) / "empty.db")),
            patch("maya.orders.service.cron_renewal_emails", return_value=0) as renew,
            self.assertLogs("cron") as logs,
        ):
            result = self.invoke("cron")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("failed=1", logs.output[-1])
        renew.assert_awaited_once()

    def test_sitemap_query_and_error_codes(self):
        with patch.object(sitemap, "proxies_view_ids_from_list", return_value={"result": ["001"]}) as fetch:
            result = self.invoke("sitemap", "--query", "organisations=111356")
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn(("organisations", "111356"), fetch.await_args.args[0])
        path = Path(self.site, "data/sitemap/sitemap.xml")
        self.assertIn("/records/001", path.read_text())
        with patch.object(sitemap, "proxies_view_ids_from_list", return_value={"result": ["002"], "next_cursor": "same"}):
            self.assertEqual(self.invoke("sitemap").exit_code, 1)
        self.assertIn("/records/001", path.read_text())
        self.assertEqual(self.invoke("sitemap", "--query", "organisations=bad").exit_code, 2)
        self.assertEqual(self.invoke("cron", "--invalid").exit_code, 2)


class SitemapPublicationTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sitemap, "MAX_URLS_PER_SITEMAP", 2))
        self.publish(["001", "002", "003"])
        self.original = {path: path.read_bytes() for path in self.directory.glob("*.xml")}

    def publish(self, ids):
        sitemap._write_sitemaps("https://example.test", ids, self.directory)

    def test_failure_during_index_replacement_preserves_active_files(self):
        replace = Path.replace

        def fail_index(path, target):
            if path.name == "sitemap.xml":
                raise OSError("disk unavailable")
            return replace(path, target)

        with patch.object(Path, "replace", fail_index), self.assertRaises(OSError):
            self.publish(["004", "005", "006"])
        for path, content in self.original.items():
            self.assertEqual(path.read_bytes(), content)
        self.publish(["007"])
        self.assertEqual([p.name for p in self.directory.iterdir()], ["sitemap.xml"])

    def test_failed_or_empty_generation_leaves_old_sitemap_intact(self):
        with patch.object(sitemap, "_write_output", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.publish(["004", "005", "006"])
        with self.assertRaises(ValueError):
            self.publish([])
        self.assertEqual({p: p.read_bytes() for p in self.directory.iterdir()}, self.original)

    def test_cleanup_removes_only_generated_parts(self):
        legacy = self.directory / "sitemap-0001.xml"
        custom = self.directory / "sitemap-pages.xml"
        legacy.touch()
        custom.touch()
        self.publish(["004", "005", "006"])
        self.assertTrue(custom.exists())
        self.assertFalse(legacy.exists())
        index = (self.directory / "sitemap.xml").read_text()
        for path in self.directory.glob("sitemap-0*.xml"):
            self.assertIn(path.name, index)

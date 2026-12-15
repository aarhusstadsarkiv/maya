import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from maya.core.configuration import ConfigurationError, _check_database


class ConfigurationTest(TestCase):
    def setUp(self):
        self.site = Path(self.enterContext(TemporaryDirectory()))
        self.env = dict(os.environ, BASE_DIR=str(self.site), API_KEY="test-key", SESSION_SECRET="test-secret")
        self.env.pop("TEST", None)

    def run_python(self, *args):
        return subprocess.run([sys.executable, *args], env=self.env, text=True, capture_output=True, timeout=15)

    def check(self, error=None):
        result = self.run_python("-m", "maya", "check-config", str(self.site))
        output = result.stdout + result.stderr
        self.assertNotIn("Traceback", output)
        self.assertNotIn("test-secret", output)
        self.assertNotIn("test-key", output)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, output)
        else:
            self.assertEqual(result.returncode, 0, output)
            self.assertIn("Configuration OK", output)

    def test_precedence_and_partial_overrides(self):
        (self.site / "settings.py").write_text("raise RuntimeError('ignored')")
        (self.site / "settings.yml").write_text("sqlite3: {default: old, orders: orders, cache: cache}\nfacets_enabled: [a, b]")
        (self.site / "settings_local.py").write_text(
            "settings = {'sqlite3': {'default': 'new'}, 'facets_enabled': [], 'cookie': {'lifetime': 20}}"
        )
        (self.site / "settings_test.yml").write_text("sqlite3: {orders: test}\nclient_name: site-test")
        self.env["TEST"] = "TRUE"
        result = self.run_python(
            "-c",
            """
from maya.core.dynamic_settings import settings
from maya.settings import settings as defaults
assert settings['sqlite3'] == dict(default='new', orders='test', cache='cache')
assert settings['facets_enabled'] == []
assert settings['cookie']['name'] == 'session'
assert settings['cookie']['lifetime'] == 20
assert defaults['cookie']['lifetime'] != 20
assert settings['client_name'] == 'site-test'
assert settings['send_mail_disabled'] is True
""",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_check_does_not_create_databases_or_logs(self):
        (self.site / "settings.yml").write_text(f"cache: {{database: {self.site}/data/cache.db, records: 0}}")
        self.check()
        self.assertFalse((self.site / "data").exists())

    def test_credentials(self):
        self.env["API_KEY"] = ""
        self.check("API_KEY")
        self.env["SESSION_SECRET"] = " "
        self.check("session_secret")

    def test_invalid_files(self):
        for name, content in (
            ("settings.yml", "api_key: [test-key"),
            ("facets.yml", "- list"),
            ("settings_local.py", "raise ValueError('test-secret')"),
            ("settings.py", "other = {}"),
        ):
            with self.subTest(name=name):
                path = self.site / name
                path.write_text(content)
                self.check(name)
                path.unlink()

    def test_invalid_settings(self):
        for content, key in (
            ("cookie: {secure: 'false'}", "cookie.secure"),
            ("cookie: {lifetime: true}", "cookie.lifetime"),
            ("pages: [{name: home, title: Home, url: /}]", "pages[0].template"),
            ("cache: {records: -1}", "cache.records"),
            ("record_challenge_trusted_crawlers: [unknown]", "record_challenge_trusted_crawlers"),
            ("search_challenge_allowed_ips: [invalid]", "search_challenge_allowed_ips"),
            ("concurrency_limits: [{max: 2, paths: ['*']}]", "retry_after"),
            ("allow_online_ordering: true", "sqlite3.orders"),
            (f"sqlite3: {{default: {self.site}/absent/file.db}}", "sqlite3.default"),
        ):
            with self.subTest(key=key):
                (self.site / "settings.yml").write_text(content)
                self.check(key)

    def test_unwritable_parent(self):
        with patch("maya.core.configuration.os.access", return_value=False):
            with self.assertRaisesRegex(ConfigurationError, "writable directory"):
                _check_database("sqlite3.orders", str(self.site / "orders.db"))

    def test_startup_rejects_bad_config(self):
        (self.site / "settings.yml").write_text("cookie: {samesite: wrong}")
        result = self.run_python("-c", "import maya.app")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cookie.samesite", result.stderr)

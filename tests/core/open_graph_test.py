import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

os.environ.setdefault("BASE_DIR", "sites/aarhus")
os.environ.setdefault("TEST", "TRUE")

import httpx2
from bs4 import BeautifulSoup
from starlette.requests import Request

from maya.app import app
from maya.core import api, api_client, proxy_cache
from maya.core.dynamic_settings import settings
from maya.core.open_graph import record_preview
from maya.database.utils import DatabaseConnection


class OpenGraphTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "cache.db"
        self.enterContext(
            patch.multiple(
                proxy_cache,
                database_url=str(self.path),
                database_connection=DatabaseConnection(str(self.path)),
                dedicated_cache=True,
                PROXY_CACHE_EXPIRE=3600,
            )
        )
        self.enterContext(
            patch.dict(
                settings,
                {
                    "client_name": "Archive",
                    "client_url": "https://archive.example",
                    "open_graph_image": "/share.jpg",
                    "canonical_url": "",
                    "language": "da",
                },
            )
        )
        self.record = {
            "id": "000123",
            "title": 'Torvet & "Byen" </title><script>bad()</script>',
            "summary": "Public summary",
            "other_legal_restrictions": {"id": 1},
            "contractual_status": {"id": 5},
            "availability": {"id": 4},
            "representations": {"record_image": "https://images.example/public.jpg"},
            "private_note": "Only in API response",
        }
        self.calls = []

        def upstream(request):
            self.calls.append(request.url.path)
            if "/people/" in request.url.path:
                return httpx2.Response(200, json={"id": "000123", "schema": "person", "display_label": "Public fixture"})
            return httpx2.Response(200, json=self.record)

        backend = await self.enterAsyncContext(httpx2.AsyncClient(transport=httpx2.MockTransport(upstream)))
        self.enterContext(patch.object(api_client, "_shared_client", backend))
        self.client = await self.enterAsyncContext(
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="https://archive.example")
        )

    async def preview(self):
        response = await self.client.get("/records/000123?search=14", headers={"User-Agent": "facebookexternalhit/1.1"})
        soup = BeautifulSoup(response.text, "html.parser")
        self.assertIsNotNone(soup.find("form", id="challenge"))
        self.assertNotIn("Only in API response", response.text)
        self.assertNotIn("<script>bad()", response.text)
        return {tag["property"]: tag["content"] for tag in soup.select('head meta[property^="og:"]')}

    async def test_cold_warm_and_expired_record(self):
        cold = await self.preview()
        self.assertEqual(cold["og:title"], "Archive")
        self.assertEqual(cold["og:image"], "https://archive.example/share.jpg")
        self.assertEqual(cold["og:url"], "https://archive.example/records/000123")
        self.assertEqual(self.calls, [])
        self.assertFalse(self.path.exists())

        request = Request({"type": "http", "session": {}})
        for _ in range(2):
            await api.proxies_record_get_by_id(request, "000123")
        self.assertTrue(self.path.exists())
        warm = await self.preview()
        self.assertEqual(warm["og:title"], self.record["title"])
        self.assertEqual(warm["og:description"], self.record["summary"])
        self.assertEqual(warm["og:image"], "https://images.example/public.jpg")
        self.assertEqual(warm["og:locale"], "da_DK")
        async with proxy_cache.database_connection.write_transaction_scope_async() as connection:
            await connection.execute("UPDATE cache SET unix_timestamp = 0")
        self.assertEqual(await self.preview(), cold)
        self.assertEqual(len(self.calls), 1)

    async def test_logged_in_record_does_not_seed_preview(self):
        with patch.object(api, "is_logged_in", return_value=True):
            await api.proxies_record_get_by_id(Request({"type": "http", "session": {}}), "000123")
        self.assertEqual((await self.preview())["og:title"], "Archive")
        self.assertFalse(self.path.exists())

    def test_restricted_and_temporary_images_use_site_default(self):
        self.record["availability"]["id"] = 3
        self.assertEqual(record_preview("000123", self.record)["image"], "https://archive.example/share.jpg")
        self.record["availability"]["id"] = 4
        for url in ("https://images.example/private?sig=secret", "https://nbg1.your-objectstorage.com/private"):
            self.record["representations"]["record_image"] = url
            self.assertEqual(record_preview("000123", self.record)["image"], "https://archive.example/share.jpg")

    async def test_public_page_and_person_use_canonical_paths(self):
        for path, title in (("/", "Archive"), ("/people/000123", "Public fixture")):
            with self.subTest(path=path):
                response = await self.client.get(path + "?search=14")
                soup = BeautifulSoup(response.text, "html.parser")
                tags = {tag["property"]: tag["content"] for tag in soup.select('head meta[property^="og:"]')}
                self.assertEqual(tags["og:title"], title)
                self.assertEqual(tags["og:url"], "https://archive.example" + path)

    async def test_search_does_not_include_record_tags(self):
        response = await self.client.get("/search?q=private")
        self.assertNotIn('property="og:', response.text)

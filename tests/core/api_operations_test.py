"""Regression tests at the public API boundary with a local HTTP transport."""

import json
import os
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs

import httpx2
from starlette.exceptions import HTTPException
from starlette.requests import Request

os.environ.setdefault("BASE_DIR", "sites/aarhus")
os.environ.setdefault("TEST", "TRUE")

from maya.api import client, validation
from maya.api.errors import InvalidApiResponse, OpenAwsException
from maya.core import api, api_client, api_error, proxy_cache
from maya.core.dynamic_settings import settings


class ApiOperationsTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.response = httpx2.Response(200, json={})

        def respond(request):
            self.calls.append(request)
            return self.response

        backend = await self.enterAsyncContext(httpx2.AsyncClient(transport=httpx2.MockTransport(respond)))
        self.enterContext(patch.object(api_client, "_shared_client", backend))
        self.request = Request({"type": "http", "session": {"access_token": "fixture"}, "path_params": {"rel_id": "123"}})

    async def test_autocomplete_isolates_search_terms_and_preserves_input(self):
        extra = [("limit", "25")]
        for term, options in (("første", None), ("next", None), ("A&B", extra), ("new", extra)):
            self.response = httpx2.Response(200, json={"result": [term]})
            request = SimpleNamespace(query_params={"q": term})
            result = await api.proxies_auto_complete(request, options)
            self.assertEqual(result, [term])
            self.assertEqual(self.calls[-1].url.params.get_list("t"), [term])
        self.assertEqual(extra, [("limit", "25")])

    async def test_resolve_keeps_input_order_and_skips_missing(self):
        self.response = httpx2.Response(200, json={"result": [{"id": "000000001"}, {"id": "000000003"}]})
        items = await api.proxies_resolve(self.request, [3, 2, 1])
        self.assertEqual([item["id"] for item in items], ["000000003", "000000001"])
        self.assertEqual(json.loads(parse_qs(self.calls[0].content)[b"oasid"][0]), ["000000003", "000000002", "000000001"])

    async def test_profile_specific_me_is_only_fetched_once(self):
        for profile in ("v1", "v2"):
            with patch.dict(
                settings, api_profile=profile, api_base_url="https://example.test/v1", api_base_url_v2="https://example.test/v2"
            ):
                self.response = httpx2.Response(200, json={"id": profile})
                request = Request(self.request.scope | {"state": {}})
                before = len(self.calls)
                self.assertEqual(await api.users_me_get(request), {"id": profile})
                self.assertTrue(await api.is_logged_in(request))
                self.assertEqual(len(self.calls), before + 1)
                self.assertEqual(self.calls[-1].url.path, f"/{profile}/users/me")
                self.assertEqual(self.calls[-1].headers["authorization"], "Bearer fixture")

    async def test_user_and_relation_errors_keep_status_and_message(self):
        for status in (400, 401, 403, 422):
            for operation in (api.users_permissions, api.proxies_delete_relations):
                self.response = httpx2.Response(status, json={"error_details": "fixture message"})
                with self.assertRaises(OpenAwsException) as raised:
                    await operation(self.request)
                self.assertEqual(raised.exception.status_code, status)
                self.assertEqual(raised.exception.message, "fixture message")

    async def test_delete_handles_empty_success(self):
        self.response = httpx2.Response(204)
        self.assertIsNone(await api.proxies_delete_relations(self.request))
        self.assertEqual(self.calls[0].method, "DELETE")
        self.assertTrue(self.calls[0].url.path.endswith("/proxy/relations/123"))

    async def test_failed_public_lookup_never_populates_cache(self):
        with (
            patch.object(proxy_cache, "database_url", "fixture"),
            patch.object(proxy_cache, "cache_lifetime", return_value=60),
            patch.object(proxy_cache, "proxy_cache_get", new=AsyncMock(return_value=None)),
            patch.object(proxy_cache, "proxy_cache_set", new_callable=AsyncMock) as store,
            patch.object(api, "is_logged_in", return_value=False),
        ):
            self.response = httpx2.Response(200, text="private body")
            with self.assertRaises(InvalidApiResponse) as raised:
                await api.proxies_record_get_by_id(self.request, "000000123")
            self.assertNotIn("private body", str(raised.exception))
            self.response = httpx2.Response(404, text="not found")
            with self.assertRaises(HTTPException) as missing:
                await api.proxies_record_get_by_id(self.request, "000000123")
            self.assertEqual(missing.exception.status_code, 404)
            store.assert_not_awaited()

    async def test_status_precedes_json_decoding(self):
        self.response = httpx2.Response(503, text="maintenance")
        with self.assertRaises(httpx2.HTTPStatusError) as raised:
            await client.get_json("/proxy/records")
        self.assertEqual(raised.exception.response.status_code, 503)

    async def test_disabled_mail_skips_api(self):
        with patch.dict(settings, send_mail_disabled=True):
            await api.mail_post({})
        self.assertFalse(self.calls)

    async def test_old_validation_imports_and_exception_identity(self):
        self.assertIs(api_error.OpenAwsException, OpenAwsException)
        self.assertIs(api_error.validate_passwords, validation.validate_passwords)
        request = SimpleNamespace(form=AsyncMock(return_value={"password": "short", "password_2": "short"}))
        with self.assertRaises(OpenAwsException):
            await api_error.validate_passwords(request)

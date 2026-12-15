"""Record views must preserve public previews, site transformations and JSON formats."""

import json
import os
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BASE_DIR", "sites/aarhus")
os.environ.setdefault("TEST", "TRUE")

from starlette.exceptions import HTTPException
from starlette.requests import Request

from maya.endpoints import endpoints_records as views
from maya.endpoints.endpoints_utils import get_record_data
from maya.records import presentation


class RecordViewsTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.request = Request({"type": "http", "path_params": {"record_id": "000123"}, "query_string": b"", "session": {}})
        self.original = {"id": "000123", "title": "Århus", "nested": {"value": "original"}}

        async def fetch(request, record_id):
            self.assertEqual(record_id, "000123")
            return dict(self.original, nested=self.original["nested"].copy())

        async def after_record(record, metadata):
            record["nested"]["value"] = "changed"
            metadata["title"] = "Page title"
            return record, metadata

        async def after_types(record, fields):
            fields["source"] = "hook"
            return record, fields

        self.hooks = SimpleNamespace(
            after_get_record=AsyncMock(side_effect=after_record), after_get_record_and_types=AsyncMock(side_effect=after_types)
        )
        self.fetch = self.enterContext(patch.object(views.api, "proxies_record_get_by_id", side_effect=fetch))
        self.enterContext(patch.dict(presentation.settings, boto3_presigned_urls=False))
        self.enterContext(patch.object(presentation, "get_hooks", return_value=self.hooks))
        self.enterContext(
            patch.object(presentation, "get_record_meta_data", return_value={"meta_title": "Title", "meta_description": "Text"})
        )
        self.enterContext(patch.object(presentation.record_alter, "record_alter", side_effect=lambda request, record, meta: record))
        self.enterContext(patch.object(presentation.record_alter, "get_record_and_types", return_value={}))

    async def test_plain_text_views_preserve_original_and_hook_results(self):
        expected = {
            "record_original": self.original,
            "record": dict(self.original, nested={"value": "changed"}),
            "meta_data": {"meta_title": "Title", "meta_description": "Text", "title": "Page title"},
            "record_and_types": {"source": "hook"},
        }
        for name, payload in expected.items():
            with self.subTest(view=name):
                self.request.path_params["type"] = name
                response = await views.records_get_misc(self.request)
                self.assertEqual(response.media_type, "text/plain")
                self.assertEqual(response.body.decode(), json.dumps(payload, indent=4, ensure_ascii=False))
        self.assertEqual(self.fetch.await_count, 4)
        self.assertEqual(self.hooks.after_get_record_and_types.await_count, 4)

    async def test_html_preview_precedes_site_mutation(self):
        def preview(record_id, record):
            self.assertEqual(record["nested"]["value"], "original")
            return {"title": record["title"]}

        with (
            patch.object(views, "record_preview", side_effect=preview),
            patch.object(views, "get_context", side_effect=lambda request, values, name: values),
            patch.object(views.templates, "TemplateResponse") as render,
        ):
            await views.records_get(self.request)
        request, template, context = render.call_args.args
        self.assertEqual(template, "records/record.html")
        self.assertEqual(context["open_graph"]["title"], "Århus")
        self.assertEqual(context["title"], "Page title")
        self.assertIsNone(context["record_pagination"])
        self.assertEqual(context["record_and_types"], {"source": "hook"})
        self.fetch.assert_awaited_once()

    async def test_bad_id_never_starts_navigation_or_record_fetch(self):
        self.request.path_params["record_id"] = "abc"
        with patch.object(views, "get_record_pagination") as navigation, self.assertRaises(HTTPException) as raised:
            await views.records_get(self.request)
        self.assertEqual(raised.exception.status_code, 404)
        navigation.assert_not_awaited()
        self.fetch.assert_not_awaited()

    async def test_compatibility_import_and_tuple_unpacking(self):
        self.assertIs(get_record_data, presentation.get_record_data)
        data = await get_record_data(self.request, self.original)
        record, metadata, fields = data
        self.assertIs(record, data.record)
        self.assertIs(metadata, data.meta_data)
        self.assertIs(fields, data.record_and_types)

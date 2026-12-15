from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from maya.core.dataclasses import SearchCookie
from maya.records.navigation import get_record_pagination


class TestRecordPagination(IsolatedAsyncioTestCase):
    async def test_uses_session_cache_for_prev_next_on_same_page(self):
        request = SimpleNamespace(
            query_params={"search": "10"},
            cookies={},
            session={
                "record_navigation_cache": {
                    "query_params": [["size", "20"], ["q", "test"]],
                    "start": 0,
                    "size": 20,
                    "total": 25,
                    "record_ids": [str(record_id) for record_id in range(1, 21)],
                }
            },
        )
        search_cookie = SearchCookie(
            search_query_str="q=test&size=20&",
            query_params=[("size", "20"), ("q", "test")],
            total=25,
            q="test",
        )

        with (
            patch("maya.records.navigation.cookie.get_search_cookie", return_value=search_cookie),
            patch("maya.records.navigation.api.proxies_records", new=AsyncMock()) as proxies_records,
        ):
            pagination = await get_record_pagination(request)

        self.assertEqual(pagination.current_page, 10)
        self.assertEqual(pagination.prev_page, 9)
        self.assertEqual(pagination.next_page, 11)
        self.assertEqual(pagination.prev_record, "9")
        self.assertEqual(pagination.next_record, "11")
        proxies_records.assert_not_awaited()

    async def test_fetches_next_page_when_navigation_crosses_cached_boundary(self):
        request = SimpleNamespace(
            query_params={"search": "20"},
            cookies={},
            session={
                "record_navigation_cache": {
                    "query_params": [["size", "20"], ["q", "test"]],
                    "start": 0,
                    "size": 20,
                    "total": 25,
                    "record_ids": [str(record_id) for record_id in range(1, 21)],
                }
            },
        )
        search_cookie = SearchCookie(
            search_query_str="q=test&size=20&",
            query_params=[("size", "20"), ("q", "test")],
            total=25,
            q="test",
        )
        next_page_result = {
            "start": 20,
            "size": 20,
            "total": 25,
            "result": [{"id": str(record_id)} for record_id in range(21, 26)],
        }

        with (
            patch("maya.records.navigation.cookie.get_search_cookie", return_value=search_cookie),
            patch("maya.records.navigation.api.proxies_records", new=AsyncMock(return_value=next_page_result)) as proxies_records,
        ):
            pagination = await get_record_pagination(request)

        self.assertEqual(pagination.current_page, 20)
        self.assertEqual(pagination.prev_record, "19")
        self.assertEqual(pagination.next_record, "21")
        proxies_records.assert_awaited_once_with(request, [("size", "20"), ("q", "test"), ("start", "20")])
        self.assertEqual(request.session["record_navigation_cache"]["start"], 20)
        self.assertEqual(request.session["record_navigation_cache"]["record_ids"], ["21", "22", "23", "24", "25"])

    async def test_direct_or_invalid_position_needs_no_search_request(self):
        search = SearchCookie(total=3, query_params=[("size", "2")])
        with (
            patch("maya.records.navigation.cookie.get_search_cookie", return_value=search),
            patch("maya.records.navigation.api.proxies_records") as fetch,
        ):
            for position in ("", "abc", "-1", "0", "4"):
                request = SimpleNamespace(query_params={"search": position}, session={})
                self.assertIsNone(await get_record_pagination(request))
            fetch.assert_not_awaited()

    async def test_bad_cookie_cannot_break_record_page(self):
        request = SimpleNamespace(query_params={"search": "1"}, session={})
        with (
            patch("maya.records.navigation.cookie.get_search_cookie") as read,
            patch("maya.records.navigation.api.proxies_records") as fetch,
        ):
            for items in [[("size", "0")], [("q",)], [("size", "20"), ("size", "10")], [("q", None)]]:
                read.return_value = SearchCookie(total=2, query_params=items)
                self.assertIsNone(await get_record_pagination(request))
            fetch.assert_not_awaited()

    async def test_single_record_has_no_neighbours_or_search_request(self):
        request = SimpleNamespace(query_params={"search": "1"}, session={})
        with (
            patch("maya.records.navigation.cookie.get_search_cookie", return_value=SearchCookie(total=1)),
            patch("maya.records.navigation.api.proxies_records") as fetch,
        ):
            result = await get_record_pagination(request)
        self.assertEqual((result.prev_page, result.next_page), (0, 0))
        self.assertEqual((result.prev_record, result.next_record), (None, None))
        fetch.assert_not_awaited()

    async def test_different_query_replaces_stale_cache_once(self):
        request = SimpleNamespace(
            query_params={"search": "2"},
            session={
                "record_navigation_cache": {"query_params": [["q", "old"]], "size": 20, "start": 0, "total": 3, "record_ids": ["old"]}
            },
        )
        search = SearchCookie(total=3, query_params=[("q", "new"), ("start", "20")])
        result = {"result": [{"id": "001"}, {"id": "002"}, {"id": "003"}]}
        with (
            patch("maya.records.navigation.cookie.get_search_cookie", return_value=search),
            patch("maya.records.navigation.api.proxies_records", return_value=result) as fetch,
        ):
            page = await get_record_pagination(request)
            self.assertEqual((page.prev_record, page.next_record), ("001", "003"))
            self.assertEqual(await get_record_pagination(request), page)
        fetch.assert_awaited_once_with(request, [("q", "new"), ("start", "0")])

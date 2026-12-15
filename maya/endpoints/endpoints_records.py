"""HTML record pages and plain-text JSON representations."""

import asyncio
import json

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from maya.core import api
from maya.core.context import get_context
from maya.core.open_graph import record_preview
from maya.core.proxy_validation import validate_proxy_id
from maya.core.templates import templates
from maya.records.navigation import get_record_pagination
from maya.records.presentation import get_record_data


async def records_get(request: Request):
    record_id = request.path_params["record_id"]
    validate_proxy_id(record_id)
    pagination, record = await asyncio.gather(get_record_pagination(request), api.proxies_record_get_by_id(request, record_id))

    # Capture public metadata before signing URLs and applying site-specific hooks.
    preview = record_preview(record_id, record)
    data = await get_record_data(request, record)
    values = {
        "open_graph": preview,
        "title": data.meta_data["title"],
        "meta_title": data.meta_data["meta_title"],
        "meta_description": data.meta_data["meta_description"],
        "meta_data": data.meta_data,
        "record_and_types": data.record_and_types,
        "record_pagination": pagination,
    }
    context = await get_context(request, values, "record")
    return templates.TemplateResponse(request, "records/record.html", context)


async def records_get_misc(request: Request):
    """Both historical /html/ and /json/ URLs serve indented JSON as text."""
    record_id = request.path_params["record_id"]
    view = request.path_params["type"]
    validate_proxy_id(record_id)
    if view not in {"record_original", "record", "meta_data", "record_and_types"}:
        raise HTTPException(404, detail="type not found")

    record = await api.proxies_record_get_by_id(request, record_id)
    # Serialize the original before hooks mutate it. All views still run the hooks.
    original = json.dumps(record, indent=4, ensure_ascii=False) if view == "record_original" else None
    data = await get_record_data(request, record)
    if original is not None:
        return PlainTextResponse(original)
    return PlainTextResponse(json.dumps(data._asdict()[view], indent=4, ensure_ascii=False))

"""
Default home endpoint
"""

from starlette.requests import Request
from maya.core.templates import templates
from maya.core.context import get_context
from maya.core.open_graph import page_preview


async def index(request: Request):
    context_values = {"title": "Home"}
    context = await get_context(request, context_values=context_values)
    context["open_graph"] = page_preview("/")
    return templates.TemplateResponse(request, "home.html", context)

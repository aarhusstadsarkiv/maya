"""Outbound mail via the API."""

from maya.api import client
from maya.core.dynamic_settings import settings
from maya.core.logging import get_log

log = get_log()


async def mail_post(data: dict):
    if settings.get("send_mail_disabled"):
        log.info("send_mail_disabled is set to True. Mail was NOT sent.")
        return None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    return await client.request_json("POST", "/operations/mail", json=data, headers=headers)

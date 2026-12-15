"""Validate account forms before sending them to the API."""

from starlette.requests import Request

from maya.api.errors import OpenAwsException
from maya.core.translate import translate


async def validate_passwords(request: Request):
    """
    Validate that the passwords match and are at least 8 characters long.
    This is also validated on the API side. But in some cases we want to
    validate it on the client side as well.
    """

    form = await request.form()
    password_1 = str(form.get("password"))
    password_2 = str(form.get("password_2"))

    if password_1 != password_2:
        raise OpenAwsException(
            400,
            translate("Passwords do not match."),
        )

    if len(password_1) < 8:
        raise OpenAwsException(
            400,
            translate("Password should be at least 8 characters long"),
        )


async def validate_user_name(request: Request):
    """
    Validate that the display name is at least 2 characters long.
    """

    form = await request.form()
    first_name = str(form.get("first_name", "")).strip()
    last_name = str(form.get("last_name", "")).strip()

    if len(first_name) < 2 or len(last_name) < 2:
        raise OpenAwsException(
            400,
            translate("First name and last name should be at least 2 characters long"),
        )


async def validate_captcha(request: Request):
    """
    Very simple captcha test.
    """

    form = await request.form()
    captcha = str(form.get("captcha"))

    # Remove all non-digit characters
    captcha = "".join(filter(str.isdigit, captcha))

    if captcha != "8000":
        raise OpenAwsException(
            400,
            translate("Captcha is not correct"),
        )

"""Map API error payloads to localized messages for users."""

from typing import NoReturn

from maya.core.translate import translate


class InvalidApiResponse(Exception):
    """The upstream API returned an unusable response."""


class OpenAwsException(Exception):
    """
    OpenAwsException is used as an exception that is expected.
    E.g. the user is not logged in, or the user tries to register with an invalid password.
    Or for raising an error when the API returns an error.

    raise OpenAwsException(
                422,
                translate("You need to be logged in to view this page."),
    )

    """

    def __init__(self, status_code: int, message: str, text: str = ""):
        self.status_code = status_code
        self.message = message
        self.text = text
        super().__init__(message, status_code, text)

    def __str__(self) -> str:
        return self.message


def raise_openaws_exception(status_code: int, error: dict) -> NoReturn:
    """
    This is used to raise an OpenAwsException when the API returns an error.
    Raise OpenAwsException based on status_code and error from the API error message.
    """

    message = error.get("error_details")
    if isinstance(message, str) and message:
        raise OpenAwsException(status_code, message)

    detail = error.get("detail")
    if status_code == 400 and isinstance(detail, dict):
        detail = detail.get("code")
    elif status_code == 422 and isinstance(detail, list) and detail and isinstance(detail[0], dict):
        detail = detail[0].get("type")
    code = detail if status_code in (400, 422) and isinstance(detail, str) else ""
    raise OpenAwsException(status_code, _get_error_string(code))


def _get_error_string(error: str) -> str:
    # register errors
    if error == "REGISTER_INVALID_PASSWORD":
        return translate("Password should be at least 8 characters long")
    if error == "REGISTER_USER_ALREADY_EXISTS":
        return translate("User already exists. Try to login instead.")
    if error == "value_error.email":
        return translate("Email needs to be correct.")
    if error == "value_error.missing":
        return translate("All fields should be filled out.")

    # verify errors
    if error == "VERIFY_USER_BAD_TOKEN":
        return translate("The token is not valid. You will need to a new token to verify your email.")
    if error == "VERIFY_USER_ALREADY_VERIFIED":
        return translate("User is already verified.")

    # login errors
    if error == "LOGIN_BAD_CREDENTIALS":
        return translate("Email or password is not correct.")
    if error == "LOGIN_USER_NOT_VERIFIED":
        return translate("User is not verified. Please verify your email.")

    # reset password errors
    if error == "RESET_PASSWORD_BAD_TOKEN":
        return translate("The token is not valid. You need to request a new mail with a new token.")
    if error == "RESET_PASSWORD_INVALID_PASSWORD":
        return translate("Password should be at least 8 characters long")

    if error == "Invalid domain url":
        return translate("Invalid settings: Invalid domain url")

    return translate("Unknown error. Please try again later.")

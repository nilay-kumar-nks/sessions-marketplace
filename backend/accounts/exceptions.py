from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework.exceptions import APIException
from rest_framework import status


def custom_exception_handler(exc, context):
    """
    Wrap DRF's default handler so every error (auth, permission, validation,
    not-found, throttling) comes back as:
        {"error": {"code": "<machine_code>", "detail": "<human message>"}}
    This is what the "expired/invalid access token receives a correct API
    error" and "user cannot call creator-only endpoint" requirements check.
    """
    response = exception_handler(exc, context)

    if response is None:
        return None

    code = getattr(exc, "code", None) or getattr(exc, "default_code", None) or exc.__class__.__name__
    detail = response.data.get("detail", response.data) if isinstance(response.data, dict) else response.data

    response.data = {
        "error": {
            "code": str(code),
            "detail": detail,
            "status": response.status_code,
        }
    }
    return response


class AppError(APIException):
    """
    Base class for domain errors we want mapped to clean HTTP responses.
    Subclassing DRF's APIException (rather than a plain Exception) means
    it flows through the normal DRF exception pipeline above and gets the
    same {"error": {...}} envelope as auth/permission errors, instead of
    surfacing as an unhandled 500.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "app_error"

    def __init__(self, detail):
        self.code = getattr(self, "code", self.default_code)
        super().__init__(detail, code=self.code)

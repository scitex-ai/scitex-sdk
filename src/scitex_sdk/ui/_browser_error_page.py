"""Add the app's error screen to plain Django browser responses."""

from http import HTTPStatus

try:
    from django.conf import settings
    from django.template.loader import render_to_string
    from django.utils.cache import patch_vary_headers
except ImportError as exc:
    raise ImportError("Browser error pages require scitex-sdk[gui]") from exc

_REQUEST_HEADERS = ("Accept", "Sec-Fetch-Mode", "X-Requested-With")


class BrowserErrorPageMiddleware:
    """Django opt-in for displaying plain errors in the app's own header."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        content_type = response.get("Content-Type", "").split(";", 1)[0].lower()
        if (
            not 400 <= response.status_code <= 599
            or response.streaming
            or response.get("Content-Encoding")
            or response.get("Content-Disposition")
            or content_type not in {"text/plain", "text/html"}
        ):
            return response
        if content_type == "text/html" and response.content.lstrip().startswith(b"<"):
            return response

        patch_vary_headers(response, _REQUEST_HEADERS)
        if request.method == "HEAD" or not self.is_navigation(request):
            return response

        self.render_page(request, response)
        return response

    @staticmethod
    def is_navigation(request):
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return False
        mode = request.headers.get("Sec-Fetch-Mode")
        if mode is not None:
            return mode == "navigate" and request.accepts("text/html")
        return "text/html" in request.headers.get("Accept", "") and request.accepts(
            "text/html"
        )

    @staticmethod
    def render_page(request, response):
        status = response.status_code
        try:
            heading = HTTPStatus(status).phrase
        except ValueError:
            heading = "Request failed"
        message = response.content.decode(response.charset, errors="replace").strip()
        if status >= 500:
            message = "The app could not complete your request. Please try again."
        context = {
            "error_heading": heading,
            "error_message": message,
            "error_app_title": getattr(
                settings, "SCITEX_ERROR_PAGE_TITLE", "Workspace"
            ),
            "error_app_header": getattr(settings, "SCITEX_ERROR_PAGE_HEADER", ""),
            "error_charset": settings.DEFAULT_CHARSET,
            "error_back_url": getattr(settings, "SCITEX_ERROR_PAGE_HOME", None)
            or request.META.get("SCRIPT_NAME", "") + "/",
        }
        response["Content-Type"] = f"text/html; charset={settings.DEFAULT_CHARSET}"
        response.content = render_to_string(
            "scitex_sdk/ui/browser_error_page.html", context, request=request
        )
        for header in (
            "Content-Length",
            "ETag",
            "Content-MD5",
            "Content-Digest",
            "Repr-Digest",
        ):
            if header in response:
                del response[header]

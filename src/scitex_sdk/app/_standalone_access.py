"""Browser login for a standalone server bound outside loopback."""

from hashlib import sha256
from secrets import compare_digest

try:
    from django.conf import settings
    from django.core.signing import BadSignature, TimestampSigner
    from django.http import HttpResponse, HttpResponseForbidden
    from django.shortcuts import render
    from django.utils.cache import add_never_cache_headers
    from django.views.decorators.csrf import csrf_protect
    from django.views.decorators.debug import sensitive_post_parameters
except ImportError as exc:
    raise ImportError("Standalone login requires scitex-sdk[gui]") from exc

LOGIN_PATH = "/_scitex/access/"
_SESSION_AGE = 12 * 60 * 60
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


class StandaloneAccessMiddleware:
    """Require a signed browser session before reaching apps or their files."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.code = settings.SCITEX_STANDALONE_ACCESS_TOKEN
        suffix = sha256(self.code.encode()).hexdigest()[:16]
        self.cookie = f"scitex_access_{suffix}"
        self.signer = TimestampSigner(
            key=self.code, salt="scitex-standalone-access", fallback_keys=[]
        )
        self.login = sensitive_post_parameters("code")(csrf_protect(self.login_view))

    def __call__(self, request):
        request.get_host()
        if request.path_info == LOGIN_PATH:
            response = self.login(request)
        elif not self.has_access(request):
            if request.method == "GET" and "text/html" in request.headers.get(
                "Accept", ""
            ):
                response = self.login(request)
            else:
                response = HttpResponse("Standalone access required.", status=401)
        elif request.method not in _SAFE_METHODS and not self.same_origin(request):
            response = HttpResponseForbidden("Cross-origin request refused.")
        else:
            response = self.get_response(request)
        add_never_cache_headers(response)
        return response

    def has_access(self, request):
        receipt = request.COOKIES.get(self.cookie)
        if not receipt:
            return False
        try:
            return self.signer.unsign(receipt, max_age=_SESSION_AGE) == "granted"
        except BadSignature:
            return False

    @staticmethod
    def same_origin(request):
        if request.headers.get("Sec-Fetch-Site") in {"same-site", "cross-site"}:
            return False
        origin = request.headers.get("Origin")
        return origin is None or origin == f"{request.scheme}://{request.get_host()}"

    def login_view(self, request):
        invalid = request.method == "POST"
        mount = request.META.get("SCRIPT_NAME", "")
        if invalid:
            submitted = request.POST.get("code", "").strip().encode()
            if compare_digest(submitted, self.code.encode()):
                response = HttpResponse(status=303, headers={"Location": mount + "/"})
                response.set_cookie(
                    self.cookie,
                    self.signer.sign("granted"),
                    max_age=_SESSION_AGE,
                    secure=request.is_secure(),
                    httponly=True,
                    samesite="Strict",
                )
                return response
        return render(
            request,
            "scitex_sdk/ui/standalone_access.html",
            {"access_action": mount + LOGIN_PATH, "invalid": invalid},
            status=401,
        )

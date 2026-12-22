"""API root and brand logos."""
from django.http import HttpResponse
from apps.core.api import ApiError, api_path, api_re_path, endpoint
from apps.core.brand import logo_bytes


@endpoint("GET")
def root(request):
    return {"message": "Wild Hound Club API"}


@endpoint("GET")
def logo(request, size: str):
    if size not in ("192", "512"):
        raise ApiError(404, "Unknown logo size")
    data = logo_bytes(int(size))
    if not data:
        raise ApiError(503, "Logo unavailable right now")
    resp = HttpResponse(data, content_type="image/png")
    resp["Cache-Control"] = "public, max-age=86400"
    return resp


urlpatterns = [
    api_path("", root),
    api_re_path(r"brand/logo-(?P<size>[^/]+)\.png", logo),
]

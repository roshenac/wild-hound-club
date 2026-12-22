"""The API layer: DRF views whose requests and responses behave exactly like the FastAPI app did.

- Request bodies and responses use the existing Pydantic models (backend/models/*), so JSON stays identical.
- Errors keep FastAPI's shapes: {"detail": "..."} and 422 {"detail": [{type, loc, msg, input, ...}]}.
- Unknown /api paths -> 404 {"detail": "Not Found"}; wrong method -> 405 {"detail": "Method Not Allowed"}.

Usage:
    @endpoint("GET", access="member", response=list[SkillRef])
    def list_skills(request): ...
    urlpatterns = [api_path("skills", list_skills, other_method_endpoint)]
"""
import datetime as dt
import json
import logging
import uuid
from decimal import Decimal
from enum import Enum
from http import HTTPStatus
from typing import Any, Callable, Optional

from django.http import HttpResponse, HttpResponseBase
from django.urls import path as django_path, re_path
from django.views.decorators.csrf import csrf_exempt
from pydantic import TypeAdapter, ValidationError
from pydantic_core import to_jsonable_python
from rest_framework import exceptions as drf_exc
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """FastAPI's HTTPException: status + detail (+ optional headers)."""

    def __init__(self, status: int, detail: Any = None, headers: Optional[dict] = None):
        super().__init__(detail)
        self.status = status
        self.detail = HTTPStatus(status).phrase if detail is None else detail
        self.headers = headers or {}


class RequestInvalid(Exception):
    """FastAPI's RequestValidationError (422)."""

    def __init__(self, errors: list[dict]):
        super().__init__("invalid request")
        self.errors = errors


def _errors(exc: ValidationError, prefix: tuple) -> list[dict]:
    return [{**e, "loc": [*prefix, *e.get("loc", ())]} for e in exc.errors(include_url=False)]


def exception_handler(exc, context):
    """REST_FRAMEWORK["EXCEPTION_HANDLER"]."""
    if isinstance(exc, ApiError):
        return Response({"detail": exc.detail}, status=exc.status, headers=exc.headers)
    if isinstance(exc, RequestInvalid):
        return Response({"detail": jsonable(exc.errors)}, status=422)
    if isinstance(exc, (drf_exc.NotFound,)):
        return Response({"detail": "Not Found"}, status=404)
    if isinstance(exc, drf_exc.MethodNotAllowed):
        return Response({"detail": "Method Not Allowed"}, status=405)
    if isinstance(exc, drf_exc.APIException):
        return Response({"detail": str(exc.detail)}, status=exc.status_code)
    return None  # unexpected: Django's 500 handler (plain "Internal Server Error", logged)


class Endpoint:
    def __init__(self, fn: Callable, method: str, access: str, body: Any, response: Any, status: int,
                 query: Any, file_field: Optional[str], bare_204: bool = False, path: Optional[dict] = None):
        self.bare_204 = bare_204
        self.path = {k: TypeAdapter(t) for k, t in (path or {}).items()}
        self.fn, self.method, self.access, self.status = fn, method.upper(), access, status
        self.body = TypeAdapter(body) if body is not None else None
        self.response = TypeAdapter(response) if response is not None else None
        self.query = TypeAdapter(query) if query is not None else None
        self.file_field = file_field
        self.__name__ = fn.__name__


def endpoint(method: str, *, access: str = "public", body: Any = None, response: Any = None, status: int = 200,
             query: Any = None, file: Optional[str] = None, bare_204: bool = False, path: Optional[dict] = None):
    """access: public | session (signed-in user) | member (provisioned member) | admin.
    body/response/query: Pydantic models (or list[...] types). file: name of a required multipart file field.
    bare_204: the FastAPI handler returns an explicit Response(status_code=204), which carries no Content-Type;
    a FastAPI handler that just returns None on a 204 route sends Content-Type: application/json (the default).
    path: typed path parameters, e.g. {"n": int}; like FastAPI, their errors come back together with the body's."""
    return lambda fn: Endpoint(fn, method, access, body, response, status, query, file, bare_204, path)


def _parse_body(request, ep: Endpoint):
    raw = request.body
    if not raw:
        raise RequestInvalid([{"type": "missing", "loc": ["body"], "msg": "Field required", "input": None}])
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RequestInvalid([{"type": "json_invalid", "loc": ["body", e.pos], "msg": "JSON decode error",
                               "input": {}, "ctx": {"error": e.msg}}])
    try:
        return ep.body.validate_python(data)
    except ValidationError as e:
        raise RequestInvalid(_errors(e, ("body",)))


def _render(ep: Endpoint, result: Any):
    if isinstance(result, HttpResponseBase):
        return result
    if ep.status == 204:
        resp = HttpResponse(status=204)
        if ep.bare_204:
            del resp["Content-Type"]
        else:
            resp["Content-Type"] = "application/json"
        return resp
    if ep.response is not None:
        data = ep.response.dump_python(ep.response.validate_python(result, from_attributes=True), mode="json")
    else:
        data = to_jsonable_python(result)
    return Response(data, status=ep.status)


class _ApiView(APIView):
    endpoints: dict[str, Endpoint] = {}
    authentication_classes = [SessionAuthentication]
    permission_classes: list = []

    def _run(self, request, **kwargs):
        from apps.core.access import resolve_access

        ep = self.endpoints[request.method]
        request.member = resolve_access(request, ep.access)
        errors = []
        for name, adapter in ep.path.items():
            try:
                kwargs[name] = adapter.validate_python(kwargs[name])
            except ValidationError as e:
                errors += _errors(e, ("path", name))
        try:
            request.payload = _parse_body(request, ep) if ep.body is not None else None
        except RequestInvalid as e:
            errors += e.errors
        if errors:
            raise RequestInvalid(errors)
        if ep.query is not None:
            try:
                request.params = ep.query.validate_python(dict(request.query_params.items()))
            except ValidationError as e:
                # FastAPI checks each query parameter on its own: a missing one reports input None, not the whole query
                raise RequestInvalid([{**x, "input": None} if x["type"] == "missing" else x for x in _errors(e, ("query",))])
        if ep.file_field is not None and ep.file_field not in request.FILES:
            raise RequestInvalid([{"type": "missing", "loc": ["body", ep.file_field], "msg": "Field required",
                                   "input": None}])
        return _render(ep, ep.fn(request, **kwargs))


def api_path(route: str, *endpoints: Endpoint):
    """One URL with one Endpoint per HTTP method (path is relative to /api/)."""
    return django_path(f"api/{route}", _view(endpoints))


def api_re_path(regex: str, *endpoints: Endpoint):
    """Like api_path, for a regular expression relative to /api/ (named groups become arguments)."""
    return re_path(rf"^api/{regex}$", _view(endpoints))


def _view(endpoints):
    table = {ep.method: ep for ep in endpoints}
    attrs = {"endpoints": table}
    for m in table:
        attrs[m.lower()] = lambda self, request, **kw: self._run(request, **kw)
    if "GET" in table:
        attrs["head"] = attrs["get"]
    return type(f"Api_{endpoints[0].__name__}", (_ApiView,), attrs).as_view()


@csrf_exempt  # an API path (any method) that matches nothing: never a CSRF page
def not_found(request, *args, **kwargs):
    """FastAPI/Starlette redirect_slashes: when a path does not match but the same path with its trailing slash
    added or removed does, answer 307 to that path (query string kept, no body); otherwise 404."""
    from django.urls import Resolver404, resolve

    path = request.path_info
    alt = path[:-1] if path.endswith("/") else path + "/"
    if path != "/":
        try:
            match = resolve(alt)
        except Resolver404:
            match = None
        if match is not None and match.func is not not_found:
            query = request.META.get("QUERY_STRING", "")
            resp = HttpResponse(status=307)
            del resp["Content-Type"]
            resp["Location"] = request.build_absolute_uri(alt) + (f"?{query}" if query else "")
            return resp
    return HttpResponse(json.dumps({"detail": "Not Found"}), status=404, content_type="application/json")


def server_error(request, *args, **kwargs):
    return HttpResponse("Internal Server Error", status=500, content_type="text/plain; charset=utf-8")


def jsonable(obj: Any) -> Any:
    """FastAPI's jsonable_encoder for plain data: what a FastAPI endpoint returning a dict sent (datetimes as
    isoformat(), Decimal as int or float, UUID as str)."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (dt.datetime, dt.date, dt.time)):
        return obj.isoformat()
    if isinstance(obj, dt.timedelta):
        return obj.total_seconds()
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, Decimal):
        return int(obj) if obj.as_tuple().exponent >= 0 else float(obj)
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, bytes):
        return obj.decode()
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    try:  # anything else, as FastAPI does: dict(obj), else vars(obj) (a ValueError in an error's ctx becomes {})
        return jsonable(dict(obj))
    except Exception:
        return jsonable(vars(obj))


def row(obj) -> dict:
    """A model instance as a dict keyed by column name (the shape the old data layer returned)."""
    return {f.column: getattr(obj, f.attname) for f in obj._meta.concrete_fields}

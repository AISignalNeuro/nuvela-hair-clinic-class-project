"""JSON API plumbing: response envelope, errors, JSON body parsing, JWT auth and role checks.

Responses keep the shape the React frontend already uses:
    { "status": "ok", "data": ..., "meta"?: ... }   and   { "status": "error", "message": ..., "errors"?: [...] }
"""
import json
import logging
from datetime import datetime, timezone as dt_timezone
from functools import wraps

import jwt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger("nuvela.api")


class ApiError(Exception):
    def __init__(self, status, message, errors=None):
        super().__init__(message)
        self.status, self.message, self.errors = status, message, errors

    @classmethod
    def from_form(cls, form):
        errors = [{"field": field if field != "__all__" else "", "message": str(msg)} for field, msgs in form.errors.items() for msg in msgs]
        return cls(422, "Validation failed", errors)


def ok(data, meta=None, status=200, headers=None):
    body = {"status": "ok", "data": data}
    if meta is not None:
        body["meta"] = meta
    return JsonResponse(body, status=status, headers=headers, json_dumps_params={"ensure_ascii": False})


def created(data):
    return ok(data, status=201)


def no_content():
    return JsonResponse({}, status=204)


def error_response(status, message, errors=None):
    body = {"status": "error", "message": message}
    if errors:
        body["errors"] = errors
    return JsonResponse(body, status=status)


def json_body(request):
    if not request.body:
        return {}
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError) as error:
        raise ApiError(400, "Request body is not valid JSON") from error
    if not isinstance(data, dict):
        raise ApiError(400, "Request body must be a JSON object")
    return data


def page_params(request, default_limit=12, max_limit=50):
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except ValueError:
        page = 1
    try:
        limit = min(max_limit, max(1, int(request.GET.get("limit", default_limit))))
    except ValueError:
        limit = default_limit
    return page, limit


def paginate_queryset(queryset, page, limit):
    total = queryset.count()
    start = (page - 1) * limit
    meta = {"page": page, "limit": limit, "total": total, "pages": max(1, -(-total // limit))}
    return list(queryset[start : start + limit]), meta


# --- JWT -------------------------------------------------------------------------------------
def issue_access_token(user):
    now = datetime.now(dt_timezone.utc)
    payload = {"sub": str(user.pk), "role": user.role, "type": "access", "iat": now, "exp": now + settings.JWT["ACCESS_TTL"]}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT["ALGORITHM"])


def user_from_request(request):
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme != "Bearer" or not token:
        return None
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT["ALGORITHM"]])
    except jwt.PyJWTError as error:
        raise ApiError(401, "Session expired, please sign in again") from error
    if payload.get("type") != "access":
        raise ApiError(401, "Invalid token")
    user = get_user_model().objects.filter(pk=payload.get("sub"), is_active=True).first()
    if user is None:
        raise ApiError(401, "Authentication required")
    return user


def api_view(methods=("GET",), auth="none", roles=None, cache_seconds=None):
    """auth: "none" | "optional" | "required"; roles: allowed User.role values."""

    def decorator(view):
        @csrf_exempt
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in methods:
                return error_response(405, f"Method {request.method} not allowed")
            try:
                try:
                    request.api_user = user_from_request(request)
                except ApiError:
                    if auth == "required":
                        raise
                    request.api_user = None
                if auth == "required" and request.api_user is None:
                    raise ApiError(401, "Authentication required")
                if roles and (request.api_user is None or request.api_user.role not in roles):
                    raise ApiError(403, "You do not have access to this resource")
                response = view(request, *args, **kwargs)
            except ApiError as error:
                if error.status >= 500:
                    logger.error("%s %s → %s", request.method, request.path, error.message)
                return error_response(error.status, error.message, error.errors)
            except (Http404, ObjectDoesNotExist):
                return error_response(404, "Resource not found")
            except PermissionDenied:
                return error_response(403, "You do not have access to this resource")
            except Exception:  # noqa: BLE001
                logger.exception("Unhandled API error on %s %s", request.method, request.path)
                return error_response(500, "Internal server error")
            if cache_seconds and request.method == "GET" and response.status_code == 200:
                response.headers["Cache-Control"] = f"public, max-age={cache_seconds}, stale-while-revalidate=300"
                response.headers["Vary"] = "Accept-Language"
            return response

        return wrapper

    return decorator


STAFF_ROLES = ("ADMIN", "EDITOR", "RECEPTIONIST", "DOCTOR")
EDITOR_ROLES = ("ADMIN", "EDITOR")
ADMIN_ROLES = ("ADMIN",)

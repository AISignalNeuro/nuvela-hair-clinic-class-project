"""Project middleware: content language (cookie) and request logging."""
import logging
import time

from django.conf import settings

from .utils import client_ip

request_logger = logging.getLogger("nuvela.requests")


def is_api(request):
    return request.path.startswith("/api/")


def resolve_locale(request):
    """?lang= → language cookie (website only; the API is stateless) → Accept-Language → English."""
    locales = settings.CONTENT_LOCALES
    wanted = (request.GET.get("lang") or "")[:2].lower()
    if wanted in locales:
        return wanted
    cookie = "" if is_api(request) else request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "")
    if cookie in locales:
        return cookie
    header = request.META.get("HTTP_ACCEPT_LANGUAGE", "")
    for part in header.split(","):
        code = part.split(";")[0].strip()[:2].lower()
        if code in locales:
            return code
    return "en"


class ContentLanguageMiddleware:
    """Sets request.content_locale (en/tr/ar) and remembers an explicit ?lang= choice in a cookie."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.content_locale = resolve_locale(request)
        response = self.get_response(request)
        explicit = (request.GET.get("lang") or "")[:2].lower()
        if explicit in settings.CONTENT_LOCALES and not is_api(request) and request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) != explicit:
            response.set_cookie(
                settings.LANGUAGE_COOKIE_NAME,
                explicit,
                max_age=settings.LANGUAGE_COOKIE_AGE,
                samesite="Lax",
                secure=settings.SESSION_COOKIE_SECURE,
            )
        response.headers.setdefault("Content-Language", request.content_locale)
        return response


class RequestLogMiddleware:
    """Writes one line per request to logs/requests.log (method, path, status, time, user, IP)."""

    SKIP_PREFIXES = ("/static/", "/media/", "/favicon")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.perf_counter()
        response = self.get_response(request)
        if not request.path.startswith(self.SKIP_PREFIXES):
            user = getattr(request, "user", None)
            who = str(user.pk) if user is not None and user.is_authenticated else "anonymous"
            api_user = getattr(request, "api_user", None)
            if api_user is not None:
                who = str(api_user.pk)
            elapsed = (time.perf_counter() - started) * 1000
            level = logging.WARNING if response.status_code >= 400 else logging.INFO
            request_logger.log(
                level,
                "%s %s %s %.0fms user=%s ip=%s",
                request.method,
                request.get_full_path()[:300],
                response.status_code,
                elapsed,
                who,
                client_ip(request),
            )
        return response

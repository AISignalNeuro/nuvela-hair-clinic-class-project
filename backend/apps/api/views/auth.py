"""Sign-in for the React frontend: SMS code, Google, staff password, token refresh/logout, profile."""
import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.signals import user_logged_in

from apps.accounts.models import OtpPurpose, RefreshToken
from apps.accounts.services import OtpThrottled, check_phone_code, send_phone_code, send_verification_email
from apps.core.throttle import hit, ip_key
from apps.core.utils import normalize_phone

from .. import forms as f
from ..http import ApiError, api_view, created, issue_access_token, json_body, ok
from ..serializers import user_view

logger = logging.getLogger("nuvela.api")
User = get_user_model()


def _form(form_class, request):
    form = form_class(f.snake_case(json_body(request)))
    if not form.is_valid():
        raise ApiError.from_form(form)
    return form.cleaned_data


def _limit(request, scope, limit=10, window=600):
    if not hit(ip_key(request, f"api-{scope}"), limit, window):
        raise ApiError(429, "Too many requests. Please wait a few minutes.")


def session_payload(request, user):
    user_logged_in.send(sender=User, request=request, user=user)
    return {"user": user_view(user), "accessToken": issue_access_token(user), "refreshToken": RefreshToken.objects.issue(user)}


def _phone(raw):
    phone = normalize_phone(raw)
    if not phone:
        raise ApiError(400, "Please enter a valid phone number")
    return phone


@api_view(methods=("POST",))
def request_otp(request):
    _limit(request, "otp")
    data = _form(f.PhoneApiForm, request)
    try:
        return ok(send_phone_code(_phone(data["phone"]), OtpPurpose.LOGIN))
    except OtpThrottled as error:
        raise ApiError(429, "Too many codes requested. Please wait a few minutes.") from error


@api_view(methods=("POST",))
def verify_otp(request):
    _limit(request, "otp")
    data = _form(f.VerifyOtpApiForm, request)
    phone = _phone(data["phone"])
    if not check_phone_code(phone, data["code"], OtpPurpose.LOGIN):
        raise ApiError(401, "The code is incorrect or has expired")
    user, _ = User.objects.get_or_create_for_phone(phone)
    if not user.is_active:
        raise ApiError(403, "This account has been disabled")
    if not user.phone_verified:
        user.mark_phone_verified()
    return ok(session_payload(request, user))


@api_view(methods=("POST",))
def login(request):
    _limit(request, "login")
    data = _form(f.PasswordLoginApiForm, request)
    user = authenticate(request, username=data["email"], password=data["password"])
    if user is None:
        raise ApiError(401, "Invalid email or password")
    return ok(session_payload(request, user))


@api_view(methods=("POST",))
def register(request):
    _limit(request, "register", 10, 3600)
    data = _form(f.RegisterApiForm, request)
    email = data["email"].lower()
    if User.objects.filter(email__iexact=email).exists():
        raise ApiError(409, "An account with this e-mail already exists")
    phone = None
    if data.get("phone"):
        phone = _phone(data["phone"])
        if User.objects.filter(phone=phone).exists():
            raise ApiError(409, "This phone number is already registered")
    user = User.objects.create_user(email=email, password=data["password"], full_name=data["full_name"], phone=phone, locale=data.get("locale") or "en")
    send_verification_email(user)
    logger.info("API registration user=%s", user.pk)
    return created(session_payload(request, user))


def _verify_google_token(id_token):
    if not settings.GOOGLE_CLIENT_ID:
        raise ApiError(501, "Google sign-in is not configured on this server")
    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": id_token})
    try:
        with urllib.request.urlopen(url, timeout=8) as response:  # noqa: S310 - fixed Google endpoint
            payload = json.loads(response.read())
    except Exception as error:  # noqa: BLE001
        raise ApiError(401, "Invalid Google credential") from error
    if payload.get("aud") != settings.GOOGLE_CLIENT_ID or payload.get("email_verified") not in ("true", True):
        raise ApiError(401, "Invalid Google credential")
    return {"google_id": payload["sub"], "email": payload["email"].lower(), "full_name": payload.get("name", ""), "avatar_url": payload.get("picture", "")}


@api_view(methods=("POST",))
def google(request):
    profile = _verify_google_token(_form(f.GoogleApiForm, request)["id_token"])
    user = User.objects.filter(google_id=profile["google_id"]).first() or User.objects.filter(email__iexact=profile["email"]).first()
    if user is None:
        user = User.objects.create_user(provider="GOOGLE", email_verified_at=None, **profile)
        user.mark_email_verified()
    else:
        user.google_id = profile["google_id"]
        user.full_name = user.full_name or profile["full_name"]
        user.avatar_url = user.avatar_url or profile["avatar_url"]
        user.save()
    if not user.is_active:
        raise ApiError(403, "This account has been disabled")
    return ok(session_payload(request, user))


@api_view(methods=("POST",))
def refresh(request):
    data = _form(f.RefreshApiForm, request)
    user, new_token = RefreshToken.objects.rotate(data["refresh_token"])
    if user is None:
        raise ApiError(401, "Session expired, please sign in again")
    return ok({"accessToken": issue_access_token(user), "refreshToken": new_token})


@api_view(methods=("POST",))
def logout(request):
    token = f.snake_case(json_body(request)).get("refresh_token")
    if token:
        RefreshToken.objects.revoke(str(token))
    return ok({"loggedOut": True})


@api_view(methods=("GET", "PATCH"), auth="required")
def me(request):
    user = request.api_user
    if request.method == "GET":
        return ok(user_view(user))
    data = {k: v for k, v in _form(f.UpdateMeApiForm, request).items() if v not in (None, "")}
    if "email" in data:
        email = data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise ApiError(409, "Another account already uses this e-mail")
        if email != user.email:
            user.email, user.email_verified_at = email, None
    user.full_name = data.get("full_name", user.full_name)
    user.locale = data.get("locale", user.locale)
    user.save()
    if "email" in data and not user.email_verified:
        send_verification_email(user)
    return ok(user_view(user))

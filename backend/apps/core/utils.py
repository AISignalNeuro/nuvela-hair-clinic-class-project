"""Small helpers: phone normalisation, references, hashing, pagination."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime

from django.conf import settings
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator

REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def normalize_phone(value):
    """Normalises a phone number to "+<digits>". Local Turkish numbers become +90…; None if invalid."""
    if not value:
        return None
    digits = re.sub(r"[^\d+]", "", str(value))
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if not digits.startswith("+"):
        if digits.startswith("0") and len(digits) == 11:
            digits = "+90" + digits[1:]
        elif len(digits) == 10 and digits.startswith("5"):
            digits = "+90" + digits
        else:
            digits = "+" + digits
    count = len(re.sub(r"\D", "", digits))
    return digits if 8 <= count <= 15 else None


def make_reference(prefix="NV"):
    """Human-friendly reference such as "NV-26K7Q2M"."""
    body = "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(5))
    return f"{prefix}-{datetime.now():%y}{body}"


def random_digits(length=6):
    return "".join(secrets.choice("0123456789") for _ in range(length))


def random_token(nbytes=48):
    return secrets.token_urlsafe(nbytes)


def keyed_hash(value, purpose="token"):
    """HMAC-SHA256 with the project secret; used to store OTP codes and refresh tokens."""
    key = f"{settings.SECRET_KEY}:{purpose}".encode()
    return hmac.new(key, str(value).encode(), hashlib.sha256).hexdigest()


def safe_equal(a, b):
    return hmac.compare_digest(str(a), str(b))


def paginate(request, queryset, per_page=10, param="page"):
    """Django Paginator wrapper that never raises for bad page numbers."""
    paginator = Paginator(queryset, per_page)
    number = request.GET.get(param, 1)
    try:
        return paginator.page(number)
    except PageNotAnInteger:
        return paginator.page(1)
    except EmptyPage:
        return paginator.page(paginator.num_pages)


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")

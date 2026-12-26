"""Account workflows shared by the website views and the JSON API."""
import logging

from django.conf import settings

from apps.core.notifications import send_sms, send_templated_email

from .managers import OtpThrottled
from .models import OtpCode
from .tokens import email_verification_path

logger = logging.getLogger("nuvela.accounts")

__all__ = ["OtpThrottled", "send_verification_email", "send_phone_code", "check_phone_code"]


def send_verification_email(user):
    if not user.email:
        return False
    link = f"{settings.PUBLIC_URL}{email_verification_path(user)}"
    logger.info("Verification e-mail requested for user=%s", user.pk)
    return send_templated_email(user.email, "Confirm your e-mail address · Nuvela", "emails/verify_email", {"user": user, "link": link})


def send_phone_code(phone, purpose, user=None):
    """Issues and sends an SMS code. Returns the response payload; raises OtpThrottled."""
    otp, code = OtpCode.objects.issue(phone, purpose, user=user)
    minutes = settings.OTP["TTL_MINUTES"]
    send_sms(phone, f"Nuvela verification code: {code}. It expires in {minutes} minutes.")
    logger.info("SMS code issued phone=%s purpose=%s", phone, purpose)
    payload = {"sent": True, "expiresIn": minutes * 60}
    if settings.OTP["DEV_ECHO"]:
        payload["devCode"] = code
    return payload


def check_phone_code(phone, code, purpose):
    otp = OtpCode.objects.latest_usable(phone, purpose)
    valid = bool(otp and otp.check_code(code))
    logger.info("SMS code check phone=%s purpose=%s valid=%s", phone, purpose, valid)
    return valid

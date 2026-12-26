"""E-mail and SMS sending with templates and logging. Failures are logged, never raised to the user."""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .sms import get_sms_backend

logger = logging.getLogger("nuvela.notifications")


def send_templated_email(to, subject, template, context=None):
    """Renders templates/<template>.txt (and .html if present) and sends it."""
    if not to:
        return False
    context = {"public_url": settings.PUBLIC_URL, **(context or {})}
    body = render_to_string(f"{template}.txt", context)
    try:
        html = render_to_string(f"{template}.html", context)
    except Exception:  # noqa: BLE001 - the HTML part is optional
        html = None
    message = EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL, [to])
    if html:
        message.attach_alternative(html, "text/html")
    try:
        message.send()
        logger.info("E-mail '%s' sent to %s", subject, to)
        return True
    except Exception:  # noqa: BLE001
        logger.exception("E-mail '%s' to %s failed", subject, to)
        return False


def send_sms(phone, text):
    if not phone:
        return False
    try:
        get_sms_backend().send(phone, text)
        logger.info("SMS sent to %s", phone)
        return True
    except Exception:  # noqa: BLE001
        logger.exception("SMS to %s failed", phone)
        return False

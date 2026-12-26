"""Pluggable SMS backends. Set SMS_BACKEND to a dotted path of a BaseSmsBackend subclass."""
import logging

from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger("nuvela.sms")


class BaseSmsBackend:
    def send(self, phone, text):  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleSmsBackend(BaseSmsBackend):
    """Development backend: writes every message to logs/sms.log and the console."""

    def send(self, phone, text):
        logger.info("SMS to %s: %s", phone, text)
        return True


class MemorySmsBackend(BaseSmsBackend):
    """Test backend: keeps messages in `outbox` (like Django's locmem e-mail backend)."""

    outbox = []

    def send(self, phone, text):
        MemorySmsBackend.outbox.append({"phone": phone, "text": text})
        return True


def get_sms_backend():
    return import_string(settings.SMS_BACKEND)()

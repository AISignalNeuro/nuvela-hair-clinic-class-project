"""Cache-based rate limiting for forms and API endpoints."""
import logging
import time

from django.core.cache import cache

from .utils import client_ip

logger = logging.getLogger("nuvela.security")


def hit(key, limit, window_seconds):
    """Counts one hit for `key`; returns True while the caller is still under the limit."""
    bucket = f"rl:{key}:{int(time.time() // window_seconds)}"
    added = cache.add(bucket, 1, window_seconds)
    count = 1 if added else cache.incr(bucket)
    if count > limit:
        logger.warning("Rate limit exceeded for %s (%s/%ss)", key, limit, window_seconds)
        return False
    return True


def ip_key(request, scope):
    return f"{scope}:{client_ip(request)}"

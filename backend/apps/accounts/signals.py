"""Security logging for sign-in events, and role → group syncing."""
import logging

from django.apps import apps
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver

from apps.core.utils import client_ip

from .models import User
from .roles import assign_role_group, sync_role_groups

security = logging.getLogger("nuvela.security")


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    security.info("Login ok user=%s role=%s ip=%s", user.pk, user.role, client_ip(request) if request else "-")


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    security.info("Logout user=%s", getattr(user, "pk", None))


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    who = credentials.get("username") or credentials.get("email") or "?"
    security.warning("Login failed for %s ip=%s", who, client_ip(request) if request else "-")


@receiver(post_save, sender=User)
def keep_role_group(sender, instance, **kwargs):
    if not kwargs.get("raw"):
        assign_role_group(instance)


@receiver(post_migrate)
def create_role_groups(sender, **kwargs):
    # post_migrate is sent once per app that has models; every permission exists after the last one.
    with_models = [config for config in apps.get_app_configs() if config.models_module is not None]
    if sender.label == with_models[-1].label:
        sync_role_groups()

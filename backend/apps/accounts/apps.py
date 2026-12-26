from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Users and roles, registration, sign-in (password / SMS code), e-mail and phone verification."""

    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Accounts"

    def ready(self):
        from . import signals  # noqa: F401

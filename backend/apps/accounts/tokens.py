from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """Signed, expiring link token. It becomes invalid once the e-mail is verified or changed."""

    key_salt = "apps.accounts.tokens.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.email}{user.email_verified_at}{timestamp}"


email_verification_token = EmailVerificationTokenGenerator()


def email_verification_path(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return reverse("accounts:verify_email", args=[uid, email_verification_token.make_token(user)])

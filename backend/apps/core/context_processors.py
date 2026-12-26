from django.conf import settings

from .models import SiteSetting

LANGUAGE_LABELS = {"en": "EN", "tr": "TR", "ar": "AR"}


def site(request):
    """Clinic settings and the current content language for every template."""
    locale = getattr(request, "content_locale", "en")
    return {
        "site": SiteSetting.objects.current().data,
        "content_locale": locale,
        "content_dir": "rtl" if locale == "ar" else "ltr",
        "content_locales": [(code, LANGUAGE_LABELS[code]) for code in settings.CONTENT_LOCALES],
    }

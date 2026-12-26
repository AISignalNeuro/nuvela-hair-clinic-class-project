"""Base models and translation helpers shared by every app."""
from django.conf import settings
from django.db import models
from django.db.models import Prefetch

DEFAULT_LOCALE = "en"


class Locale(models.TextChoices):
    EN = "en", "English"
    TR = "tr", "Türkçe"
    AR = "ar", "العربية"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


# --- Translations ---------------------------------------------------------------------
# Content models keep language-neutral fields on the main table and copy in a
# "<Model>Translation" table (one row per locale), like the original Prisma schema.


class TranslatableQuerySet(models.QuerySet):
    """QuerySet mixin: prefetch only the requested locale plus the English fallback."""

    def with_translations(self, locale=DEFAULT_LOCALE):
        translation_model = self.model.translations.rel.related_model
        wanted = {locale, DEFAULT_LOCALE}
        return self.prefetch_related(Prefetch("translations", queryset=translation_model.objects.filter(locale__in=wanted)))


class TranslatableMixin:
    """Model mixin: `obj.tr("tr")` returns the best translation row (locale → English → any)."""

    def tr(self, locale=DEFAULT_LOCALE):
        cache = self.__dict__.setdefault("_translation_cache", {})
        if locale not in cache:
            rows = list(self.translations.all())
            cache[locale] = (
                next((t for t in rows if t.locale == locale), None)
                or next((t for t in rows if t.locale == DEFAULT_LOCALE), None)
                or (rows[0] if rows else None)
            )
        return cache[locale]


class TranslationBase(models.Model):
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)

    class Meta:
        abstract = True


# --- Site settings & media --------------------------------------------------------------
class SiteSettingManager(models.Manager):
    def current(self):
        """The single settings row (created on first use)."""
        obj, _ = self.get_or_create(pk=1, defaults={"data": {}})
        return obj


class SiteSetting(models.Model):
    """Clinic contact details, opening hours, map location and socials (single row, JSON)."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SiteSettingManager()

    class Meta:
        db_table = "site_settings"
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self):
        return self.data.get("name", "Site settings")


class Media(models.Model):
    """Images uploaded by editors (journal covers, team photos)."""

    file = models.FileField(upload_to="uploads/%Y/%m/")
    file_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    alt = models.CharField(max_length=255, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="media")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "media"
        ordering = ["-created_at"]
        verbose_name_plural = "media"

    def __str__(self):
        return self.file_name

"""Treatments, packages and before/after cases (multilingual)."""
from django.db import models

from apps.core.models import TimeStampedModel, TranslatableMixin, TranslatableQuerySet, TranslationBase


class ServiceCategory(models.TextChoices):
    HAIR = "hair", "Hair transplant"
    WOMEN = "women", "Women"
    FACIAL = "facial", "Beard & eyebrow"
    TREATMENT = "treatment", "Non-surgical treatment"


class ServiceQuerySet(TranslatableQuerySet):
    def active(self):
        return self.filter(is_active=True)

    def featured(self):
        return self.filter(is_featured=True)

    def in_category(self, category):
        return self.filter(category=category) if category else self


class Service(TranslatableMixin, TimeStampedModel):
    slug = models.SlugField(max_length=80, unique=True)
    category = models.CharField(max_length=20, choices=ServiceCategory.choices)
    icon = models.CharField(max_length=30)
    art = models.CharField(max_length=20, help_text="Illustration used by the website (scalp, female, beard, brow).")
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_popular = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    price_from = models.PositiveIntegerField()
    price_unit = models.CharField(max_length=20, blank=True)
    currency = models.CharField(max_length=3, default="EUR")
    duration_minutes = models.PositiveSmallIntegerField(default=30, help_text="Length of a consultation visit for this treatment.")
    facts = models.JSONField(default=list, blank=True)

    objects = ServiceQuerySet.as_manager()

    class Meta:
        db_table = "services"
        ordering = ["sort_order", "slug"]
        indexes = [models.Index(fields=["category", "is_active"])]

    def __str__(self):
        translation = self.tr()
        return translation.title if translation else self.slug


class ServiceTranslation(TranslationBase):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="translations")
    title = models.CharField(max_length=200)
    short_title = models.CharField(max_length=80)
    tagline = models.CharField(max_length=255)
    summary = models.TextField()
    intro = models.TextField()
    sections = models.JSONField(default=list)
    benefits = models.JSONField(default=list)
    candidates = models.JSONField(default=list)
    steps = models.JSONField(default=list)
    faqs = models.JSONField(default=list)
    meta_title = models.CharField(max_length=200)
    meta_description = models.CharField(max_length=320)

    class Meta:
        db_table = "service_translations"
        constraints = [models.UniqueConstraint(fields=["service", "locale"], name="uniq_service_locale")]

    def __str__(self):
        return f"{self.title} [{self.locale}]"


class PackageQuerySet(TranslatableQuerySet):
    def active(self):
        return self.filter(is_active=True)


class Package(TranslatableMixin, TimeStampedModel):
    slug = models.SlugField(max_length=40, unique=True)
    price_from = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="EUR")
    technique = models.ForeignKey(Service, null=True, blank=True, on_delete=models.SET_NULL, related_name="packages")
    includes = models.JSONField(default=list, help_text="Feature keys, translated by the website.")
    is_popular = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    objects = PackageQuerySet.as_manager()

    class Meta:
        db_table = "packages"
        ordering = ["sort_order"]

    def __str__(self):
        translation = self.tr()
        return translation.name if translation else self.slug


class PackageTranslation(TranslationBase):
    package = models.ForeignKey(Package, on_delete=models.CASCADE, related_name="translations")
    name = models.CharField(max_length=80)
    tagline = models.CharField(max_length=255)

    class Meta:
        db_table = "package_translations"
        constraints = [models.UniqueConstraint(fields=["package", "locale"], name="uniq_package_locale")]


class GalleryCaseQuerySet(TranslatableQuerySet):
    def published(self):
        return self.filter(is_published=True)

    def for_service(self, slug):
        return self.filter(service__slug=slug) if slug else self

    def in_category(self, category):
        return self.filter(service__category=category) if category else self


class GalleryCase(TranslatableMixin, TimeStampedModel):
    """A before/after result. The website draws it as an SVG illustration from these numbers."""

    slug = models.SlugField(max_length=80, unique=True)
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="cases")
    art = models.CharField(max_length=20)
    grafts = models.PositiveIntegerField()
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    gender = models.CharField(max_length=10, blank=True)
    country = models.CharField(max_length=2, blank=True)
    months_after = models.PositiveSmallIntegerField()
    severity = models.PositiveSmallIntegerField(default=3)
    seed = models.PositiveIntegerField(default=1)
    is_featured = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    objects = GalleryCaseQuerySet.as_manager()

    class Meta:
        db_table = "gallery_cases"
        ordering = ["sort_order", "-created_at"]
        indexes = [models.Index(fields=["service", "is_published"])]

    def __str__(self):
        return self.slug


class GalleryCaseTranslation(TranslationBase):
    case = models.ForeignKey(GalleryCase, on_delete=models.CASCADE, related_name="translations")
    highlight = models.CharField(max_length=255)
    tags = models.JSONField(default=list)

    class Meta:
        db_table = "gallery_case_translations"
        constraints = [models.UniqueConstraint(fields=["case", "locale"], name="uniq_case_locale")]

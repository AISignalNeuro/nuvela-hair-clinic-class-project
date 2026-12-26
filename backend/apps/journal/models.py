"""Journal articles, FAQ and patient testimonials."""
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Locale, TimeStampedModel, TranslatableMixin, TranslatableQuerySet, TranslationBase


class PostCategory(models.TextChoices):
    COSTS = "costs", "Costs"
    TECHNIQUES = "techniques", "Techniques"
    AFTERCARE = "aftercare", "Aftercare"
    TRAVEL = "travel", "Travel"
    GUIDES = "guides", "Guides"


class BlogPostQuerySet(TranslatableQuerySet):
    def published(self):
        return self.filter(is_published=True, published_at__lte=timezone.now())

    def in_category(self, category):
        return self.filter(category=category) if category else self

    def search(self, query, locale="en"):
        if not query:
            return self
        return self.filter(
            Q(translations__locale__in=[locale, "en"]) & (Q(translations__title__icontains=query) | Q(translations__excerpt__icontains=query))
        ).distinct()


class BlogPost(TranslatableMixin, TimeStampedModel):
    slug = models.SlugField(max_length=120, unique=True)
    category = models.CharField(max_length=20, choices=PostCategory.choices)
    theme = models.CharField(max_length=20, default="turquoise")
    icon = models.CharField(max_length=20, default="sparkle")
    read_time = models.PositiveSmallIntegerField(default=5)
    is_featured = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField()
    author = models.ForeignKey("doctors.Doctor", null=True, blank=True, on_delete=models.SET_NULL, related_name="posts")

    objects = BlogPostQuerySet.as_manager()

    class Meta:
        db_table = "blog_posts"
        ordering = ["-published_at"]
        indexes = [models.Index(fields=["category", "is_published", "published_at"])]

    def __str__(self):
        translation = self.tr()
        return translation.title if translation else self.slug

    def get_absolute_url(self):
        return reverse("journal:post_detail", args=[self.slug])


class BlogPostTranslation(TranslationBase):
    post = models.ForeignKey(BlogPost, on_delete=models.CASCADE, related_name="translations")
    title = models.CharField(max_length=200)
    excerpt = models.CharField(max_length=500)
    sections = models.JSONField(default=list)
    faqs = models.JSONField(null=True, blank=True)
    meta_title = models.CharField(max_length=200, blank=True)
    meta_description = models.CharField(max_length=320, blank=True)

    class Meta:
        db_table = "blog_post_translations"
        constraints = [models.UniqueConstraint(fields=["post", "locale"], name="uniq_post_locale")]


class PerLocaleQuerySet(models.QuerySet):
    """FAQ and testimonials are stored per locale; fall back to English when a locale is empty."""

    def for_locale(self, locale):
        rows = self.filter(locale=locale)
        return rows if locale == "en" or rows.exists() else self.filter(locale="en")


class FaqCategory(models.TextChoices):
    GENERAL = "general", "General"
    PROCEDURE = "procedure", "Procedure"
    TRAVEL = "travel", "Travel"
    AFTERCARE = "aftercare", "Aftercare"
    PRICING = "pricing", "Pricing"


class FaqQuerySet(PerLocaleQuerySet):
    def active(self):
        return self.filter(is_active=True)


class Faq(TimeStampedModel):
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)
    category = models.CharField(max_length=20, choices=FaqCategory.choices)
    question = models.CharField(max_length=300)
    answer = models.TextField()
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    objects = FaqQuerySet.as_manager()

    class Meta:
        db_table = "faqs"
        ordering = ["category", "sort_order"]
        indexes = [models.Index(fields=["locale", "category", "is_active"])]
        verbose_name = "FAQ"

    def __str__(self):
        return self.question


class TestimonialQuerySet(PerLocaleQuerySet):
    def published(self):
        return self.filter(is_published=True)


class Testimonial(TimeStampedModel):
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)
    patient_name = models.CharField(max_length=80)
    country = models.CharField(max_length=2, blank=True)
    rating = models.PositiveSmallIntegerField(default=5)
    service_slug = models.CharField(max_length=80, blank=True)
    content = models.TextField()
    is_published = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    objects = TestimonialQuerySet.as_manager()

    class Meta:
        db_table = "testimonials"
        ordering = ["sort_order"]
        indexes = [models.Index(fields=["locale", "is_published"])]

    def __str__(self):
        return f"{self.patient_name} ({self.locale})"

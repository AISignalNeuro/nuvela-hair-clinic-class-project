from django.contrib import admin

from .models import BlogPost, BlogPostTranslation, Faq, Testimonial


class BlogPostTranslationInline(admin.StackedInline):
    model = BlogPostTranslation
    extra = 0


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ["slug", "category", "author", "published_at", "is_published", "is_featured"]
    list_filter = ["category", "is_published"]
    search_fields = ["slug", "translations__title"]
    date_hierarchy = "published_at"
    inlines = [BlogPostTranslationInline]


@admin.register(Faq)
class FaqAdmin(admin.ModelAdmin):
    list_display = ["question", "locale", "category", "sort_order", "is_active"]
    list_filter = ["locale", "category", "is_active"]
    search_fields = ["question", "answer"]


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ["patient_name", "locale", "country", "rating", "is_published"]
    list_filter = ["locale", "is_published", "rating"]

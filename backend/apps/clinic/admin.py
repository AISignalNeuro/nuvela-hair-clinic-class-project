from django.contrib import admin

from .models import GalleryCase, GalleryCaseTranslation, Package, PackageTranslation, Service, ServiceTranslation


class ServiceTranslationInline(admin.StackedInline):
    model = ServiceTranslation
    extra = 0


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ["slug", "category", "price_from", "is_featured", "is_active", "sort_order"]
    list_filter = ["category", "is_active", "is_featured"]
    list_editable = ["is_active", "sort_order"]
    search_fields = ["slug", "translations__title"]
    inlines = [ServiceTranslationInline]


class PackageTranslationInline(admin.TabularInline):
    model = PackageTranslation
    extra = 0


@admin.register(Package)
class PackageAdmin(admin.ModelAdmin):
    list_display = ["slug", "price_from", "technique", "is_popular", "is_active"]
    inlines = [PackageTranslationInline]


class GalleryCaseTranslationInline(admin.TabularInline):
    model = GalleryCaseTranslation
    extra = 0


@admin.register(GalleryCase)
class GalleryCaseAdmin(admin.ModelAdmin):
    list_display = ["slug", "service", "grafts", "months_after", "is_featured", "is_published"]
    list_filter = ["service", "is_published", "is_featured"]
    search_fields = ["slug"]
    inlines = [GalleryCaseTranslationInline]

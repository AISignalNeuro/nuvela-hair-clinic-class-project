from django.contrib import admin

from .models import Media, SiteSetting


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    list_display = ["__str__", "updated_at"]

    def has_add_permission(self, request):
        return not SiteSetting.objects.exists()


@admin.register(Media)
class MediaAdmin(admin.ModelAdmin):
    list_display = ["file_name", "mime_type", "size", "uploaded_by", "created_at"]
    search_fields = ["file_name", "alt"]

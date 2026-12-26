from django.contrib import admin

from .models import DayOff, Doctor, DoctorTranslation, Review, Specialty, WorkingHour


class DoctorTranslationInline(admin.StackedInline):
    model = DoctorTranslation
    extra = 0


class WorkingHourInline(admin.TabularInline):
    model = WorkingHour
    extra = 0


class DayOffInline(admin.TabularInline):
    model = DayOff
    extra = 0


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "years_experience", "accepts_appointments", "is_active", "sort_order"]
    list_filter = ["accepts_appointments", "is_active", "specialties"]
    search_fields = ["name", "slug"]
    filter_horizontal = ["specialties", "services"]
    raw_id_fields = ["user"]
    inlines = [DoctorTranslationInline, WorkingHourInline, DayOffInline]


@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "sort_order"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["doctor", "patient", "rating", "is_published", "created_at"]
    list_filter = ["is_published", "rating", "doctor"]
    list_editable = ["is_published"]
    raw_id_fields = ["patient", "appointment"]

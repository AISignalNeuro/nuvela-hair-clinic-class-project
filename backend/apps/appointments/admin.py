from django.contrib import admin

from .models import Appointment, Lead


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ["reference", "full_name", "doctor", "service", "starts_at", "status", "created_at"]
    list_filter = ["status", "doctor", "contact_channel", "locale"]
    search_fields = ["reference", "full_name", "phone", "email"]
    date_hierarchy = "created_at"
    raw_id_fields = ["patient"]
    readonly_fields = ["reference", "created_at", "updated_at", "confirmation_sent_at", "reminder_sent_at", "canceled_at"]


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ["reference", "full_name", "email", "subject", "status", "created_at"]
    list_filter = ["status", "subject"]
    search_fields = ["reference", "full_name", "email", "message"]
    readonly_fields = ["reference", "created_at", "updated_at"]

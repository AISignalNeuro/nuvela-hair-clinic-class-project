"""REST API v1 used by the React frontend (same paths as the former Express API)."""
from django.urls import path

from .views import admin, auth, bookings, content

app_name = "api"

urlpatterns = [
    path("health", content.health, name="health"),
    # Auth
    path("auth/request-otp", auth.request_otp, name="request_otp"),
    path("auth/verify-otp", auth.verify_otp, name="verify_otp"),
    path("auth/google", auth.google, name="google"),
    path("auth/login", auth.login, name="login"),
    path("auth/register", auth.register, name="register"),
    path("auth/refresh", auth.refresh, name="refresh"),
    path("auth/logout", auth.logout, name="logout"),
    path("auth/me", auth.me, name="me"),
    # Bookings & contact
    path("appointments", bookings.create_appointment, name="appointments"),
    path("appointments/my", bookings.my_appointments, name="my_appointments"),
    path("appointments/<str:reference>/cancel", bookings.cancel_appointment, name="cancel_appointment"),
    path("contact", bookings.contact, name="contact"),
    # Content
    path("services", content.services, name="services"),
    path("services/<slug:slug>", content.service_detail, name="service_detail"),
    path("gallery/cases", content.cases, name="cases"),
    path("gallery/cases/<slug:slug>", content.case_detail, name="case_detail"),
    path("blog/posts", content.posts, name="posts"),
    path("blog/categories", content.blog_categories, name="blog_categories"),
    path("blog/posts/<slug:slug>", content.post_detail, name="post_detail"),
    path("team", content.team, name="team"),
    path("team/<slug:slug>", content.team_member, name="team_member"),
    path("faqs", content.faqs, name="faqs"),
    path("testimonials", content.testimonials, name="testimonials"),
    path("packages", content.packages, name="packages"),
    path("settings/public", content.public_settings, name="settings"),
    # Doctors & online appointments
    path("doctors", content.doctors, name="doctors"),
    path("doctors/<slug:slug>", content.doctor_detail, name="doctor_detail"),
    path("doctors/<slug:slug>/slots", content.doctor_slots, name="doctor_slots"),
    path("doctors/<slug:slug>/reviews", content.doctor_reviews, name="doctor_reviews"),
    # Admin
    path("admin/stats", admin.stats, name="admin_stats"),
    path("admin/appointments", admin.appointments, name="admin_appointments"),
    path("admin/appointments/<uuid:pk>", admin.appointment_update, name="admin_appointment"),
    path("admin/leads", admin.leads, name="admin_leads"),
    path("admin/leads/<uuid:pk>", admin.lead_update, name="admin_lead"),
    path("admin/users", admin.users, name="admin_users"),
    path("admin/users/<uuid:pk>", admin.user_update, name="admin_user"),
    path("admin/faqs", admin.faq_create, name="admin_faqs"),
    path("admin/faqs/<int:pk>", admin.faq_detail, name="admin_faq"),
    path("admin/testimonials", admin.testimonial_create, name="admin_testimonials"),
    path("admin/testimonials/<int:pk>", admin.testimonial_detail, name="admin_testimonial"),
    path("admin/blog/posts", admin.post_create, name="admin_posts"),
    path("admin/blog/posts/<slug:slug>", admin.post_detail, name="admin_post"),
    path("admin/uploads", admin.upload, name="admin_upload"),
]

from django.urls import path

from . import views

app_name = "appointments"

urlpatterns = [
    path("request/", views.ConsultationRequestView.as_view(), name="request"),
    path("contact/", views.ContactView.as_view(), name="contact"),
    path("book/<slug:slug>/", views.BookAppointmentView.as_view(), name="book"),
    path("<str:reference>/", views.AppointmentDetailView.as_view(), name="detail"),
    path("<str:reference>/cancel/", views.CancelAppointmentView.as_view(), name="cancel"),
]

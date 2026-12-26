from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.DashboardHomeView.as_view(), name="home"),
    path("patient/", views.PatientDashboardView.as_view(), name="patient"),
    path("doctor/", views.DoctorDashboardView.as_view(), name="doctor"),
    path("doctor/schedule/", views.DoctorScheduleView.as_view(), name="doctor_schedule"),
    path("doctor/profile/", views.DoctorProfileEditView.as_view(), name="doctor_profile"),
    path("patients/<uuid:user_id>/", views.PatientInfoView.as_view(), name="patient_info"),
    path("staff/", views.StaffDashboardView.as_view(), name="staff"),
    path("staff/leads/", views.LeadListView.as_view(), name="leads"),
    path("staff/leads/<uuid:pk>/status/", views.LeadStatusView.as_view(), name="lead_status"),
    path("staff/users/", views.UserListView.as_view(), name="users"),
    path("appointments/<str:reference>/status/", views.AppointmentStatusView.as_view(), name="appointment_status"),
    path("editor/", views.EditorDashboardView.as_view(), name="editor"),
    path("editor/reviews/<int:pk>/toggle/", views.ReviewToggleView.as_view(), name="review_toggle"),
]

from django.urls import path

from . import views

app_name = "doctors"

urlpatterns = [
    path("", views.DoctorListView.as_view(), name="list"),
    path("review/<str:reference>/", views.ReviewCreateView.as_view(), name="review"),
    path("<slug:slug>/", views.DoctorDetailView.as_view(), name="detail"),
    path("<slug:slug>/slots/", views.DoctorSlotsView.as_view(), name="slots"),
]

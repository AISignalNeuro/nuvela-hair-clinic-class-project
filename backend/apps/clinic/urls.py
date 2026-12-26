from django.urls import path

from . import views

app_name = "clinic"

urlpatterns = [
    path("", views.ServiceListView.as_view(), name="service_list"),
    path("results/", views.GalleryView.as_view(), name="gallery"),
    path("<slug:slug>/", views.ServiceDetailView.as_view(), name="service_detail"),
]

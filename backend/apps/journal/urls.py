from django.urls import path

from . import views

app_name = "journal"

urlpatterns = [
    path("", views.PostListView.as_view(), name="post_list"),
    path("faq/", views.FaqView.as_view(), name="faq"),
    path("<slug:slug>/", views.PostDetailView.as_view(), name="post_detail"),
]

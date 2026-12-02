from django.urls import path

from . import views

app_name = "utilitas"

urlpatterns = [
    path("utilitas/", views.index, name="index"),
    path("utilitas/hasil/<str:job_id>/", views.hasil, name="hasil"),
    path("utilitas/hasil/<str:job_id>/status/", views.status, name="status"),
    path("utilitas/hasil/<str:job_id>/unduh/", views.unduh, name="unduh"),
    path("utilitas/hasil/<str:job_id>/hapus/", views.hapus, name="hapus"),
    path("utilitas/<slug:slug>/", views.alat, name="alat"),
]

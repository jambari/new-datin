from django.urls import path

from . import views

app_name = "utilitas"

urlpatterns = [
    path("utilitas/", views.index, name="index"),
    path("utilitas/hasil/<str:job_id>/", views.hasil, name="hasil"),
    path("utilitas/hasil/<str:job_id>/status/", views.status, name="status"),
    path("utilitas/hasil/<str:job_id>/unduh/", views.unduh, name="unduh"),
    path("utilitas/hasil/<str:job_id>/hapus/", views.hapus, name="hapus"),
    path("utilitas/cek-risiko-gempa/", views.cek_gempa, name="cek_gempa"),
    path("utilitas/cek-risiko-gempa/api/", views.cek_gempa_api, name="cek_gempa_api"),
    path("utilitas/kalender-bulan/", views.kalender_bulan, name="kalender_bulan"),
    path("utilitas/<slug:slug>/", views.alat, name="alat"),
]

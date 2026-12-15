from django.urls import path

from . import views

app_name = 'ukom'

urlpatterns = [
    path('utilitas/ukom/', views.index, name='index'),
    path('utilitas/ukom/<int:nomor>/', views.paket, name='paket'),
    path('utilitas/ukom/<int:nomor>/selesai/', views.selesai, name='selesai'),
    path('utilitas/ukom/<int:nomor>/pembahasan.pdf', views.pembahasan_pdf, name='pembahasan_pdf'),
    path('utilitas/ukom/peserta/masuk/', views.masuk, name='masuk'),
    path('utilitas/ukom/peserta/verifikasi/', views.verifikasi, name='verifikasi'),
    path('utilitas/ukom/peserta/keluar/', views.keluar, name='keluar'),
    path('utilitas/ukom/saya/', views.saya, name='saya'),
    path('utilitas/ukom/saya/hapus/', views.hapus_data, name='hapus_data'),
    path('utilitas/ukom/sertifikat/<str:kode>/unduh/', views.unduh_sertifikat, name='unduh_sertifikat'),
    path('utilitas/ukom/sertifikat/<str:kode>/', views.cek_sertifikat, name='cek_sertifikat'),
]

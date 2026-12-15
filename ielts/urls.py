from django.urls import path

from . import views

app_name = 'ielts'

urlpatterns = [
    path('utilitas/ielts/', views.index, name='index'),
    path('utilitas/ielts/saya/', views.saya, name='saya'),
    path('utilitas/ielts/sertifikat/<str:kode>/unduh/', views.unduh_sertifikat, name='unduh_sertifikat'),
    path('utilitas/ielts/sertifikat/<str:kode>/', views.cek_sertifikat, name='cek_sertifikat'),
    path('utilitas/ielts/<int:nomor>/', views.ujian, name='ujian'),
    path('utilitas/ielts/<int:nomor>/peserta/', views.status_peserta, name='status_peserta'),
    path('utilitas/ielts/<int:nomor>/<str:jenis>/', views.modul, name='modul'),
    path('utilitas/ielts/<int:nomor>/<str:jenis>/selesai/', views.selesai, name='selesai'),
    path('utilitas/ielts/<int:nomor>/<str:jenis>/pembahasan.pdf', views.pembahasan_pdf, name='pembahasan_pdf'),
]

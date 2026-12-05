from django.urls import path

from . import views

app_name = 'ielts'

urlpatterns = [
    path('utilitas/ielts/', views.index, name='index'),
    path('utilitas/ielts/<int:nomor>/', views.ujian, name='ujian'),
    path('utilitas/ielts/<int:nomor>/<str:jenis>/', views.modul, name='modul'),
    path('utilitas/ielts/<int:nomor>/<str:jenis>/selesai/', views.selesai, name='selesai'),
]

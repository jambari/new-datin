from django.urls import path

from . import views

app_name = 'ukom'

urlpatterns = [
    path('utilitas/ukom/', views.index, name='index'),
    path('utilitas/ukom/<int:nomor>/', views.paket, name='paket'),
    path('utilitas/ukom/<int:nomor>/selesai/', views.selesai, name='selesai'),
]

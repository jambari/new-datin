from django.urls import path

from . import views

app_name = 'buletin'

urlpatterns = [
    path('lapbul/buletin/', views.index, name='index'),
    path('lapbul/buletin/siapkan/', views.siapkan, name='siapkan'),
    path('lapbul/buletin/<int:year>/<int:month>/', views.pratinjau, name='pratinjau'),
    path('lapbul/buletin/<int:year>/<int:month>/status/', views.status, name='status'),
    path('lapbul/buletin/<int:year>/<int:month>/img/<str:name>', views.gambar, name='gambar'),
    path('lapbul/buletin/<int:year>/<int:month>/unduh/<str:fmt>/', views.unduh, name='unduh'),
]

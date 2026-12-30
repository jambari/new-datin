from django.urls import path

from . import views, views_magnet, views_petir, views_tahunan, views_terbit

app_name = 'buletin'

urlpatterns = [
    path('lapbul/buletin/', views.index, name='index'),
    path('lapbul/buletin/siapkan/', views.siapkan, name='siapkan'),
    path('lapbul/buletin/<int:year>/<int:month>/', views.pratinjau, name='pratinjau'),
    path('lapbul/buletin/<int:year>/<int:month>/status/', views.status, name='status'),
    path('lapbul/buletin/<int:year>/<int:month>/img/<str:name>', views.gambar, name='gambar'),
    path('lapbul/buletin/<int:year>/<int:month>/unduh/<str:fmt>/', views.unduh, name='unduh'),

    # Buletin Tahunan Gempa (Word + PDF satu tahun, wilayah tiga provinsi + laut)
    path('lapbul/buletin-tahunan/', views_tahunan.index, name='tahunan_index'),
    path('lapbul/buletin-tahunan/siapkan/', views_tahunan.siapkan, name='tahunan_siapkan'),
    path('lapbul/buletin-tahunan/<int:year>/<str:sumber>/<int:laut>/', views_tahunan.pratinjau,
         name='tahunan_pratinjau'),
    path('lapbul/buletin-tahunan/<int:year>/<str:sumber>/<int:laut>/status/', views_tahunan.status,
         name='tahunan_status'),
    path('lapbul/buletin-tahunan/<int:year>/<str:sumber>/<int:laut>/unduh/<str:fmt>/', views_tahunan.unduh,
         name='tahunan_unduh'),

    # Buletin Terbit Terbenam Matahari (Word + PDF satu tahun, ibu kota kabupaten/kota enam provinsi Papua)
    path('lapbul/buletin-terbit-terbenam/', views_terbit.index, name='terbit_index'),
    path('lapbul/buletin-terbit-terbenam/siapkan/', views_terbit.siapkan, name='terbit_siapkan'),
    path('lapbul/buletin-terbit-terbenam/<int:year>/', views_terbit.pratinjau, name='terbit_pratinjau'),
    path('lapbul/buletin-terbit-terbenam/<int:year>/status/', views_terbit.status, name='terbit_status'),
    path('lapbul/buletin-terbit-terbenam/<int:year>/unduh/<str:fmt>/', views_terbit.unduh, name='terbit_unduh'),
    path('lapbul/buletin-petir/', views_petir.index, name='petir_index'),
    path('lapbul/buletin-petir/siapkan/', views_petir.siapkan, name='petir_siapkan'),
    path('lapbul/buletin-petir/<int:year>/', views_petir.pratinjau, name='petir_pratinjau'),
    path('lapbul/buletin-petir/<int:year>/status/', views_petir.status, name='petir_status'),
    path('lapbul/buletin-petir/<int:year>/unduh/<str:fmt>/', views_petir.unduh, name='petir_unduh'),
    path('lapbul/buletin-magnet/', views_magnet.index, name='magnet_index'),
    path('lapbul/buletin-magnet/siapkan/', views_magnet.siapkan, name='magnet_siapkan'),
    path('lapbul/buletin-magnet/<int:year>/', views_magnet.pratinjau, name='magnet_pratinjau'),
    path('lapbul/buletin-magnet/<int:year>/status/', views_magnet.status, name='magnet_status'),
    path('lapbul/buletin-magnet/<int:year>/unduh/<str:fmt>/', views_magnet.unduh, name='magnet_unduh'),

    # Lapbul Datin (bahan Data & Informasi Laporan Bulanan, Word)
    path('lapbul/datin/', views.index, {'kind': 'lapbul_datin'}, name='datin_index'),
    path('lapbul/datin/siapkan/', views.siapkan, {'kind': 'lapbul_datin'}, name='datin_siapkan'),
    path('lapbul/datin/<int:year>/<int:month>/', views.pratinjau, {'kind': 'lapbul_datin'}, name='datin_pratinjau'),
    path('lapbul/datin/<int:year>/<int:month>/status/', views.status, {'kind': 'lapbul_datin'}, name='datin_status'),
    path('lapbul/datin/<int:year>/<int:month>/unduh/<str:fmt>/', views.unduh, {'kind': 'lapbul_datin'},
         name='datin_unduh'),
]

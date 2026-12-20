"""
URL configuration for datin_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django_otp.admin import OTPAdminSite

# Enforce OTP on admin for users with OTP devices configured
admin.site.__class__ = OTPAdminSite
from django.contrib.sitemaps.views import sitemap
from django.views.generic import TemplateView
from repository.views import station_map_view
from gempa import api_views as gempa_api_views
from gempa import views as gempa_views
from gempa.sites import gempa_admin_site
from django.conf import settings
from django.conf.urls.static import static
from theme import seo_views
from theme.sitemaps import (
    StaticViewSitemap, ShakemapSitemap, GempaMerusakSitemap, BeritaSitemap,
    IsoseismalSitemap, SiaranPressSitemap, BulletinSitemap, UtilitasSitemap, IeltsSitemap, UkomSitemap, LatihanSitemap,
)

sitemaps = {
    'static':   StaticViewSitemap,
    'isoseismal': IsoseismalSitemap,
    'berita':   BeritaSitemap,
    'siaran-pers': SiaranPressSitemap,
    'shakemap': ShakemapSitemap,
    'gempa-merusak': GempaMerusakSitemap,
    'buletin':  BulletinSitemap,
    'utilitas': UtilitasSitemap,
    'ielts': IeltsSitemap,
    'ukom': UkomSitemap,
    'latihan': LatihanSitemap,
}

from utilitas import psikotes, seleksi
urlpatterns = [
    path('robots.txt', TemplateView.as_view(
        template_name='robots.txt', content_type='text/plain'
    )),
    path('favicon.ico', seo_views.static_redirect('theme/favicon/favicon.ico')),
    path('apple-touch-icon.png', seo_views.static_redirect('theme/favicon/apple-touch-icon.png')),
    path('site.webmanifest', seo_views.webmanifest, name='webmanifest'),
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    path('admin/', admin.site.urls),
    # Admin katalog gempa: site terpisah, login biasa (tanpa OTP).
    path('gempa-admin/', gempa_admin_site.urls),
    path('', include('gempa.urls')),
    path('api/gempa/', include('gempa.api_urls')),
    path('post-login/', gempa_views.post_login_redirect, name='post_login'),
    path('', include('berita.urls')),
    path('', include('isoseismal.urls')),
    path('', include('theme.urls')),
    path('accounts/', include('django.contrib.auth.urls')),
    path("__reload__/", include("django_browser_reload.urls")), 
    path('', include('monitor.urls')),
    path('repository/', include('repository.urls')),
    # GeoJSON katalog gempa (dipakai skrip pemantau eksternal).
    path('api/earthquakes', gempa_api_views.earthquakes, name='api-earthquakes'),
    path('api/', include('repository.api_urls')),
    path('magnet/', include('magnet.urls')),
    path('', include('hujan.urls')),
    path('', include('almanac.urls')),
    path('lightning/', include('lightning.urls')),
    path('wrsng/', include('wrsng.urls')),
    path('logbook/', include('logbook.urls')),
    path('jadwal/', include('jadwal.urls')),
    path('maintenance/', include('maintenance.urls')),
    path('perjadin/', include('perjadin.urls')),
    path('', include('arsip.urls')),
    path('station-map/', station_map_view, name='station_map'),
    path('qc/', include('qc_review.urls')),
    path('', include('stations.urls')),
    path('', include('layanan.urls')),
    path('', include('guests.urls')),
    path('', include('pengaduan.urls')),
    path('', include('monitoring_pm.urls')),
    path('', include('kualitas_udara.urls')),
    path('', include('reporting.urls')),
    path('', include('buletin.urls')),
    path('', include('ielts.urls')),       # sebelum utilitas: utilitas/<slug>/ menangkap semua
    path('', include('ukom.urls')),        # sebelum utilitas, alasan sama
    path("utilitas/skd/", seleksi.index, {"slug": "skd"}, name="skd"),
    path("utilitas/skb/", seleksi.index, {"slug": "skb"}, name="skb"),
    path("utilitas/skd/<int:nomor>/", seleksi.index, {"slug": "skd"}, name="skd_paket"),
    path("utilitas/skb/<int:nomor>/", seleksi.index, {"slug": "skb"}, name="skb_paket"),
    path("utilitas/psikotes/", psikotes.index, name="psikotes"),
    path("utilitas/psikotes/<slug:bagian>/", psikotes.index, name="psikotes_bagian"),
    path("utilitas/skd/<int:nomor>/pembahasan.pdf", seleksi.pembahasan, {"slug": "skd"}, name="skd_pdf"),
    path("utilitas/skb/<int:nomor>/pembahasan.pdf", seleksi.pembahasan, {"slug": "skb"}, name="skb_pdf"),
    path('', include('utilitas.urls')),
]

# This tells Django to serve media files during development
if settings.DEBUG:
    urlpatterns = static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT) + urlpatterns

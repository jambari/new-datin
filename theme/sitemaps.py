from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from repository.models import Bulletin, FeltEarthquake, GempaMemusak, SiaranPress
from berita.models import Berita
from isoseismal.models import IsoseismalMap


class _Base(Sitemap):
    protocol = 'https'


class StaticViewSitemap(_Base):
    changefreq = 'daily'

    # (nama URL, prioritas)
    PAGES = [
        ('landing', 1.0),
        ('gempa_public', 0.9),
        ('isoseismal:list', 0.9),
        ('public_shakemap_list', 0.8),
        ('berita:list', 0.8),
        ('public_gempa_merusak', 0.8),
        ('public_peta_sesar', 0.7),
        ('isoseismal:scenario_list', 0.7),
        ('public_spectra_list', 0.6),
        ('public_skala_mmi', 0.6),
        ('public_petir', 0.6),
        ('public_magnetbumi', 0.6),
        ('public_magnetbumi_indices', 0.5),
        ('public_siaranpress_list', 0.6),
        ('public_bulletin_list', 0.5),
        ('public_ttm', 0.5),
        ('public_about', 0.7),
        ('public_glosarium', 0.5),
        ('our_work', 0.5),
        ('utilitas:index', 0.6),
    ]

    def items(self):
        return [name for name, _ in self.PAGES]

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return dict(self.PAGES)[item]


class IsoseismalSitemap(_Base):
    priority = 0.8
    changefreq = 'monthly'

    def items(self):
        return list(IsoseismalMap.objects.public()) + list(IsoseismalMap.objects.public_scenarios())

    def location(self, obj):
        return obj.get_absolute_url()

    def lastmod(self, obj):
        return obj.updated_at


class GempaMerusakSitemap(_Base):
    priority = 0.5
    changefreq = 'yearly'

    def items(self):
        return GempaMemusak.objects.order_by('-no')

    def location(self, obj):
        return reverse('public_gempa_merusak_detail', args=[obj.pk])


class ShakemapSitemap(_Base):
    """Halaman /shakemap/<pk>/ memakai pk FeltEarthquake (bukan ShakemapEvent)."""
    priority = 0.6
    changefreq = 'monthly'

    def items(self):
        return FeltEarthquake.objects.order_by('-event_datetime')[:500]

    def location(self, obj):
        return reverse('public_shakemap_detail', args=[obj.pk])

    def lastmod(self, obj):
        return obj.fetched_at


class BeritaSitemap(_Base):
    priority = 0.7
    changefreq = 'weekly'

    def items(self):
        return Berita.objects.published().order_by('-published_at')

    def location(self, obj):
        return obj.get_absolute_url()

    def lastmod(self, obj):
        return obj.updated_at


class SiaranPressSitemap(_Base):
    priority = 0.6
    changefreq = 'monthly'

    def items(self):
        return SiaranPress.objects.order_by('-created_at')[:500]

    def location(self, obj):
        return reverse('public_siaranpress_detail', args=[obj.pk])

    def lastmod(self, obj):
        return obj.updated_at


class BulletinSitemap(_Base):
    priority = 0.4
    changefreq = 'yearly'

    def items(self):
        return Bulletin.objects.order_by('-created_at')

    def location(self, obj):
        return reverse('public_bulletin_detail', args=[obj.pk])

    def lastmod(self, obj):
        return obj.updated_at


class UtilitasSitemap(_Base):
    changefreq = 'monthly'
    priority = 0.6

    def items(self):
        from utilitas.jobs import INTERAKTIF, TOOLS
        return list(TOOLS) + list(INTERAKTIF)

    def location(self, item):
        from utilitas.jobs import INTERAKTIF
        if item in INTERAKTIF:
            return reverse(INTERAKTIF[item]['url_name'])
        return reverse('utilitas:alat', args=[item])


class LatihanSitemap(_Base):
    """Halaman latihan tanpa model: 4 tes psikotes dan 30 paket masing-masing Tryout SKD dan Latihan SKB."""
    changefreq = 'monthly'
    priority = 0.5

    def items(self):
        from utilitas.psikotes import BAGIAN
        return [('psikotes_bagian', k) for k in BAGIAN] + [(s + '_paket', n) for s in ('skd', 'skb') for n in range(1, 31)]

    def location(self, item):
        return reverse(item[0], args=[item[1]])


class IeltsSitemap(_Base):
    """30 Practice Test IELTS beserta halaman modulnya (Listening, Reading, Writing, Speaking)."""
    changefreq = 'monthly'
    priority = 0.5

    def items(self):
        from ielts.models import Modul, Ujian
        ujian = list(Ujian.objects.filter(terbit=True).order_by('nomor'))
        modul = list(Modul.objects.filter(ujian__terbit=True).select_related('ujian').order_by('ujian__nomor', 'id'))
        return ujian + modul

    def location(self, obj):
        return obj.get_absolute_url()

    def lastmod(self, obj):
        return getattr(obj, 'diperbarui', None) or obj.ujian.diperbarui


class UkomSitemap(_Base):
    """30 paket latihan uji kompetensi JF MKG."""
    changefreq = 'monthly'
    priority = 0.5

    def items(self):
        from ukom.models import Paket
        return Paket.objects.filter(terbit=True).order_by('nomor')

    def location(self, obj):
        return obj.get_absolute_url()

    def lastmod(self, obj):
        return obj.diperbarui

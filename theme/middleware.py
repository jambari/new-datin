_SKIP_PREFIXES = (
    '/admin/',
    '/static/',
    '/media/',
    '/__reload__/',
    '/favicon',
)

_PATH_LABELS = {
    '/dashboard':           'Dashboard',
    '/repository/events':   'Event Browser',
    '/repository/':         'Repository',
    '/arsip/':              'Arsip Foto',
    '/logbook/':            'Logbook',
    '/perjadin/':           'Perjalanan Dinas',
    '/maintenance/':        'Maintenance',
    '/monitor/':            'Monitor',
    '/hujan/':              'Data Hujan',
    '/lightning/':          'Lightning',
    '/magnet/':             'Geomagnet',
    '/wrsng/':              'WRSNG',
    '/almanac/':            'Almanac',
    '/jadwal/':             'Jadwal',
}


def _label(path, method):
    for prefix, name in _PATH_LABELS.items():
        if path.startswith(prefix):
            return f"{method} {name}"
    return f"{method} {path}"


def _get_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    return xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR')


class ActivityLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Only log authenticated POST requests
        if (
            request.method == 'POST'
            and request.user.is_authenticated
            and not any(request.path.startswith(p) for p in _SKIP_PREFIXES)
        ):
            try:
                from .models import ActivityLog
                ActivityLog.objects.create(
                    user=request.user,
                    username=request.user.username,
                    action=ActivityLog.ACTION,
                    path=request.path,
                    description=_label(request.path, 'POST'),
                    ip_address=_get_ip(request),
                )
            except Exception:
                pass  # never break the request due to logging failure

        return response


class CanonicalHostMiddleware:
    """Arahkan kunjungan halaman lewat alamat IP ke domain resmi (SITE_URL).

    Google sempat mengindeks https://36.91.166.189/ sebagai situs tersendiri. GET/HEAD halaman
    lewat host alias (CANONICAL_ALIAS_HOSTS) dibalas 301 ke domain, sehingga indeks berpindah
    ke domain. API dan permintaan non-GET (skrip pengirim data yang memakai IP) tetap dilayani
    seperti biasa, hanya diberi X-Robots-Tag noindex.
    """

    EXEMPT_PREFIXES = ('/static/', '/media/', '/__reload__/', '/gempa-notify/')

    def __init__(self, get_response):
        from urllib.parse import urlsplit
        from django.conf import settings

        self.get_response = get_response
        site = urlsplit(getattr(settings, 'SITE_URL', '') or '')
        self.base = f'{site.scheme}://{site.netloc}' if site.scheme and site.netloc else ''
        self.aliases = {h.strip().lower() for h in getattr(settings, 'CANONICAL_ALIAS_HOSTS', []) if h.strip()}
        self.aliases.discard((site.hostname or '').lower())

    def _exempt(self, path):
        return '/api/' in path or path.startswith(self.EXEMPT_PREFIXES)

    def __call__(self, request):
        host = request.META.get('HTTP_HOST', '').rsplit(':', 1)[0].strip('[]').lower()
        if not self.base or host not in self.aliases:
            return self.get_response(request)
        if request.method in ('GET', 'HEAD') and not self._exempt(request.path):
            from django.http import HttpResponsePermanentRedirect
            return HttpResponsePermanentRedirect(self.base + request.get_full_path())
        response = self.get_response(request)
        response['X-Robots-Tag'] = 'noindex, nofollow'
        return response


# ── Penghitung pengunjung (panel Pengunjung di beranda) ──────────────────────────────────────
import datetime as _dt
import hashlib as _hashlib
import re as _re

_KUNJUNGAN_LEWATI = ('/static/', '/media/', '/api/', '/admin/', '/gempa-admin/', '/dashboard/',
                     '/accounts/', '/__reload__/', '/gempa-notify/', '/favicon')
_BOT_RE = _re.compile(r'bot|crawl|spider|slurp|scrap|facebookexternalhit|preview|monitor|uptime|curl|wget|'
                      r'python|httpclient|okhttp|java/|go-http|headless|lighthouse|phantom|scan|fetch|feed|'
                      r'whatsapp|telegram|discord|skype', _re.I)
_WIT = _dt.timezone(_dt.timedelta(hours=9))
STATISTIK_KUNCI = 'kunjungan:statistik:v1'


def hari_wit():
    return _dt.datetime.now(_WIT).date()


class VisitorCountMiddleware:
    """Hitung pengunjung unik harian per negara untuk halaman HTML publik. Tidak pernah memutus
    permintaan; satu tulis DB per pengunjung per hari."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            if self._dihitung(request, response):
                self._catat(request)
        except Exception:
            pass
        return response

    @staticmethod
    def _dihitung(request, response):
        if request.method != 'GET' or response.status_code != 200:
            return False
        if not response.get('Content-Type', '').startswith('text/html'):
            return False
        if request.path.startswith(_KUNJUNGAN_LEWATI) or request.headers.get('x-requested-with'):
            return False
        if 'prefetch' in (request.headers.get('sec-purpose', '') + request.headers.get('purpose', '')).lower():
            return False
        ua = request.headers.get('user-agent', '')
        return bool(ua) and not _BOT_RE.search(ua)

    @staticmethod
    def _catat(request):
        from django.conf import settings
        from django.core.cache import cache
        from django.db import IntegrityError, transaction
        from django.db.models import F
        from logbook.access import client_ip
        from .models import KunjunganHarian
        hari = hari_wit()
        jejak = _hashlib.sha256(f"{settings.SECRET_KEY}|{hari}|{client_ip(request)}|"
                                f"{request.headers.get('user-agent', '')}".encode()).hexdigest()[:24]
        if not cache.add(f'kunjungan:{hari}:{jejak}', 1, 26 * 3600):
            return                                            # sudah dihitung hari ini
        negara = (request.headers.get('cf-ipcountry') or '').upper()
        if not _re.fullmatch(r'[A-Z][A-Z0-9]', negara):
            negara = 'XX'
        q = KunjunganHarian.objects.filter(tanggal=hari, negara=negara)
        if not q.update(jumlah=F('jumlah') + 1):
            try:
                with transaction.atomic():
                    KunjunganHarian.objects.create(tanggal=hari, negara=negara, jumlah=1)
            except IntegrityError:
                q.update(jumlah=F('jumlah') + 1)


def statistik_kunjungan():
    """{'hari_ini', 'total', 'sejak', 'negara': [(kode, jumlah), ...]} - di-cache 60 detik."""
    from django.core.cache import cache
    from django.db.models import Min, Sum
    from .models import KunjunganHarian
    s = cache.get(STATISTIK_KUNCI)
    if s is None:
        qs = KunjunganHarian.objects.all()
        negara = list(qs.values_list('negara').annotate(n=Sum('jumlah')).order_by('-n', 'negara'))
        s = {'hari_ini': qs.filter(tanggal=hari_wit()).aggregate(n=Sum('jumlah'))['n'] or 0,
             'total': sum(n for _, n in negara), 'sejak': qs.aggregate(m=Min('tanggal'))['m'],
             'negara': negara}
        cache.set(STATISTIK_KUNCI, s, 60)
    return s

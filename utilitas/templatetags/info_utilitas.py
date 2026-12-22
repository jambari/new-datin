"""Panel info melayang di halaman Utilitas: gempa terakhir jaringan Papua (qc_review.Event), ditandai bila
dirasakan (repository.FeltEarthquake ±3 menit). Peringatan dini cuaca dan day of year diisi JavaScript.
Data gempa di-cache 60 detik karena panel tampil di setiap halaman utilitas."""
import datetime

from django import template
from django.core.cache import cache

register = template.Library()
WIT = datetime.timezone(datetime.timedelta(hours=9))
BULAN = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
KUNCI = "utilitas:info-gempa:v2"


def _waktu(dt):
    w = dt.astimezone(WIT)
    return f"{w.day} {BULAN[w.month - 1]} {w.year}, {w:%H:%M} WIT"


def _kelas(m):
    return "m5" if m >= 5 else "m4" if m >= 4 else "m3" if m >= 3 else "m2"


def gempa_terakhir():
    hasil = cache.get(KUNCI)
    if hasil is not None:
        return hasil or None
    from qc_review.models import Event
    from repository.models import FeltEarthquake

    e = Event.objects.order_by("-origin_time").only(
        "public_id", "origin_time", "magnitude", "depth_km", "region").first()
    hasil = {}
    if e:
        m = round(e.magnitude or 0, 1)
        jeda = datetime.timedelta(minutes=3)
        f = FeltEarthquake.objects.filter(event_datetime__range=(e.origin_time - jeda, e.origin_time + jeda)).only(
            "pk", "dirasakan").first()
        hasil = {"id": e.public_id, "mag": m, "kelas": _kelas(m), "dalam": round(e.depth_km),
                 "wilayah": e.region or "Papua", "waktu": _waktu(e.origin_time),
                 "iso": e.origin_time.isoformat(), "felt_pk": f.pk if f else None,
                 "dirasakan": (f.dirasakan or "Dirasakan") if f else ""}
    cache.set(KUNCI, hasil, 60)
    return hasil or None


@register.inclusion_tag("utilitas/_info_melayang.html")
def info_utilitas():
    return {"g": gempa_terakhir()}


@register.inclusion_tag("utilitas/_utilitas_lain.html", takes_context=True)
def utilitas_lain(context):
    """Panel melayang kanan "Utilitas gratis lainnya": semua utilitas per kategori dengan ikon, utilitas
    yang sedang dibuka ditandai (cocok awalan URL terpanjang)."""
    from django.urls import reverse
    from ..views import grup_alat
    grup = [(nama, daftar) for nama, daftar in grup_alat() if daftar]
    path = getattr(context.get("request"), "path", "") or ""
    cocok = [a for _, d in grup for a in d if path.startswith(a["url"])]
    aktif = max(cocok, key=lambda a: len(a["url"]))["url"] if cocok else ""
    return {"grup": grup, "aktif": aktif, "indeks": reverse("utilitas:index")}

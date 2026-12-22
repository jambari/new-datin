"""Operasional › Utilitas PDF: unggah → antre (Celery) → unduh. Terbuka untuk semua pengunjung.

Perlindungan karena publik: batas ukuran/jumlah berkas, batas pekerjaan per IP per jam, batas antrean global,
pemeriksaan tanda tangan berkas, dan hasil hanya bisa diambil oleh sesi pengunggah.
"""
import json
import logging
import math
import re

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from logbook.access import client_ip

from . import jobs

logger = logging.getLogger(__name__)

SESI = "utilitas_jobs"


def _milik(request, job_id):
    if job_id not in request.session.get(SESI, []) or not jobs.status(job_id):
        raise Http404("Pekerjaan tidak ditemukan atau sudah dihapus")


def _alat(slug):
    if slug not in jobs.TOOLS:
        raise Http404
    t = dict(jobs.TOOLS[slug], slug=slug, tersedia=jobs.tersedia(slug))
    t["accept"] = ",".join(t["terima"]["ext"])
    t["url"] = reverse("utilitas:alat", args=[slug])
    return t


def _interaktif(slug):
    return dict(jobs.INTERAKTIF[slug], slug=slug, tersedia=True, url=reverse(jobs.INTERAKTIF[slug]["url_name"]))


def semua_alat():
    """Semua utilitas (unggah berkas + interaktif) untuk indeks, urut per grup."""
    return [_alat(s) for s in jobs.TOOLS] + [_interaktif(s) for s in jobs.INTERAKTIF]


def grup_alat(alat=None):
    """[(nama grup, [alat, ...]), ...] dalam urutan jobs.GRUP; dipakai indeks Utilitas dan dock di beranda."""
    alat = semua_alat() if alat is None else alat
    return [(nama, [a for a in alat if a["grup"] == kode]) for kode, nama in jobs.GRUP.items()]


PENYEDIA = {"@type": "GovernmentOrganization", "name": "Stasiun Geofisika Kelas I Jayapura BMKG"}


def faq(t=None):
    """Tanya jawab yang tampil di halaman dan dipakai untuk data terstruktur FAQPage."""
    nama = t["judul"] if t else "Utilitas"
    return [
        (f"Apakah {nama} ini gratis?",
         "Ya, sepenuhnya gratis. Tidak perlu mendaftar atau masuk, tidak ada batas langganan, dan hasilnya tanpa "
         "watermark dari kami."),
        ("Apakah berkas saya aman?",
         f"Berkas diproses di server Stasiun Geofisika Kelas I Jayapura BMKG, tidak dikirim ke layanan pihak ketiga, "
         f"hanya bisa diunduh dari peramban yang mengunggahnya, dan dihapus otomatis {jobs.SIMPAN_MENIT} menit "
         "setelah diunggah. Anda juga bisa menghapusnya segera setelah mengunduh."),
        ("Berapa ukuran berkas maksimal?",
         f"Hingga {jobs.MAX_BERKAS_MB} MB per berkas dan {jobs.MAX_TOTAL_MB} MB per sekali proses."),
    ] + ([
        ("Apakah kata sandi saya disimpan?",
         "Tidak. Kata sandi hanya dipakai sekali saat berkas diproses, lalu dihapus dari server sebelum proses "
         "selesai, dan tidak pernah dicatat. Unlock PDF tidak membobol kata sandi: Anda harus mengetahuinya, "
         "dan gunakan hanya untuk dokumen milik Anda sendiri."),
    ] if t and t.get("slug") in ("kunci-pdf", "buka-kunci-pdf") else []) + list((t or {}).get("faq", []))


def _ld(*objs):
    """<script type=application/ld+json> yang aman disisipkan ke HTML."""
    data = json.dumps(list(objs) if len(objs) > 1 else objs[0], ensure_ascii=False)
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return mark_safe(f'<script type="application/ld+json">{data}</script>')


def _abs(request, path):
    return (getattr(settings, "SITE_URL", "") or request.build_absolute_uri("/")[:-1]) + path


def _jsonld(request, t=None, tanya_jawab=None):
    index_url = _abs(request, reverse("utilitas:index"))
    crumbs = [{"@type": "ListItem", "position": 1, "name": "Beranda", "item": _abs(request, "/")},
              {"@type": "ListItem", "position": 2, "name": "Utilitas", "item": index_url}]
    tanya = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
        for q, a in (tanya_jawab or faq(t) + list((t or {}).get("en", {}).get("faq", [])))]}
    if t is None:
        app = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Utilitas Gratis: PDF dan Foto",
               "url": index_url, "isAccessibleForFree": True, "publisher": PENYEDIA,
               "hasPart": [{"@type": "WebApplication", "name": a["judul"], "url": _abs(request, a["url"])}
                           for a in semua_alat()]}
    else:
        url = _abs(request, t["url"])
        crumbs.append({"@type": "ListItem", "position": 3, "name": t["judul"], "item": url})
        app = {"@context": "https://schema.org", "@type": "WebApplication", "name": t["judul"], "url": url,
               "description": t["seo_desc"], "applicationCategory": "UtilitiesApplication",
               "operatingSystem": "Semua (berbasis peramban)", "browserRequirements": "Requires JavaScript",
               "isAccessibleForFree": True, "inLanguage": "id", "provider": PENYEDIA,
               "offers": {"@type": "Offer", "price": "0", "priceCurrency": "IDR"}}
        if t.get("en"):                                # halaman dwibahasa: ringkasan Inggris di halaman yang sama
            app.update(inLanguage=["id", "en"], alternateName=t["en"]["judul"])
    return _ld(app, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": crumbs},
               {"@context": "https://schema.org", **tanya})


def index(request):
    alat = semua_alat()
    return render(request, "utilitas/index.html", {
        "alat": alat, "simpan_menit": jobs.SIMPAN_MENIT,
        "grup": grup_alat(alat),
        "faq": faq(), "jsonld": _jsonld(request), "max_mb": jobs.MAX_BERKAS_MB,
    })


def alat(request, slug):
    t = _alat(slug)
    if request.method != "POST":
        return render(request, "utilitas/alat.html", {
            "t": t, "alat": semua_alat(), "max_mb": jobs.MAX_BERKAS_MB,
            "total_mb": jobs.MAX_TOTAL_MB, "simpan_menit": jobs.SIMPAN_MENIT,
            "faq": faq(t), "jsonld": _jsonld(request, t),
        })
    return _kirim(request, t)


def _gagal(request, t, pesan, code=400):
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"error": pesan}, status=code)
    messages.error(request, pesan)
    return redirect("utilitas:alat", slug=t["slug"])


def _kirim(request, t):
    if not t["tersedia"]:
        return _gagal(request, t, f"{t['judul']} belum tersedia di server.", 503)
    uploads = request.FILES.getlist("berkas")
    ekstra = {k: request.FILES.get(k) for k in t.get("ekstra", {})}
    pesan = jobs.validasi(t["slug"], uploads) or jobs.validasi_ekstra(t["slug"], ekstra)
    if not pesan and t["slug"] == "hapus-latar":
        mode = request.POST.get("mode_latar")
        if mode == "gambar" and not ekstra.get("latar"):
            pesan = "Pilih gambar latar baru, atau pilih jenis latar lain."
        elif mode == "warna" and not re.fullmatch(r"#[0-9a-fA-F]{6}", request.POST.get("warna", "")):
            pesan = "Pilih warna latar."
    if not pesan:
        for kolom, (minimal, teks) in t.get("wajib", {}).items():
            if len(request.POST.get(kolom, "").strip()) < minimal:
                pesan = teks
                break
    if pesan:
        return _gagal(request, t, pesan)
    kunci = f"utilitas:ip:{client_ip(request)}"
    cache.add(kunci, 0, 3600)
    try:
        jumlah = cache.incr(kunci)
    except ValueError:
        jumlah = 1
    if jumlah > jobs.BATAS_PER_JAM:
        return _gagal(request, t, "Terlalu banyak permintaan dari alamat Anda. Coba lagi dalam satu jam.", 429)
    if jobs.antrean_penuh():
        return _gagal(request, t, "Server sedang sibuk memproses berkas lain. Coba lagi beberapa menit lagi.", 503)
    try:
        job_id = jobs.buat(t["slug"], uploads, {k: request.POST.get(k, "") for k in (*jobs.OPSI, *jobs.TEKS_BEBAS)},
                           ekstra)
    except ValueError as exc:
        return _gagal(request, t, str(exc))
    daftar = [j for j in request.session.get(SESI, []) if jobs.status(j)][-19:] + [job_id]
    request.session[SESI] = daftar
    from .tasks import proses
    try:
        proses.delay(job_id)
    except Exception:                                    # noqa: BLE001 — broker (redis) mati
        jobs.hapus(job_id)
        return _gagal(request, t, "Antrean pemrosesan tidak tersedia. Coba lagi beberapa saat.", 503)
    url = reverse("utilitas:hasil", args=[job_id])
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"url": url})
    return redirect(url)


def hasil(request, job_id):
    _milik(request, job_id)
    st = jobs.status(job_id)
    return render(request, "utilitas/hasil.html", {
        "t": _alat(st["tool"]), "job_id": job_id, "st": st, "simpan_menit": jobs.SIMPAN_MENIT,
        "ukuran": jobs.tools.ukuran(st["ukuran"]) if st.get("ukuran") else "",
    })


def status(request, job_id):
    _milik(request, job_id)
    st = jobs.status(job_id)
    return JsonResponse({k: st.get(k) for k in ("state", "error", "info", "hasil")})


def unduh(request, job_id):
    _milik(request, job_id)
    path = jobs.hasil_path(job_id)
    if not path:
        raise Http404("Berkas belum siap")
    resp = FileResponse(open(path, "rb"), as_attachment=True, filename=path.name)
    resp["X-Robots-Tag"] = "noindex"
    resp["Cache-Control"] = "private, no-store"
    return resp


@require_POST
def hapus(request, job_id):
    _milik(request, job_id)
    tool = jobs.status(job_id).get("tool")
    jobs.hapus(job_id)
    request.session[SESI] = [j for j in request.session.get(SESI, []) if j != job_id]
    messages.success(request, "Berkas Anda sudah dihapus dari server.")
    return redirect("utilitas:alat", slug=tool) if tool in jobs.TOOLS else redirect("utilitas:index")


# --- Cek Risiko Gempa (interaktif) ---------------------------------------------------------------------

BATAS_CEK_PER_JAM = 120


def faq_gempa():
    return [
        ("Apakah Cek Risiko Gempa ini gratis?", "Ya, gratis dan tanpa daftar. Lokasi Anda hanya dipakai untuk "
         "menghitung hasil dan tidak disimpan."),
        ("Apa arti tingkat Tinggi, Sedang, dan Rendah?",
         "Tingkat menggambarkan perkiraan guncangan terkuat di lokasi Anda bila sesar aktif terdekat menghasilkan "
         "gempa sebesar magnitudo maksimumnya (Mmax): Tinggi untuk skala MMI VIII ke atas (bangunan tidak tahan "
         "gempa bisa rusak berat), Sedang untuk MMI VI–VII, Rendah untuk MMI V ke bawah. Ini bukan peluang atau "
         "ramalan kapan gempa terjadi."),
        ("Apakah gempa bisa diprediksi?", "Belum. Tidak ada lembaga di dunia yang bisa memprediksi waktu, tempat, "
         "dan kekuatan gempa secara tepat. Yang bisa dilakukan adalah mengenali sumber gempa di sekitar kita dan "
         "bersiap."),
        ("Apakah hasil ini bisa dipakai untuk desain bangunan?", "Tidak. Untuk perencanaan bangunan gunakan SNI "
         "1726:2019 dan Peta Sumber dan Bahaya Gempa Indonesia (PuSGeN) melalui tenaga ahli struktur."),
    ]


def cek_gempa(request):
    t = _interaktif("cek-risiko-gempa")
    from . import gempa_lokasi as gl
    return render(request, "utilitas/cek_gempa.html", {
        "t": t, "alat": semua_alat(), "faq": faq_gempa(), "jsonld": _jsonld(request, t, faq_gempa()),
        "radius": {"sesar": gl.RADIUS_SESAR, "sejarah": gl.RADIUS_SEJARAH, "katalog": gl.RADIUS_KATALOG},
        "tempat": _tempat(),
    })


def _tempat():
    """[[label, lat, lon], ...] untuk pencarian di peramban: semua kabupaten/kota Indonesia, ditambah distrik dan
    nama kota/kampung di Tanah Papua."""
    hasil = cache.get("utilitas:tempat_indo")
    if hasil is None:
        try:
            from isoseismal.felt import ALIASES, gazetteer
            from .wilayah_indo import daftar_kabkota
            hasil = daftar_kabkota() + [["Jakarta", -6.1754, 106.8272]]
            seen = set()
            for key, (label, level, lon, lat) in sorted(gazetteer().items()):
                if level == "kabupaten":                  # sudah ada di daftar_kabkota()
                    continue
                # nama kota/kampung dari ALIASES (Sentani, Waena, Timika) ditulis apa adanya
                teks = label if key in ALIASES else f"Distrik {label}"
                if teks not in seen:
                    seen.add(teks)
                    hasil.append([teks, lat, lon])
            hasil.sort(key=lambda x: x[0])
            cache.set("utilitas:tempat_indo", hasil, 24 * 3600)
        except Exception:                                 # noqa: BLE001 — pencarian hanya pelengkap
            logger.exception("Daftar tempat pencarian gagal dibuat")
            hasil = []
    return hasil


@require_POST
def cek_gempa_api(request):
    from . import gempa_lokasi as gl
    try:
        data = json.loads(request.body or b"{}")
        lat, lon = float(data.get("lat")), float(data.get("lon"))
    except (TypeError, ValueError):
        return JsonResponse({"error": "Koordinat tidak valid."}, status=400)
    if not (math.isfinite(lat) and math.isfinite(lon)) or not gl.di_indonesia(lat, lon):
        return JsonResponse({"error": "Lokasi di luar wilayah Indonesia. Pilih titik di peta Indonesia."}, status=400)
    kunci = f"utilitas:cekgempa:{client_ip(request)}"
    cache.add(kunci, 0, 3600)
    try:
        jumlah = cache.incr(kunci)
    except ValueError:
        jumlah = 1
    if jumlah > BATAS_CEK_PER_JAM:
        return JsonResponse({"error": "Terlalu banyak permintaan. Coba lagi dalam satu jam."}, status=429)
    resp = JsonResponse(gl.cek(lat, lon), json_dumps_params={"ensure_ascii": False})
    resp["Cache-Control"] = "no-store"
    return resp


# --- Kalender Bulan & Gerhana (interaktif) --------------------------------------------------------------

def faq_bulan():
    return [
        ("Kapan bulan purnama berikutnya?", "Lihat daftar fase utama di halaman ini; waktunya dalam WIT dan dihitung "
         "dengan efemeris JPL DE421 yang juga dipakai untuk data terbit-terbenam Stasiun Geofisika Jayapura."),
        ("Apakah gerhana terlihat dari Jayapura?", "Setiap gerhana dicantumkan beserta keterlihatannya di kota yang "
         "dipilih: terlihat, terlihat sebagian, atau tidak terlihat, lengkap dengan jam mulai, puncak, dan selesai."),
        ("Apakah data hilal ini menentukan awal Ramadan atau Lebaran?", "Tidak. Data hisab di sini hanya untuk "
         "edukasi. Awal bulan Hijriah di Indonesia ditetapkan oleh Kementerian Agama melalui sidang isbat dengan "
         "mempertimbangkan hasil hisab dan rukyat di seluruh Indonesia."),
        ("Bolehkah melihat gerhana Matahari langsung?", "Jangan. Melihat Matahari tanpa pelindung khusus (kacamata "
         "gerhana bersertifikat ISO 12312-2 atau filter Matahari) bisa merusak mata secara permanen, termasuk saat "
         "gerhana sebagian maupun cincin. Gerhana Bulan aman dilihat langsung."),
    ]


def kalender_bulan(request):
    import datetime as _dt
    from . import langit
    t = _interaktif("kalender-bulan")
    sekarang = _dt.datetime.now(langit.WIT).date()
    nama_kota = request.GET.get("kota") or "Jayapura"
    if nama_kota not in [c["name"] for c in langit.kota_list()]:
        nama_kota = "Jayapura"
    try:
        tahun = int(request.GET.get("tahun") or sekarang.year)
        bulan = int(request.GET.get("bulan") or sekarang.month)
    except ValueError:
        tahun, bulan = sekarang.year, sekarang.month
    if not (langit.TAHUN_MIN <= tahun <= langit.TAHUN_MAKS and 1 <= bulan <= 12):
        tahun, bulan = sekarang.year, sekarang.month
    sebelum = (tahun, bulan - 1) if bulan > 1 else (tahun - 1, 12)
    sesudah = (tahun, bulan + 1) if bulan < 12 else (tahun + 1, 1)
    kal = langit.kalender(tahun, bulan, nama_kota)
    minggu, baris = [], [None] * kal["kosong_awal"]
    for h in kal["hari"]:
        h = dict(h, hari_ini=(h["tanggal"] == sekarang.isoformat()))
        baris.append(h)
        if len(baris) == 7:
            minggu.append(baris)
            baris = []
    if baris:
        minggu.append(baris + [None] * (7 - len(baris)))
    faq_ = faq_bulan()
    return render(request, "utilitas/kalender_bulan.html", {
        "t": t, "alat": semua_alat(), "faq": faq_, "jsonld": _jsonld(request, t, faq_),
        "kota_list": [c["name"] for c in langit.kota_list()], "kota": nama_kota,
        "tahun": tahun, "bulan": bulan, "nama_bulan": langit.BULAN[bulan], "bulan_list": list(enumerate(langit.BULAN))[1:],
        "tahun_list": range(min(sekarang.year - 5, tahun), max(sekarang.year + 10, tahun) + 1),
        "sebelum": sebelum, "sesudah": sesudah, "minggu": minggu,
        "utama": [dict(u, teks=langit.teks_waktu(f"{u['tanggal']}T{u['jam']}:00+09:00")) for u in kal["utama"]],
        "kini": _tampil_kini(langit.hari_ini(nama_kota)) if (tahun, bulan) == (sekarang.year, sekarang.month) else None,
        "gerhana": _tampil_gerhana(langit.gerhana(tahun, nama_kota)), "hilal": _tampil_hilal(langit.hilal(tahun, bulan, nama_kota)),
        "batas": (langit.TAHUN_MIN, langit.TAHUN_MAKS),
    })


def _tampil_gerhana(daftar):
    from . import langit
    out = []
    for g in daftar:
        lok = dict(g["lokal"])
        for k in ("mulai", "puncak", "selesai"):
            if lok.get(k):
                lok[k + "_jam"] = langit.jam(lok[k])
        lok["terlihat"] = not lok["status"].startswith("tidak")
        out.append(dict(g, puncak_teks=langit.teks_waktu(g["puncak"]), lokal=lok))
    return out


def _tampil_hilal(daftar):
    from . import langit
    return [dict(h, ijtimak_teks=langit.teks_waktu(h["ijtimak"]), maghrib_teks=langit.teks_waktu(h["maghrib"]))
            for h in daftar]


def _tampil_kini(k):
    from . import langit
    return dict(k, berikut=[dict(b, teks=langit.teks_waktu(b["waktu"])) for b in k["berikut"]])

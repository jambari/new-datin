import datetime
import json
import shutil
import tempfile
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from . import builder, data as data_mod
from .pages import render_pages
from .palettes import PALETTES, css_vars, palette

WIT = ZoneInfo("Asia/Jayapura")
UTC = datetime.timezone.utc


def _png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    return buf.getvalue()


def _events(n_small=3, big=6.4):
    ev = [{"latitude": -2.5, "longitude": 140.7, "magnitude": 2.0 + i * 0.1, "depth": 10.0, "time": "x",
           "location": "Dekat Jayapura-Papua"} for i in range(n_small)]
    ev.append({"latitude": -5.4, "longitude": 141.9, "magnitude": big, "depth": 108.0,
               "time": "2026-10-29 03:26:49 UTC", "location": "155 Km Tenggara Oksibil-Papuapegngn"})
    return ev


class PaletteTest(TestCase):
    def test_twelve_distinct_schemes(self):
        self.assertEqual(sorted(PALETTES), list(range(1, 13)))
        self.assertEqual(len({PALETTES[m][1] for m in PALETTES}), 12)          # warna dasar beda tiap bulan
        pal = palette(10)
        self.assertEqual(pal["sections"]["s0"], pal["base"])
        css = css_vars(pal)
        self.assertIn(f"--navy:{pal['base']}", css)
        self.assertIn(f"--s2:{pal['sections']['s2']}", css)


class DataTest(TestCase):
    def setUp(self):
        from almanac.models import SunMoonEvent
        from berita.models import Berita
        from hujan.models import Hujan
        from lightning.models import DailyStrikeSummary
        from magnet.models import KIndexDaily
        from repository.models import FeltEarthquake
        self.user = User.objects.create_user("jambari")
        FeltEarthquake.objects.create(event_datetime=datetime.datetime(2026, 10, 7, 5, 44, 23, tzinfo=UTC),
                                      latitude=-0.88, longitude=134.16, magnitude=4.0, depth_km=16,
                                      wilayah="Pusat gempa berada di laut 13 km Timur Manokwari",
                                      dirasakan="III Manokwari, II-III Sorong")
        for d, obs, kat in ((1, 0.7, "sangat ringan"), (3, 73.7, "sangat lebat"), (5, 0.0, "nihil")):
            Hujan.objects.create(tanggal=datetime.date(2026, 10, d), obs=obs, kategori=kat)
        KIndexDaily.objects.create(tanggal=datetime.date(2026, 10, 4), k_values=[5, 5, 5, 5, 5, 5, 5, 4])
        KIndexDaily.objects.create(tanggal=datetime.date(2026, 10, 5), k_values=[1, 1, 1, 1, 1, 1, 1, 1])
        DailyStrikeSummary.objects.create(summary_date=datetime.date(2026, 10, 31), cg_plus_count=4968,
                                          cg_minus_count=6917, total_count=11885)
        DailyStrikeSummary.objects.create(summary_date=datetime.date(2026, 10, 2), cg_plus_count=1,
                                          cg_minus_count=2, total_count=3)
        Berita.objects.create(title="Uji <Sirine>", excerpt="Ringkas.", author=self.user,
                              content='<p>Paragraf satu.</p><figure><img src="/media/tidak-ada.jpg">'
                                      '<figcaption>Foto</figcaption></figure><h2>Sub</h2><p>Dua &amp; tiga.</p>',
                              status=Berita.STATUS_PUBLISHED,
                              published_at=datetime.datetime(2026, 10, 26, 15, tzinfo=WIT))
        Berita.objects.create(title="Draf", content="<p>x</p>", author=self.user, status=Berita.STATUS_DRAFT,
                              published_at=datetime.datetime(2026, 10, 27, 15, tzinfo=WIT))
        Berita.objects.create(title="November", content="<p>x</p>", author=self.user,
                              status=Berita.STATUS_PUBLISHED,
                              published_at=datetime.datetime(2026, 11, 1, 1, tzinfo=WIT))     # 31 Okt UTC
        SunMoonEvent.objects.create(date=datetime.date(2026, 11, 1), city="Jayapura",
                                    sun_rise=datetime.datetime(2026, 10, 31, 20, 14, tzinfo=UTC), moon_phase=0.7)

    def collect(self):
        with mock.patch("repository.views._qc_map_entries_by_date", return_value=_events()):
            return data_mod.collect(2026, 10)

    def test_collect_numbers(self):
        d = self.collect()
        g = d["gempa"]
        self.assertEqual((g["n"], g["mag_max"], g["mag_min"]), (4, 6.4, 2.0))
        self.assertEqual(g["mag_dist"][0][1], 3)
        self.assertEqual(g["mag_dist"][2][1], 1)
        self.assertEqual(g["depth_dist"][1][1], 1)
        self.assertEqual(g["biggest"]["location"], "155 km Tenggara Oksibil")
        f = g["felt"][0]
        self.assertEqual(f["lokasi"], "13 km Timur Manokwari (laut)")
        self.assertEqual((f["mmi"], g["felt_mmi_max_romawi"]), (3, "III"))
        self.assertEqual(f["time_wit"], "2026-10-07 14:44:23")
        h = d["hujan"]
        self.assertEqual((h["wet_days"], h["dry_days"], h["max"], h["max_day"], h["heavy_days"]), (2, 1, 73.7, 3, 1))
        self.assertEqual(len(h["missing"]), 28)
        m = d["magnet"]
        self.assertEqual((m["a_max_day"], m["k_max"], m["quiet_days"]), (4, 5, 1))
        self.assertEqual(m["storms"][0]["day"], 4)
        p = d["petir"]
        self.assertEqual((p["total"], p["peak"]["day"], p["active_days"]), (11888, 31, 2))
        self.assertEqual([k["title"] for k in d["kegiatan"]], ["Uji <Sirine>"])     # draf & bulan lain tidak
        k = d["kegiatan"][0]
        self.assertEqual(k["blocks"], [("p", "Paragraf satu."), ("h", "Sub"), ("p", "Dua & tiga.")])
        self.assertEqual(k["images"], [])                       # berkas tidak ada → tidak dipakai
        lp = d["lampiran"]
        self.assertEqual((lp["label"], lp["cities"][0]["city"]), ("November 2026", "Jayapura"))
        self.assertEqual(lp["cities"][0]["rows"][0][:2], [1, "05:14"])               # WIT
        json.dumps(d)                                           # bisa disimpan sebagai data.json

    def test_pages_escape_and_paginate(self):
        d = self.collect()
        asset = lambda name, static=False: ("/s/" if static else "/i/") + name
        pages, first = render_pages(d, {}, palette(10), asset)
        html = "".join(pages)
        self.assertIn("Uji &lt;Sirine&gt;", html)
        self.assertNotIn("Uji <Sirine>", html)
        self.assertIn("Gambar tidak tersedia", html)            # gambar gagal tidak merusak halaman
        self.assertEqual(first["s0"], 2)
        self.assertLess(first["s2"], first["s3"])
        self.assertIn(f'<span class="p">{first["s4"]:02d}</span>', html)     # daftar isi = halaman sebenarnya
        self.assertIn("Edisi Oktober 2026", html)
        self.assertIn("Jayapura, November 2026", html)


@override_settings(BULETIN_CHROME="chrome-palsu")
class BuildAndViewsTest(TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="buletin-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.settings_ctx = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        self.settings_ctx.enable()
        self.addCleanup(self.settings_ctx.disable)
        self.user = User.objects.create_user("lidya")

    def _fake_chrome(self, cmd, **kw):
        out = next(c for c in cmd if c.startswith("--print-to-pdf=")).split("=", 1)[1]
        Path(out).write_bytes(b"%PDF-1.4 palsu")
        return mock.Mock(returncode=0, stderr="")

    SESAR_ROWS = [[1, "Sorong Fault", "Sorong Fault Waigeo", "Sesar geser", 7.7, 12.0, 120.0],
                  [2, "Yapen Fault", "Yapen <Barat>", "Sesar geser", 7.6, 20.0, 90.0]]

    def _build(self, gmt_ok=False, fallback_ok=False, sesar_ok=True):
        def gmt(path, y, m):
            if not gmt_ok:
                raise RuntimeError("pygmt tidak ada")
            Path(path).write_bytes(_png())
            return path.name

        def fallback(path, y, m):
            if not fallback_ok:
                raise RuntimeError("tile OSM tidak terjangkau")
            Path(path).write_bytes(_png())
            return path.name
        sesar_png = Path(self.tmp) / "sesar-src.png"
        sesar_png.write_bytes(_png())

        def sesar(*a, **kw):
            if not sesar_ok:
                raise RuntimeError("pygmt tidak ada")
            return sesar_png, self.SESAR_ROWS
        with mock.patch("repository.views._qc_map_entries_by_date", return_value=_events()), \
                mock.patch("buletin.sesar.render_png", side_effect=sesar), \
                mock.patch("buletin.figures.seismicity_map", side_effect=gmt), \
                mock.patch("buletin.figures.seismicity_map_fallback", side_effect=fallback), \
                mock.patch("buletin.builder.subprocess.run", side_effect=self._fake_chrome):
            return builder.build(2026, 10)

    def _saved(self):
        return json.loads((builder.edisi_dir(2026, 10) / "data.json").read_text())

    def test_peta_gmt_utama(self):
        self._build(gmt_ok=True)
        figs = self._saved()["_figs"]
        self.assertEqual(figs["peta_seismisitas"], "peta-seismisitas.png")
        self.assertNotIn("peta_seismisitas_cadangan", figs)
        self.assertFalse(any("peta" in w.lower() and "seismisitas" in w.lower()
                             for w in builder.status(2026, 10)["warnings"]))

    def test_peta_cadangan_bila_gmt_gagal(self):
        self._build(fallback_ok=True)
        figs = self._saved()["_figs"]
        self.assertTrue(figs["peta_seismisitas_cadangan"])
        self.assertTrue(any("peta cadangan OpenStreetMap" in w for w in builder.status(2026, 10)["warnings"]))
        html = (builder.edisi_dir(2026, 10) / "buletin.html").read_text()
        self.assertIn("(peta dasar OpenStreetMap)", html)
        self.assertNotIn("Bintang merah", html)

    def test_lampiran_peta_sesar(self):
        self._build(gmt_ok=True)
        saved = self._saved()
        self.assertEqual(saved["_figs"]["peta_sesar"], "peta-sesar-papua.png")
        self.assertEqual(saved["sesar"][1][2], "Yapen <Barat>")
        html = (builder.edisi_dir(2026, 10) / "buletin.html").read_text()
        self.assertIn("Peta Sesar Aktif Wilayah Papua", html)
        self.assertIn("Segmen sesar aktif wilayah Papua", html)
        self.assertIn("Yapen &lt;Barat&gt;", html)
        self.assertIn("Peta sesar aktif wilayah Papua · Terbit-terbenam", html)     # daftar isi
        self.assertIn("Tabel 1. K-indeks", html)                 # tanpa gempabumi dirasakan: nomor tidak loncat
        self.assertIn("Tabel 2. Segmen sesar", html)
        from docx import Document
        doc = Document(str(builder.edisi_dir(2026, 10) / "buletin.docx"))
        self.assertIn("Peta Sesar Aktif Wilayah Papua", [p.text for p in doc.paragraphs])

    def test_peta_sesar_gagal(self):
        self._build(gmt_ok=True, sesar_ok=False)
        self.assertEqual(builder.status(2026, 10)["state"], "ready")
        self.assertTrue(any("Peta sesar aktif Papua" in w for w in builder.status(2026, 10)["warnings"]))
        html = (builder.edisi_dir(2026, 10) / "buletin.html").read_text()
        self.assertNotIn("Peta Sesar Aktif Wilayah Papua", html)
        self.assertIn("Glosarium · Terbit-terbenam", html)

    def test_gmt_dicoba_ulang(self):
        from buletin import figures
        out = Path(self.tmp) / "src.png"
        out.write_bytes(b"png")
        with mock.patch("repository.views.gmt_seismicity_png", side_effect=[RuntimeError("sesaat"), out]) as gmt:
            self.assertEqual(figures.seismicity_map(Path(self.tmp) / "peta.png", 2026, 10), "peta.png")
        self.assertEqual(gmt.call_count, 2)
        with mock.patch("repository.views.gmt_seismicity_png", side_effect=RuntimeError("rusak")):
            with self.assertRaises(RuntimeError):
                figures.seismicity_map(Path(self.tmp) / "peta.png", 2026, 10)

    def test_build_writes_pdf_docx_and_status(self):
        self.assertTrue(self._build())
        d = builder.edisi_dir(2026, 10)
        st = builder.status(2026, 10)
        self.assertEqual(st["state"], "ready", st)
        self.assertEqual(st["palette"], PALETTES[10][0])
        self.assertTrue(any("Peta seismisitas (GMT maupun cadangan OSM)" in w for w in st["warnings"]))
        self.assertTrue((d / "buletin.pdf").read_bytes().startswith(b"%PDF"))
        from docx import Document
        doc = Document(str(d / "buletin.docx"))
        heads = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
        self.assertIn("Gempabumi", heads)
        self.assertIn("Daftar Istilah", heads)
        saved = json.loads((d / "data.json").read_text())
        self.assertIn("gempa_mag", saved["_figs"])
        self.assertTrue((d / "img" / saved["_figs"]["gempa_mag"]).exists())

    def test_build_error_is_reported(self):
        with mock.patch("buletin.data.collect", side_effect=ValueError("rusak")):
            self.assertFalse(builder.build(2026, 10))
        st = builder.status(2026, 10)
        self.assertEqual((st["state"], st["error"]), ("error", "rusak"))

    def test_views(self):
        url = reverse("buletin:index")
        self.assertEqual(self.client.get(url).status_code, 302)                  # wajib login
        self.client.force_login(self.user)
        page = self.client.get(url)
        self.assertContains(page, "Siapkan Buletin")
        self.assertContains(page, PALETTES[1][0])
        with mock.patch("buletin.tasks.build_buletin.delay") as delay:
            r = self.client.post(reverse("buletin:siapkan"), {"year": 2026, "month": 10})
        delay.assert_called_once_with(2026, 10)
        self.assertRedirects(r, reverse("buletin:pratinjau", args=[2026, 10]), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("buletin:pratinjau", args=[2026, 10])), "Sedang disiapkan")
        self.assertEqual(self.client.get(reverse("buletin:status", args=[2026, 10])).json()["state"], "building")
        with mock.patch("buletin.tasks.build_buletin.delay") as delay:          # sedang jalan: tidak diulang
            self.client.post(reverse("buletin:siapkan"), {"year": 2026, "month": 10})
        delay.assert_not_called()
        self.assertEqual(self.client.get(reverse("buletin:unduh", args=[2026, 10, "pdf"])).status_code, 404)

        self._build()
        pv = self.client.get(reverse("buletin:pratinjau", args=[2026, 10]))
        self.assertContains(pv, "Unduh Word")
        self.assertContains(pv, "Perlu dicek")
        self.assertContains(pv, "/lapbul/buletin/2026/10/img/")
        self.assertContains(pv, "--navy:" + PALETTES[10][1])
        img = json.loads((builder.edisi_dir(2026, 10) / "data.json").read_text())["_figs"]["gempa_mag"]
        self.assertEqual(self.client.get(reverse("buletin:gambar", args=[2026, 10, img])).status_code, 200)
        self.assertEqual(self.client.get(reverse("buletin:gambar", args=[2026, 10, "..data.json"])).status_code, 404)
        r = self.client.get(reverse("buletin:unduh", args=[2026, 10, "docx"]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("Oktober 2026.docx", r["Content-Disposition"])
        self.assertEqual(self.client.get(reverse("buletin:unduh", args=[2026, 10, "exe"])).status_code, 404)
        idx = self.client.get(url)
        self.assertContains(idx, "Siap")
        self.assertContains(idx, "Generate ulang")
        self.assertContains(idx, 'href="/lapbul/buletin/2026/10/" target="_blank"')
        with mock.patch("buletin.tasks.build_buletin.delay") as delay:              # tombol Generate ulang
            self.client.post(reverse("buletin:siapkan"), {"year": 2026, "month": 10})
        delay.assert_called_once_with(2026, 10)

    def test_future_or_invalid_month_rejected(self):
        self.client.force_login(self.user)
        nxt = datetime.date.today().replace(day=28) + datetime.timedelta(days=10)
        with mock.patch("buletin.tasks.build_buletin.delay") as delay:
            self.client.post(reverse("buletin:siapkan"), {"year": nxt.year, "month": nxt.month})
            self.client.post(reverse("buletin:siapkan"), {"year": 2026, "month": 13})
        delay.assert_not_called()

    def test_broker_down(self):
        self.client.force_login(self.user)
        with mock.patch("buletin.tasks.build_buletin.delay", side_effect=OSError("redis mati")):
            r = self.client.post(reverse("buletin:siapkan"), {"year": 2026, "month": 10})
        self.assertRedirects(r, reverse("buletin:index"), fetch_redirect_response=False)
        self.assertEqual(builder.status(2026, 10)["state"], "error")


class SidebarTest(TestCase):
    def test_menu_link(self):
        self.client.force_login(User.objects.create_user("x"))
        self.assertContains(self.client.get(reverse("buletin:index")), 'href="/lapbul/buletin/"')


class DaftarIsiDinamisTest(TestCase):
    """Nomor halaman Daftar Isi mengikuti jumlah gempabumi dirasakan (shakemap) dan kegiatan (berita)."""

    def _data(self, n_felt, n_keg):
        felt = {"time_utc": "2026-10-07 05:44:23", "time_wit": "2026-10-07 14:44:23", "tanggal": "7 Oktober",
                "lat": -0.88, "lon": 134.16, "mag": 4.0, "depth": 16, "lokasi": "Manokwari", "dirasakan": "III",
                "mmi": 3, "image_path": None, "is_shakemap": True}
        keg = {"title": "Kegiatan", "tanggal": "26 Oktober", "day": 26, "excerpt": "", "url": "u",
               "blocks": [("p", "Teks.")], "images": [("x", "")]}
        days = [{"day": i, "obs": 0, "kategori": "Nihil", "k": [1] * 8, "a": 5, "kriteria": "Tenang", "total": 0,
                 "pos": 0, "neg": 0, "has": True} for i in range(1, 32)]
        return {
            "year": 2026, "month": 10, "bulan": "Oktober", "label": "Oktober 2026", "terbit": "November 2026",
            "site": "s",
            "gempa": {"n": 10, "mag_min": 1, "mag_max": 5, "biggest": None, "mag_dist": [["a", 1]] * 3,
                      "depth_dist": [["a", 1]] * 3, "shallow_pct": 90, "felt": [felt] * n_felt,
                      "felt_mmi_max": 3 if n_felt else 0, "felt_mmi_max_romawi": "III" if n_felt else "",
                      "felt_strongest": felt if n_felt else None},
            "hujan": {"days": days, "ndays": 31, "n_data": 31, "missing": [], "total": 0, "wet_days": 0,
                      "dry_days": 31, "dry_pct": 100, "max": None, "max_day": None, "max_kategori": "",
                      "heavy_days": 0, "kategori": [["Nihil", 31, 100.0]]},
            "magnet": {"days": days, "ndays": 31, "missing": [], "a_max": 5, "a_max_day": 1, "a_max_kriteria": "Tenang",
                       "storms": [], "quiet_days": 31, "k_max": 1, "k_max_days": [1]},
            "petir": {"days": days, "ndays": 31, "missing": [], "total": 0, "pos": 0, "neg": 0, "active_days": 0,
                      "peak": None, "has_grid": False},
            "kegiatan": [keg] * n_keg,
            "lampiran": {"year": 2026, "month": 11, "label": "November 2026",
                         "cities": [{"city": "Jayapura", "rows": [[1, "-", "-", "-", "-", "-"]]}] * 4},
        }

    def test_toc_matches_real_pages(self):
        import re
        asset = lambda name, static=False: name
        hasil = {}
        for n_felt, n_keg in ((0, 0), (8, 2), (15, 5)):
            figs = {f"shakemap_{i}": "x.jpg" for i in range(n_felt)}
            figs.update({f"berita_{i}_0": "x.jpg" for i in range(n_keg)})
            pages, first = render_pages(self._data(n_felt, n_keg), figs, palette(10), asset)
            toc = [int(t) for t in re.findall(r'<span class="p">(\d+)</span>', "".join(pages))]
            self.assertEqual(toc, [first[s] for s in ("s1", "s2", "s3", "s4", "s5", "s6", "s7")])
            hasil[(n_felt, n_keg)] = (len(pages), first["s3"], first["s7"])
        # 8 dirasakan: tabel 1 hal + shakemap 2 hal; 15: tabel 2 hal + shakemap 4 hal.
        self.assertEqual(hasil[(8, 2)][1] - hasil[(0, 0)][1], 3)
        self.assertEqual(hasil[(15, 5)][1] - hasil[(0, 0)][1], 6)
        # Kegiatan: 0 berita tetap 1 halaman keterangan; 5 berita = 5 halaman.
        self.assertEqual((hasil[(15, 5)][2] - hasil[(15, 5)][1]) - (hasil[(0, 0)][2] - hasil[(0, 0)][1]), 4)


class LapbulDatinTest(TestCase):
    """Lapbul Datin: bab VI–VIII dari data situs + Lampiran 1–3 dari template, Word + pratinjau pandoc."""

    def setUp(self):
        from repository.models import FeltEarthquake
        from lightning.models import DailyStrikeSummary
        from magnet.models import KIndexDaily
        self.tmp = tempfile.mkdtemp(prefix="lapbul-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        ctx = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        ctx.enable()
        self.addCleanup(ctx.disable)
        self.user = User.objects.create_user("lidya")
        FeltEarthquake.objects.create(event_datetime=datetime.datetime(2026, 10, 7, 5, 44, 23, tzinfo=UTC),
                                      latitude=-0.88, longitude=134.16, magnitude=4.0, depth_km=16,
                                      wilayah="Pusat gempa berada di laut 13 km Timur Manokwari",
                                      dirasakan="III Manokwari")
        KIndexDaily.objects.create(tanggal=datetime.date(2026, 10, 10), k_values=[3, 3, 3, 3, 5, 7, 7, 6])
        DailyStrikeSummary.objects.create(summary_date=datetime.date(2026, 10, 31), cg_plus_count=4968,
                                          cg_minus_count=6917, total_count=11885)

    def _events(self):
        ev = _events()
        for i, e in enumerate(ev):
            e["time"] = f"2026-10-{(i % 3) + 1:02d} 01:00:00 UTC"
        return ev

    STASIUN = [{"net": "IA", "sta": "WAMI", "location": "Wamena", "provin": "Papua", "merkdgtz": "Meisei-G1019-2018",
                "merkbb": "Nanometrics-Trillium120QA-2018", "merkac": "xxx", "lat": -4.0886, "lon": 138.9462}]

    def _build(self, pandoc_ok=True, sismon_ok=True):
        from buletin import lapbul
        felt_png = Path(self.tmp) / "felt.png"
        felt_png.write_bytes(_png())

        def pandoc(cmd, **kw):
            if not pandoc_ok:
                raise FileNotFoundError("pandoc")
            Path(cmd[cmd.index("-o") + 1]).write_text('<html><head></head><body><header id="title-block-header">'
                                                      '<h1>x</h1></header><p>VI. PRODUK GEOFISIKA</p></body></html>')
            return mock.Mock(returncode=0, stderr="")
        with mock.patch("repository.views._qc_map_entries_by_date", return_value=self._events()), \
                mock.patch("repository.views.gmt_seismicity_png", return_value=felt_png) as gmt, \
                mock.patch("buletin.lapbul.subprocess.run", side_effect=pandoc), \
                mock.patch("buletin.stasiun.ambil", return_value=self.STASIUN,
                           side_effect=None if sismon_ok else OSError("timeout")), \
                mock.patch("buletin.stasiun._provinsi", side_effect=lambda rows: [r.update(provinsi="Papua Pegunungan")
                                                                                   for r in rows]):
            ok = lapbul.build(2026, 10)
        return ok, gmt

    def test_docx_content(self):
        ok, gmt = self._build()
        self.assertTrue(ok)
        self.assertTrue(gmt.call_args.kwargs["felt_only"])                   # Gambar 1: peta gempa dirasakan
        st = builder.status(2026, 10, "lapbul_datin")
        self.assertEqual(st["state"], "ready", st)
        from docx import Document
        doc = Document(str(builder.edisi_dir(2026, 10, "lapbul_datin") / "lapbul-datin.docx"))
        text = "\n".join(p.text for p in doc.paragraphs)
        for t in ("VI. PRODUK GEOFISIKA", "A. Data dan Informasi Gempabumi",
                  "B. Rekapitulasi Gempabumi Berdasarkan Magnitudo dan Kedalaman",
                  "C. Data dan Informasi Seismologi Teknik", "D. Data dan Informasi Magnet Bumi",
                  "E. Data dan Informasi Petir", "VII. PELAYANAN INFORMASI GEOFISIKA",
                  "VIII. TUGAS DAN KEGIATAN TAMBAHAN", "Tabel 30. Daftar Kegiatan Tambahan Stasiun",
                  "Lampiran 1. Daftar Stasiun Seismik", "Lampiran 3. Skala Intensitas Gempabumi (SIG) BMKG",
                  "Gambar 1. Peta Gempabumi Dirasakan Bulan Oktober 2026"):
            self.assertIn(t, text)
        self.assertNotIn(" SR", text)                                          # koreksi: magnitudo "M"
        self.assertNotIn("Tsunami", text)                                      # koreksi judul bagian B
        self.assertIn("rata-rata 8 nilai amplitudo", text)                     # koreksi definisi A-indeks
        self.assertNotIn("nilai maksimum", text)
        self.assertIn("terdapat 3 kejadian gempabumi dangkal", text)
        self.assertIn("1 hari, yaitu 10 Oktober (badai menengah).", text)       # tanpa "0 hari lainnya"
        self.assertNotIn("Badai lemah", text)
        self.assertIn("sambaran petir CG+ sebanyak 4.968 kali", text)
        tables = doc.tables
        felt = tables[0]
        self.assertEqual(felt.rows[1].cells[1].text, "2026-10-07 05:44:23")
        self.assertEqual(felt.rows[1].cells[6].text, "13 km Timur Manokwari (laut)")
        rekap = tables[1]
        self.assertEqual(rekap.rows[-1].cells[1].text, "Total")
        self.assertEqual(rekap.rows[-1].cells[2].text, "4")
        petir = next(t for t in tables if t.rows[0].cells[0].text == "NO" and len(t.columns) == 5
                     and t.rows[0].cells[2].text == "CG+")
        self.assertEqual(petir.rows[-2].cells[4].text, "11.885")
        self.assertTrue(any("WAMI" in t._tbl.xml for t in tables))             # Lampiran 1 dari template

    def test_views_and_separate_status(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("buletin:datin_index"))
        self.assertContains(page, "Lapbul Datin")
        self.assertNotContains(page, "Skema warna bulan ini")
        with mock.patch("buletin.tasks.build_lapbul_datin.delay") as delay:
            r = self.client.post(reverse("buletin:datin_siapkan"), {"year": 2026, "month": 10})
        delay.assert_called_once_with(2026, 10)
        self.assertRedirects(r, reverse("buletin:datin_pratinjau", args=[2026, 10]), fetch_redirect_response=False)
        self.assertEqual(builder.status(2026, 10)["state"], "none")           # buletin tidak tersentuh
        self.assertContains(self.client.get(reverse("buletin:datin_pratinjau", args=[2026, 10])), "Sedang disiapkan")
        self._build()
        pv = self.client.get(reverse("buletin:datin_pratinjau", args=[2026, 10]))
        self.assertContains(pv, "Pratinjau Lapbul Datin Oktober 2026")
        self.assertContains(pv, "VI. PRODUK GEOFISIKA")
        self.assertNotContains(pv, "title-block-header")
        self.assertNotContains(pv, "Unduh PDF")
        r = self.client.get(reverse("buletin:datin_unduh", args=[2026, 10, "docx"]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("Bahan Datin Lapbul - Oktober 2026.docx", r["Content-Disposition"])
        self.assertEqual(self.client.get(reverse("buletin:datin_unduh", args=[2026, 10, "pdf"])).status_code, 404)
        idx = self.client.get(reverse("buletin:datin_index"))
        self.assertContains(idx, 'href="/lapbul/datin/2026/10/" target="_blank"')
        self.assertContains(idx, "Generate ulang")

    def test_pandoc_missing(self):
        ok, _ = self._build(pandoc_ok=False)
        self.assertTrue(ok)
        st = builder.status(2026, 10, "lapbul_datin")
        self.assertTrue(any("Pratinjau tidak bisa dibuat" in w for w in st["warnings"]))
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("buletin:datin_pratinjau", args=[2026, 10])),
                            "Pratinjau tidak tersedia")

    def test_lampiran_metadata_stasiun(self):
        self._build()
        from docx import Document
        doc = Document(str(builder.edisi_dir(2026, 10, "lapbul_datin") / "lapbul-datin.docx"))
        paras = [p.text for p in doc.paragraphs]
        i_lamp = next(i for i, t in enumerate(paras) if t.startswith("Lampiran 1."))
        i_tab = next(i for i, t in enumerate(paras) if t.startswith("Tabel L1. Metadata 1 stasiun seismik"))
        i_jay = next(i for i, t in enumerate(paras) if t.strip().startswith("JAY"))
        self.assertLess(i_lamp, i_tab)
        self.assertLess(i_tab, i_jay)                                         # sebelum rincian JAY/GENI/...
        tab = next(t for t in doc.tables if t.rows[0].cells[1].text == "Kode")
        row = [c.text for c in tab.rows[1].cells]
        self.assertEqual(row[1:4], ["IA.WAMI", "Wamena", "Papua Pegunungan"])
        self.assertEqual(row[6:], ["Meisei G1019 2018", "Nanometrics Trillium120QA 2018", "–"])
        self.assertIn("Sumber: SISMON WRS BMKG", "\n".join(paras))
        alamat = "\n".join(t._tbl.xml for t in doc.tables)
        self.assertIn("Propinsi : Papua Selatan", alamat)                     # MMPI (Merauke)
        self.assertIn("Propinsi : Papua Pegunungan", alamat)                  # WAMI (Wamena)
        self.assertIn("Kota/Kabupaten : Jayawijaya", alamat)                  # WAMI: Wamena ibu kota Jayawijaya

    def test_sismon_tidak_terjangkau_pakai_salinan(self):
        self._build(sismon_ok=False)
        st = builder.status(2026, 10, "lapbul_datin")
        self.assertTrue(any("salinan tersimpan" in w for w in st["warnings"]))
        saved = json.loads((builder.edisi_dir(2026, 10, "lapbul_datin") / "data.json").read_text())
        self.assertEqual(saved["stasiun_sumber"], "salinan")
        self.assertGreaterEqual(len(saved["stasiun"]), 29)


class StasiunParseTest(TestCase):
    def test_parse_slmon_filters_upt_and_drops_ip(self):
        from buletin import stasiun
        feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": ["140.7032", "-2.5142", 1]},
                  "properties": {"net": "IA", "sta": "JAY", "location": "Jayapura", "provin": "Papua",
                                 "merkdgtz": "Nanometrics-Centaur", "merkbb": "Trillium", "merkac": "xxx",
                                 "uptbmkg": "Stageof-Jayapura", "ipaddr": "10.0.0.1", "latency1": "5s"}},
                 {"type": "Feature", "geometry": {"type": "Point", "coordinates": ["131.0", "-0.9", 1]},
                  "properties": {"net": "IA", "sta": "SWI", "uptbmkg": "Stageof-Sorong"}}]
        html = "<script>var datapeta = " + json.dumps({"type": "FeatureCollection", "features": feats}) + ";</script>"
        rows = stasiun.parse_slmon(html, "Stageof-Jayapura")
        self.assertEqual([r["sta"] for r in rows], ["JAY"])
        self.assertNotIn("ipaddr", rows[0])
        self.assertEqual((rows[0]["lat"], rows[0]["lon"]), (-2.5142, 140.7032))
        self.assertEqual(stasiun._spasi("BonggoTimur,Sarmi"), "Bonggo Timur, Sarmi")
        self.assertEqual(stasiun._alat("xxx"), "–")

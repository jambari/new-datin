from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import resolve, reverse

from random import Random

from .seleksi import bank, index, pembahasan, pilihan


class PaketTests(SimpleTestCase):
    def test_bank(self):
        for slug, sizes in [("skd", [30, 35, 45]), ("skb", [35, 35, 30])]:
            packages = set()
            for n in range(1, 31):
                groups = bank(slug, n)
                self.assertEqual(groups, bank(slug, n))
                self.assertEqual([len(rows) for rows in groups.values()], sizes)
                prompts = set()
                for rows in groups.values():
                    for question, options, reason, order, fig, ogs in rows:
                        self.assertEqual(len(set(options)), 5)
                        self.assertEqual(sorted(order), list(range(5)))
                        self.assertTrue(reason)
                        # soal figural sejenis berbagi kalimat; keunikan dilihat dari kalimat + gambarnya
                        prompts.add((question, repr(fig), repr(ogs)))
                self.assertEqual(len(prompts), sum(sizes))
                packages.add(frozenset(prompts))
            self.assertEqual(len(packages), 30)

    def test_download(self):
        for slug in ("skd", "skb"):
            self.assertIs(resolve(reverse(slug)).func, index)
            url = reverse(slug + "_pdf", args=[1])
            response = pembahasan(RequestFactory().get(url), slug, 1)
            self.assertTrue(response.content.startswith(b"%PDF"))


class PsikotesTests(TestCase):
    def test_halaman(self):
        from django.test import Client
        from .psikotes import BAGIAN, BUTIR
        c = Client()
        r = c.get(reverse("psikotes"))
        self.assertEqual(r.status_code, 200)
        for k in BAGIAN:
            self.assertContains(r, reverse("psikotes_bagian", args=[k]))
            self.assertEqual(c.get(reverse("psikotes_bagian", args=[k])).status_code, 200)
        self.assertEqual(c.get(reverse("psikotes_bagian", args=["lain"])).status_code, 404)
        self.assertContains(c.get(reverse("psikotes_bagian", args=["kepribadian"])), "ps-butir")

    def test_butir_seimbang(self):
        from collections import Counter
        from .psikotes import BUTIR, DIMENSI
        self.assertEqual(len(BUTIR), 50)
        self.assertEqual(Counter(d for _, d, _ in BUTIR), {d: 10 for d in DIMENSI})
        self.assertEqual(len({t for t, _, _ in BUTIR}), 50)


class GambarSoalTests(SimpleTestCase):
    def test_generator(self):
        from reportlab.graphics.shapes import Drawing
        from . import gambar_soal as g
        for buat in g.MATEMATIKA + g.FISIKA:
            for n in range(60):
                q, value, why, fig, keliru = buat(n)
                self.assertIsInstance(value, int, buat.__name__)
                self.assertGreater(value, 0, buat.__name__)
                self.assertTrue(q and why and fig)
                self.assertTrue(g.svg(fig).startswith("<svg"))
                self.assertIsInstance(g.drawing(fig), Drawing)
                opsi = pilihan(value, keliru, Random(n))
                self.assertEqual(opsi[0], str(value))
                self.assertEqual(len(set(opsi)), 5, (buat.__name__, n, opsi))
                self.assertTrue(all(int(x) > 0 for x in opsi))

    def test_paket_skb_bergambar(self):
        for n in (1, 15, 30):
            groups = bank("skb", n)
            self.assertEqual(sum(1 for r in groups["Matematika"] if r[4]), 10)
            self.assertEqual(sum(1 for r in groups["Fisika"] if r[4]), 9)
            self.assertFalse(any(r[4] for r in groups["Bahasa Inggris"]))


class FiguralTests(SimpleTestCase):
    def test_figural(self):
        from reportlab.graphics.shapes import Drawing
        from . import gambar_soal as g
        for buat in g.FIGURAL:
            for n in range(60):
                q, why, fig, opsi = buat(n)
                self.assertTrue(q and why)
                self.assertEqual(len(opsi), 5, (buat.__name__, n))
                self.assertEqual(len({d for d, _ in opsi}), 5, (buat.__name__, n, [d for d, _ in opsi]))
                self.assertEqual(len({repr(x) for _, x in opsi}), 5, (buat.__name__, n))
                for d, x in opsi:
                    self.assertTrue(g.svg(x, d).startswith("<svg"))
                    self.assertIsInstance(g.drawing(x, 0.6), Drawing)
                if fig:
                    self.assertIsInstance(g.drawing(fig), Drawing)

    def test_paket_skd_figural(self):
        for n in (1, 17, 30):
            tiu = bank("skd", n)["TIU"]
            self.assertEqual(sum(1 for r in tiu if r[5]), 10)
            self.assertFalse(any(r[5] for r in bank("skd", n)["TWK"]))


class SeoLatihanTests(TestCase):
    def ld(self, html):
        import json
        import re
        out = []
        for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
            d = json.loads(m)
            out += d if isinstance(d, list) else [d]
        return {x.get("@type"): x for x in out}

    def test_jsonld_dan_faq(self):
        from django.test import Client
        c = Client()
        for url, jenis in (("/utilitas/skd/", "CollectionPage"), ("/utilitas/skd/3/", "Quiz"), ("/utilitas/skb/", "CollectionPage"),
                           ("/utilitas/psikotes/", "CollectionPage"), ("/utilitas/psikotes/kraepelin/", "WebApplication"),
                           ("/utilitas/psikotes/kepribadian/", "WebApplication")):
            html = c.get(url).content.decode()
            ld = self.ld(html)
            self.assertIn(jenis, ld, url)
            self.assertIn("BreadcrumbList", ld, url)
            faq = ld["FAQPage"]["mainEntity"]
            self.assertTrue(faq, url)
            for q in faq:                                   # FAQ terstruktur harus tampil juga di halaman
                self.assertIn(q["name"], html, url)
        html = c.get("/utilitas/skd/7/").content.decode()
        self.assertIn("<title>Tryout SKD (CAT BKN) Paket 7", html)
        self.assertEqual(c.get("/utilitas/skd/31/").status_code, 404)

    def test_sitemap(self):
        from django.test import Client
        xml = Client().get("/sitemap.xml").content.decode()
        for path in ("/utilitas/psikotes/kraepelin/", "/utilitas/psikotes/kepribadian/", "/utilitas/skd/1/",
                     "/utilitas/skd/30/", "/utilitas/skb/30/"):
            self.assertIn(path + "</loc>", xml)


class ButirIpipTests(SimpleTestCase):
    def test_kunci_ipip(self):
        """Kunci arah IPIP 50 item tidak berubah saat terjemahan direvisi: 5 butir positif per dimensi kecuali
        E (5+/5−), A (6+/4−), C (6+/4−), N (2+/8−), O (7+/3−)."""
        from collections import Counter
        from .psikotes import BUTIR, DIMENSI
        hitung = Counter((d, a) for _, d, a in BUTIR)
        self.assertEqual(dict(hitung), {("E", 1): 5, ("E", -1): 5, ("A", 1): 6, ("A", -1): 4, ("C", 1): 6, ("C", -1): 4,
                                        ("N", 1): 2, ("N", -1): 8, ("O", 1): 7, ("O", -1): 3})
        self.assertEqual([d for _, d, _ in BUTIR[:5]], ["E", "A", "C", "N", "O"])     # urutan asli berselang
        for d in DIMENSI.values():
            self.assertTrue(d["saran_tinggi"] and d["saran_rendah"] and d["pendek"])

from django.test import RequestFactory, SimpleTestCase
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
                    for question, options, reason, order, fig in rows:
                        self.assertEqual(len(set(options)), 5)
                        self.assertEqual(sorted(order), list(range(5)))
                        self.assertTrue(reason)
                        prompts.add(question)
                self.assertEqual(len(prompts), sum(sizes))
                packages.add(frozenset(prompts))
            self.assertEqual(len(packages), 30)

    def test_download(self):
        for slug in ("skd", "skb"):
            self.assertIs(resolve(reverse(slug)).func, index)
            url = reverse(slug + "_pdf", args=[1])
            response = pembahasan(RequestFactory().get(url), slug, 1)
            self.assertTrue(response.content.startswith(b"%PDF"))


class PsikotesTests(SimpleTestCase):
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

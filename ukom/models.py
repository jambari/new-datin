"""Bank soal latihan Uji Kompetensi kenaikan jenjang Jabatan Fungsional di bidang MKG (BMKG).

Satu paket = 100 soal (60 teknis, 25 manajerial, 15 sosial kultural), 120 menit. Soal teknis punya satu jawaban
benar; soal manajerial dan sosial kultural berupa situasi kerja dengan nilai 1–5 untuk tiap pilihan.
Isi awal dimuat dari ukom/data/paket-NN.json lewat `manage.py muat_ukom`, lalu bisa disunting di admin.
Nilai pilihan dan pembahasan tidak pernah dikirim ke halaman ujian: hanya dikembalikan oleh endpoint penilaian.
"""
from django.db import models
from django.urls import reverse


class Paket(models.Model):
    # PermenPANRB 23/2023 tentang Jabatan Fungsional di Bidang MKG (pengganti JF Pengamat Meteorologi dan Geofisika)
    JABATAN = [
        ('analis_geofisika', 'Analis Geofisika'),
        ('analis_mk', 'Analis Meteorologi dan Klimatologi'),
        ('instrumentasi', 'Pengelola Instrumentasi MKG'),
        ('pranata', 'Pranata MKG'),
    ]
    JENJANG = [
        ('mahir', 'Mahir'), ('penyelia', 'Penyelia'),
        ('ahli_muda', 'Ahli Muda'), ('ahli_madya', 'Ahli Madya'), ('ahli_utama', 'Ahli Utama'),
    ]

    nomor = models.PositiveSmallIntegerField('nomor', unique=True)
    judul = models.CharField('judul', max_length=120)
    jabatan = models.CharField('jabatan fungsional', max_length=20, choices=JABATAN)
    jenjang = models.CharField('jenjang yang dituju', max_length=12, choices=JENJANG)
    tema = models.CharField('tema', max_length=300, blank=True, help_text='Ringkasan materi teknis, tampil di kartu.')
    durasi = models.PositiveSmallIntegerField('durasi (menit)', default=120)
    terbit = models.BooleanField('terbit', default=True, db_index=True)
    diperbarui = models.DateTimeField('diperbarui', auto_now=True)

    class Meta:
        ordering = ['nomor']
        verbose_name = 'Paket uji kompetensi'
        verbose_name_plural = 'Paket uji kompetensi'

    def __str__(self):
        return f'{self.nomor:02d}. {self.judul}'

    def get_absolute_url(self):
        return reverse('ukom:paket', args=[self.nomor])


class Soal(models.Model):
    TEKNIS, MANAJERIAL, SOSIAL = 'teknis', 'manajerial', 'sosial_kultural'
    KOMPETENSI = [(TEKNIS, 'Teknis'), (MANAJERIAL, 'Manajerial'), (SOSIAL, 'Sosial Kultural')]

    paket = models.ForeignKey(Paket, on_delete=models.CASCADE, related_name='soal')
    nomor = models.PositiveSmallIntegerField('nomor')
    kompetensi = models.CharField('kompetensi', max_length=16, choices=KOMPETENSI, db_index=True)
    topik = models.CharField('topik', max_length=80,
                             help_text='Teknis: pokok materi. Manajerial: Integritas, Kerjasama, dst. Sosial kultural: Perekat Bangsa.')
    teks = models.TextField('soal')
    opsi = models.JSONField('pilihan', default=list, help_text='[["A", "teks"], ["B", "teks"], ...]')
    nilai = models.JSONField('nilai pilihan', default=dict,
                             help_text='Teknis: {"C": 1} (jawaban benar). Manajerial/sosial kultural: {"A": 5, "B": 3, ...} (1–5).')
    pembahasan = models.TextField('pembahasan')

    class Meta:
        ordering = ['paket', 'nomor']
        constraints = [models.UniqueConstraint(fields=['paket', 'nomor'], name='ukom_soal_unik')]
        verbose_name = 'Soal'
        verbose_name_plural = 'Soal'

    def __str__(self):
        return f'{self.paket.nomor:02d}-{self.nomor:03d} · {self.teks[:60]}'

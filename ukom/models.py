"""Bank soal latihan Uji Kompetensi kenaikan jenjang Jabatan Fungsional di bidang MKG (BMKG).

Satu paket = 100 soal (60 teknis, 25 manajerial, 15 sosial kultural), 120 menit. Soal teknis punya satu jawaban
benar; soal manajerial dan sosial kultural berupa situasi kerja dengan nilai 1–5 untuk tiap pilihan.
Isi awal dimuat dari ukom/data/paket-NN.json lewat `manage.py muat_ukom`, lalu bisa disunting di admin.
Nilai pilihan dan pembahasan tidak pernah dikirim ke halaman ujian: hanya dikembalikan oleh endpoint penilaian.

Peserta boleh mengisi nama dan email (diverifikasi dengan kode) agar riwayat nilainya tersimpan dan ia bisa mengunduh
sertifikat latihan untuk paket yang nilainya memenuhi. Yang disimpan hanya ringkasan nilai, bukan jawaban per soal.
"""
from django.db import models
from django.urls import reverse
from django.utils import timezone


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


class Peserta(models.Model):
    """Peserta yang memverifikasi email. Kode verifikasi disimpan sebagai hash, berlaku singkat."""
    nama = models.CharField('nama lengkap', max_length=120)
    email = models.EmailField('email', unique=True)
    terverifikasi = models.DateTimeField('email terverifikasi', null=True, blank=True)
    dibuat = models.DateTimeField('terdaftar', auto_now_add=True)
    kode_hash = models.CharField(max_length=64, blank=True, editable=False)
    kode_berlaku = models.DateTimeField(null=True, blank=True, editable=False)
    kode_dikirim = models.DateTimeField(null=True, blank=True, editable=False)
    kode_salah = models.PositiveSmallIntegerField(default=0, editable=False)

    class Meta:
        ordering = ['-dibuat']
        verbose_name = 'Peserta'
        verbose_name_plural = 'Peserta'

    def __str__(self):
        return f'{self.nama} <{self.email}>'


class Percobaan(models.Model):
    """Ringkasan nilai satu kali pengerjaan paket oleh peserta terverifikasi."""
    peserta = models.ForeignKey(Peserta, on_delete=models.CASCADE, related_name='percobaan')
    paket = models.ForeignKey(Paket, on_delete=models.CASCADE, related_name='percobaan')
    waktu = models.DateTimeField('waktu selesai', default=timezone.now, db_index=True)
    nilai_teknis = models.DecimalField('teknis', max_digits=5, decimal_places=2)
    nilai_manajerial = models.DecimalField('manajerial', max_digits=5, decimal_places=2)
    nilai_sosial = models.DecimalField('sosial kultural', max_digits=5, decimal_places=2)
    nilai_akhir = models.DecimalField('nilai akhir', max_digits=5, decimal_places=2)
    minimal = models.PositiveSmallIntegerField('nilai minimal')
    lulus = models.BooleanField('memenuhi')
    dijawab = models.PositiveSmallIntegerField('soal dijawab', default=0)

    class Meta:
        ordering = ['-waktu']
        verbose_name = 'Percobaan'
        verbose_name_plural = 'Percobaan'

    def __str__(self):
        return f'{self.peserta.nama} · paket {self.paket.nomor} · {self.nilai_akhir}'


class Sertifikat(models.Model):
    """Sertifikat latihan per peserta per paket, memakai percobaan memenuhi dengan nilai tertinggi."""
    peserta = models.ForeignKey(Peserta, on_delete=models.CASCADE, related_name='sertifikat')
    paket = models.ForeignKey(Paket, on_delete=models.CASCADE, related_name='sertifikat')
    percobaan = models.ForeignKey(Percobaan, on_delete=models.CASCADE, related_name='+')
    nomor = models.CharField('nomor', max_length=24, unique=True, blank=True)
    kode = models.CharField('kode verifikasi', max_length=16, unique=True)
    nama = models.CharField('nama pada sertifikat', max_length=120)
    diterbitkan = models.DateTimeField('diterbitkan', auto_now_add=True)
    diperbarui = models.DateTimeField('diperbarui', auto_now=True)

    class Meta:
        ordering = ['-diterbitkan']
        constraints = [models.UniqueConstraint(fields=['peserta', 'paket'], name='ukom_sertifikat_unik')]
        verbose_name = 'Sertifikat latihan'
        verbose_name_plural = 'Sertifikat latihan'

    def __str__(self):
        return f'{self.nomor} · {self.nama}'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.nomor:
            self.nomor = f'UKOM-{self.diterbitkan:%Y}-{self.pk:05d}'
            super().save(update_fields=['nomor'])

    def get_absolute_url(self):
        return reverse('ukom:cek_sertifikat', args=[self.kode])

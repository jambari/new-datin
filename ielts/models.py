"""Bank soal IELTS Practice (format Academic): ujian lengkap → modul → bagian → kelompok soal → soal.

Isi awal dimuat dari ielts/data/ujian-NN.json lewat `manage.py muat_ielts`; setelah itu bisa disunting di admin.
Kunci jawaban dan alasan tidak pernah dikirim ke halaman ujian: hanya dikembalikan oleh endpoint penilaian.

Riwayat dan sertifikat latihan memakai identitas peserta Latihan Uji Kompetensi (ukom.Peserta, verifikasi email).
Hanya Listening dan Reading (dinilai server) yang disimpan; Writing dan Speaking dinilai sendiri.
"""
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Ujian(models.Model):
    nomor = models.PositiveSmallIntegerField('nomor', unique=True)
    judul = models.CharField('judul', max_length=120)
    tema = models.CharField('tema', max_length=200, blank=True,
                            help_text='Ringkasan topik, tampil di kartu daftar ujian.')
    terbit = models.BooleanField('terbit', default=True, db_index=True)
    diperbarui = models.DateTimeField('diperbarui', auto_now=True)

    class Meta:
        ordering = ['nomor']
        verbose_name = 'Ujian IELTS'
        verbose_name_plural = 'Ujian IELTS'

    def __str__(self):
        return f'{self.nomor:02d}. {self.judul}'

    def get_absolute_url(self):
        return reverse('ielts:ujian', args=[self.nomor])


class Modul(models.Model):
    LISTENING, READING, WRITING, SPEAKING = 'listening', 'reading', 'writing', 'speaking'
    JENIS = [(LISTENING, 'Listening'), (READING, 'Reading'), (WRITING, 'Writing'), (SPEAKING, 'Speaking')]
    DURASI = {LISTENING: 30, READING: 60, WRITING: 60, SPEAKING: 14}

    ujian = models.ForeignKey(Ujian, on_delete=models.CASCADE, related_name='modul')
    jenis = models.CharField('jenis', max_length=10, choices=JENIS)
    durasi = models.PositiveSmallIntegerField('durasi (menit)')

    class Meta:
        ordering = ['ujian', 'id']
        constraints = [models.UniqueConstraint(fields=['ujian', 'jenis'], name='ielts_modul_unik')]
        verbose_name = 'Modul'
        verbose_name_plural = 'Modul'

    def __str__(self):
        return f'{self.ujian} · {self.get_jenis_display()}'

    def get_absolute_url(self):
        return reverse('ielts:modul', args=[self.ujian.nomor, self.jenis])


class Bagian(models.Model):
    """Listening Part 1–4, Reading Passage 1–3, Writing Task 1–2, atau Speaking Part 1–3."""
    modul = models.ForeignKey(Modul, on_delete=models.CASCADE, related_name='bagian')
    nomor = models.PositiveSmallIntegerField('nomor')
    judul = models.CharField('judul', max_length=200, blank=True)
    konteks = models.TextField('konteks / instruksi', blank=True,
                               help_text='Listening: situasi rekaman. Writing/Speaking: perintah tugas.')
    teks = models.TextField('teks', blank=True,
                            help_text='Reading: bacaan (HTML sederhana). Writing/Speaking: jawaban model.')
    naskah = models.JSONField('naskah', default=list, blank=True,
                              help_text='Listening: [[pembicara, kalimat], ...]; ["jeda", detik] untuk jeda.')
    pembicara = models.JSONField('pembicara', default=dict, blank=True,
                                 help_text='Listening: {"kode": {"nama": ..., "suara": ...}}.')
    data = models.JSONField('data tambahan', default=dict, blank=True,
                            help_text='Writing: grafik dan poin penilaian. Speaking: pertanyaan dan jawaban model.')
    audio = models.FileField('audio', upload_to='ielts/audio/', blank=True)
    gambar = models.ImageField('gambar', upload_to='ielts/gambar/', blank=True)

    class Meta:
        ordering = ['modul', 'nomor']
        constraints = [models.UniqueConstraint(fields=['modul', 'nomor'], name='ielts_bagian_unik')]
        verbose_name = 'Bagian'
        verbose_name_plural = 'Bagian'

    def __str__(self):
        nama = {'listening': 'Part', 'reading': 'Passage', 'writing': 'Task', 'speaking': 'Part'}[self.modul.jenis]
        return f'{self.modul} · {nama} {self.nomor}'


class Kelompok(models.Model):
    ISIAN, PILIH_KATA, PG, PG_MULTI, TFNG, YNNG, COCOK = 'isian', 'pilih_kata', 'pg', 'pg_multi', 'tfng', 'ynng', 'cocok'
    TIPE = [
        (ISIAN, 'Isian singkat (form/notes/table/sentence/summary completion)'),
        (PILIH_KATA, 'Isian dari daftar kata (summary completion with options)'),
        (PG, 'Pilihan ganda, satu jawaban'),
        (PG_MULTI, 'Pilihan ganda, beberapa jawaban (choose TWO/THREE)'),
        (TFNG, 'True / False / Not Given'),
        (YNNG, 'Yes / No / Not Given'),
        (COCOK, 'Menjodohkan (matching information/headings/features)'),
    ]

    bagian = models.ForeignKey(Bagian, on_delete=models.CASCADE, related_name='kelompok')
    urutan = models.PositiveSmallIntegerField('urutan', default=1)
    tipe = models.CharField('tipe', max_length=12, choices=TIPE)
    instruksi = models.TextField('instruksi')
    judul = models.CharField('judul', max_length=200, blank=True)
    konten = models.TextField('konten', blank=True,
                              help_text='Untuk isian: teks dengan tempat jawaban {nomor}, mis. "Name: Sarah {1}". '
                                        'Baris "# judul", "- butir", dan "a | b | c" (tabel) didukung.')
    opsi = models.JSONField('opsi bersama', default=list, blank=True,
                            help_text='[["A", "teks"], ...] untuk menjodohkan, pilih kata, dan pilihan ganda beberapa jawaban.')

    class Meta:
        ordering = ['bagian', 'urutan']
        verbose_name = 'Kelompok soal'
        verbose_name_plural = 'Kelompok soal'

    def __str__(self):
        nomor = [s.nomor for s in self.soal.all()]
        rentang = f'{min(nomor)}–{max(nomor)}' if nomor else '-'
        return f'{self.bagian} · Questions {rentang}'


class Soal(models.Model):
    kelompok = models.ForeignKey(Kelompok, on_delete=models.CASCADE, related_name='soal')
    nomor = models.PositiveSmallIntegerField('nomor')
    teks = models.TextField('teks', blank=True)
    opsi = models.JSONField('opsi', default=list, blank=True, help_text='Pilihan ganda: [["A", "teks"], ...].')
    jawaban = models.JSONField('jawaban', default=list,
                               help_text='Daftar jawaban yang diterima, mis. ["23 May", "May 23"] atau ["B"].')
    alasan = models.TextField('alasan', help_text='Penjelasan mengapa jawaban itu benar (tampil setelah ujian).')
    bukti = models.TextField('bukti', blank=True, help_text='Kutipan dari naskah/bacaan yang memuat jawaban.')

    class Meta:
        ordering = ['kelompok', 'nomor']
        verbose_name = 'Soal'
        verbose_name_plural = 'Soal'

    def __str__(self):
        return f'Q{self.nomor} · {self.teks[:60]}'


class Percobaan(models.Model):
    """Ringkasan nilai satu kali mengerjakan modul Listening/Reading (tanpa jawaban per soal)."""
    peserta = models.ForeignKey('ukom.Peserta', on_delete=models.CASCADE, related_name='ielts_percobaan')
    modul = models.ForeignKey(Modul, on_delete=models.CASCADE, related_name='percobaan')
    waktu = models.DateTimeField('waktu', default=timezone.now, db_index=True)
    skor = models.PositiveSmallIntegerField('skor')
    total = models.PositiveSmallIntegerField('jumlah soal')
    band = models.DecimalField('band', max_digits=2, decimal_places=1)

    class Meta:
        ordering = ['-waktu']
        verbose_name = 'Percobaan'
        verbose_name_plural = 'Percobaan'

    def __str__(self):
        return f'{self.peserta} · {self.modul} · band {self.band}'


class Sertifikat(models.Model):
    """Satu per peserta per ujian, terbit setelah Listening dan Reading ujian itu selesai; memakai band terbaik."""
    peserta = models.ForeignKey('ukom.Peserta', on_delete=models.CASCADE, related_name='ielts_sertifikat')
    ujian = models.ForeignKey(Ujian, on_delete=models.CASCADE, related_name='sertifikat')
    listening = models.ForeignKey(Percobaan, on_delete=models.CASCADE, related_name='+')
    reading = models.ForeignKey(Percobaan, on_delete=models.CASCADE, related_name='+')
    nomor = models.CharField('nomor', max_length=24, unique=True, blank=True)
    kode = models.CharField('kode verifikasi', max_length=16, unique=True)
    nama = models.CharField('nama pada sertifikat', max_length=120)
    diterbitkan = models.DateTimeField('diterbitkan', auto_now_add=True)
    diperbarui = models.DateTimeField('diperbarui', auto_now=True)

    class Meta:
        ordering = ['-diterbitkan']
        constraints = [models.UniqueConstraint(fields=['peserta', 'ujian'], name='ielts_sertifikat_unik')]
        verbose_name = 'Sertifikat latihan'
        verbose_name_plural = 'Sertifikat latihan'

    def __str__(self):
        return f'{self.nomor} · {self.nama}'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.nomor:
            self.nomor = f'IELTS-{self.diterbitkan:%Y}-{self.pk:05d}'
            super().save(update_fields=['nomor'])

    def get_absolute_url(self):
        return reverse('ielts:cek_sertifikat', args=[self.kode])

    @property
    def waktu(self):
        return max(self.listening.waktu, self.reading.waktu)

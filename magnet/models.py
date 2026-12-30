# magnet/models.py
from django.db import models
from django.contrib.gis.db import models as gis_models
from repository.models import Gempa
from django import forms
from django.utils import timezone
import math
from decimal import Decimal

class MagneticObservation(models.Model):
    # Main observation details
    observation_date = models.DateField()
    observer = models.CharField(max_length=100)
    session = models.CharField(max_length=50)

    # Titik tetap readings
    cr_awal = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    cl_awal = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    cr_akhir = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    cl_akhir = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)

    # Reading data stored as JSON
    deklinasi_readings = models.JSONField(null=True, blank=True)
    inklinasi_readings = models.JSONField(null=True, blank=True)

    # Calculated results (Meridian)
    meridian_1 = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    meridian_2 = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    
    # Komponen Utama
    declination = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    inclination = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    total_intensity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    
    # Komponen Turunan
    horizontal_intensity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    vertical_intensity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    north_component = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    east_component = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-observation_date', '-session']

    def __str__(self):
        return f"Observation on {self.observation_date} by {self.observer} ({self.session})"

    def _jenis_bacaan(self):
        """'deg' (Bartington), 'circ' (MinGeo, grad), atau None (impor lama / kosong)."""
        if isinstance(self.deklinasi_readings, dict):
            for key, val in self.deklinasi_readings.items():
                if not key.startswith('_'):
                    if not isinstance(val, dict):      # impor lama: {"is_legacy": true}
                        return None
                    return 'deg' if 'deg' in val else 'circ' if 'circ' in val else None
        return None

    @property
    def is_bartington(self):
        return self._jenis_bacaan() == 'deg'

    @property
    def is_mingeo(self):
        return self._jenis_bacaan() == 'circ'

    def save(self, *args, **kwargs):
        """
        Kalkulasi otomatis Reduksi Theodolite & Komponen Magnetik (Standar SOP BMKG).
        """
        # Helper function untuk mengubah dict JSON (deg, min, sec) ke desimal
        def get_dec(data_dict):
            if not data_dict:
                return Decimal('0')

            def safe(val):
                try:
                    return float(str(val).strip())
                except:
                    return 0.0

            if 'deg' in data_dict:
                d = safe(data_dict.get('deg'))
                m = safe(data_dict.get('min'))
                s = safe(data_dict.get('sec'))
                result = d + (m / 60.0) + (s / 3600.0)
                return Decimal(str(result))

            elif 'circ' in data_dict:
                result = safe(data_dict.get('circ')) * 0.9
                return Decimal(str(result))

            return Decimal('0')

        if self.is_bartington and self.deklinasi_readings and self.inklinasi_readings:
            # ==========================================================
            # 1. DEKLINASI (D) - SOP BMKG
            # Berdasarkan SOP, D = Rata-rata (WU, ED, WD, EU) - 180 derajat
            # ==========================================================
            wu = get_dec(self.deklinasi_readings.get('WU'))
            ed = get_dec(self.deklinasi_readings.get('ED'))
            wd = get_dec(self.deklinasi_readings.get('WD'))
            eu = get_dec(self.deklinasi_readings.get('EU'))

            avg_dek = (wu + ed + wd + eu) / Decimal('4')
            d_val = avg_dek - Decimal('180')
            self.declination = Decimal(str(round(d_val, 5)))

            # ==========================================================
            # 2. INKLINASI (I) - SOP BMKG (Hemisfer Selatan = Negatif)
            # ==========================================================
            nu = get_dec(self.inklinasi_readings.get('NU'))
            sd = get_dec(self.inklinasi_readings.get('SD'))
            nd = get_dec(self.inklinasi_readings.get('ND'))
            su = get_dec(self.inklinasi_readings.get('SU'))

            i_nu = Decimal('180') - nu
            i_sd = Decimal('360') - sd
            i_nd = nd - Decimal('180')
            i_su = su

            i_val = -((i_nu + i_sd + i_nd + i_su) / Decimal('4'))
            self.inclination = Decimal(str(round(i_val, 5)))

            # ==========================================================
            # 3. TOTAL INTENSITY (F) RATA-RATA
            # ==========================================================
            f_totals = []
            for reading_key in ['NU', 'SD', 'ND', 'SU']:
                f_val = self.inklinasi_readings.get(reading_key, {}).get('ftotal')
                if f_val:
                    try: f_totals.append(float(f_val))
                    except ValueError: pass
            
            if len(f_totals) == 4:
                f_avg = Decimal(str(sum(f_totals))) / Decimal('4')
                self.total_intensity = Decimal(str(round(f_avg, 2)))

        elif self.is_mingeo:
            # Reduksi bacaan lingkaran MinGeo (grad) — lihat magnet/reduksi.py
            from .reduksi import reduksi_mingeo
            hasil = reduksi_mingeo(self.cr_awal, self.cl_awal, self.cr_akhir, self.cl_akhir,
                                   self.deklinasi_readings, self.inklinasi_readings)
            if hasil:
                self.declination = Decimal(str(hasil['declination']))
                self.inclination = Decimal(str(hasil['inclination']))
                self.total_intensity = Decimal(str(hasil['total_intensity']))

        # ==========================================================
        # 4. HITUNG KOMPONEN TURUNAN (H, Z, X, Y)
        # ==========================================================
        if self.total_intensity and self.declination is not None and self.inclination is not None:
            f = float(self.total_intensity)
            
            d_rad = math.radians(float(self.declination))
            i_rad = math.radians(float(self.inclination))

            h = f * math.cos(i_rad)
            z = f * math.sin(i_rad)
            x = h * math.cos(d_rad)
            y = h * math.sin(d_rad)

            self.horizontal_intensity = round(h, 2)
            self.vertical_intensity = round(z, 2)
            self.north_component = round(x, 2)
            self.east_component = round(y, 2)

        super().save(*args, **kwargs)
    

class Precursor(models.Model):
    """
    Model untuk menyimpan data prekursor atau prediksi gempa bumi.
    """
    # ... (Field lain seperti anomaly_timestamp, predicted_magnitude, dll tetap sama) ...
    anomaly_timestamp = models.DateTimeField(
        verbose_name="Waktu Anomali",
        help_text="Waktu anomali terdeteksi"
    )
    predicted_start_date = models.DateField(
        verbose_name="Tanggal Mulai Prediksi"
    )
    predicted_end_date = models.DateField(
        verbose_name="Tanggal Akhir Prediksi"
    )
    
    predicted_magnitude = models.FloatField(
        verbose_name="Prediksi Magnitudo"
    )
    magnitude_tolerance = models.FloatField(
        default=0.5, 
        verbose_name="Toleransi Magnitudo (+/-)",
        help_text="Contoh: Jika prediksi 6.0 dan toleransi 0.5, maka rentang valid adalah 5.5 - 6.5"
    )
    location_description = models.CharField(
        max_length=255, 
        verbose_name="Deskripsi Lokasi",
        help_text="Deskripsi singkat mengenai area prediksi"
    )
    
    location_polygon = gis_models.PolygonField(
        verbose_name="Area Poligon Prediksi",
        help_text="Area prediksi yang digambar di peta",
        null=True, 
        blank=True
    )

    azimuth = models.FloatField(null=True, blank=True, verbose_name="Azimuth (°)")

    is_validated = models.BooleanField(
        default=False, 
        verbose_name="Terbukti?"
    )
    
    # --- PERUBAHAN DI SINI ---
    # 2. Arahkan ForeignKey ke model Gempa dari aplikasi repository
    validating_earthquake = models.ForeignKey(
        Gempa, # <-- Menggunakan model Gempa
        on_delete=models.SET_NULL, 
        related_name="validated_precursors",
        null=True, 
        blank=True,
        verbose_name="Gempa yang Memvalidasi"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    def __str__(self):
        return f"Prekursor untuk {self.location_description} ({self.predicted_start_date} s/d {self.predicted_end_date})"
    
class MagnetDataAvailability(models.Model):
    """
    Menyimpan persentase availability harian stasiun Magnet.
    """
    station = models.CharField(max_length=20) # Misal: 'JYP_P', 'JYP_V'
    date = models.DateField()
    percentage = models.FloatField(default=0.0)
    # Field 'channel' disimpan untuk kompatibilitas struktur, default REPORT
    channel = models.CharField(max_length=10, default='REPORT') 
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('station', 'date', 'channel')
        verbose_name = "Magnet Availability"
        verbose_name_plural = "Magnet Availabilities"

    def __str__(self):
        return f"{self.station} - {self.date}: {self.percentage}%"


class LEMIStatus(models.Model):
    STATUS_OK            = 'ok'
    STATUS_NOT_RESPONDING = 'not_responding'
    STATUS_NOT_RUNNING   = 'not_running'
    STATUS_CHOICES = [
        (STATUS_OK,            'OK'),
        (STATUS_NOT_RESPONDING, 'Not Responding'),
        (STATUS_NOT_RUNNING,   'Not Running'),
    ]
    status        = models.CharField(max_length=20, choices=STATUS_CHOICES)
    computer_name = models.CharField(max_length=100, blank=True)
    reported_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-reported_at']
        get_latest_by = 'reported_at'

    def __str__(self):
        return f"LEMI {self.status} @ {self.computer_name} ({self.reported_at})"


class InstrumentStatus(models.Model):
    LEMI      = 'lemi'
    PROTON    = 'proton'
    NEXSTORM  = 'nexstorm'
    INSTRUMENT_CHOICES = [
        (LEMI,     'LEMI-018'),
        (PROTON,   'Proton'),
        (NEXSTORM, 'Nexstorm'),
    ]
    STATUS_OK             = 'ok'
    STATUS_NOT_RESPONDING = 'not_responding'
    STATUS_NOT_RUNNING    = 'not_running'
    STATUS_CHOICES = [
        (STATUS_OK,             'OK'),
        (STATUS_NOT_RESPONDING, 'Not Responding'),
        (STATUS_NOT_RUNNING,    'Not Running'),
    ]
    VALID_STATUSES = {STATUS_OK, STATUS_NOT_RESPONDING, STATUS_NOT_RUNNING}

    instrument    = models.CharField(max_length=20, choices=INSTRUMENT_CHOICES)
    status        = models.CharField(max_length=20, choices=STATUS_CHOICES)
    computer_name = models.CharField(max_length=100, blank=True)
    reported_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-reported_at']

    def __str__(self):
        return f"{self.instrument} {self.status} @ {self.computer_name} ({self.reported_at})"


def fmi_indices_upload_to(instance, filename):
    """Deterministic media path: magnet/fmi_indices/YYYY/MM/FMI-<J>-Indices-JYP-YYYYMMDD.png"""
    tanggal = instance.tanggal or timezone.now().date()
    return f"magnet/fmi_indices/{tanggal:%Y/%m}/{filename}"


class FmiIndicesImage(models.Model):
    """Citra indeks magnetbumi harian (K & A) hasil scraping dataweb.bmkg.go.id.

    Satu baris per (jenis, tanggal). Menjalankan ulang job pada hari yang sama
    akan memperbarui baris yang sudah ada, bukan membuat duplikat.
    """

    K = 'K'
    A = 'A'
    JENIS_CHOICES = [
        (K, 'K Indices'),
        (A, 'A Indices'),
    ]

    jenis            = models.CharField(max_length=1, choices=JENIS_CHOICES, verbose_name="Jenis Indeks")
    tanggal          = models.DateField(verbose_name="Tanggal (WIT)")
    image            = models.ImageField(upload_to=fmi_indices_upload_to, verbose_name="Gambar")
    source_url       = models.URLField(max_length=500, blank=True, verbose_name="URL Sumber")
    etag             = models.CharField(max_length=100, blank=True, verbose_name="ETag Sumber")
    source_modified_at = models.DateTimeField(null=True, blank=True, verbose_name="Last-Modified Sumber")
    sha256           = models.CharField(max_length=64, blank=True, verbose_name="SHA-256")
    size_bytes       = models.PositiveIntegerField(default=0, verbose_name="Ukuran (byte)")
    fetched_at       = models.DateTimeField(auto_now_add=True, verbose_name="Waktu Pengambilan")
    updated_at       = models.DateTimeField(auto_now=True, verbose_name="Waktu Pembaruan")
    telegram_sent_at = models.DateTimeField(null=True, blank=True, verbose_name="Terkirim ke Telegram")

    class Meta:
        ordering = ['-tanggal', 'jenis']
        unique_together = ('jenis', 'tanggal')
        verbose_name = "Indeks K & A Magnetbumi"
        verbose_name_plural = "Indeks K & A Magnetbumi"

    def __str__(self):
        return f"FMI {self.jenis} Indices - {self.tanggal}"

    @property
    def jenis_label(self):
        return dict(self.JENIS_CHOICES).get(self.jenis, self.jenis)

    @property
    def filename(self):
        return f"FMI-{self.jenis}-Indices-JYP-{self.tanggal:%Y%m%d}.png"

# Konversi indeks K -> amplitudo ekuivalen a (skala standar) untuk indeks A harian.
K_TO_A = (0, 3, 7, 15, 27, 48, 80, 140, 240, 400)


def a_index_criteria(a_index):
    """Kriteria aktivitas geomagnet harian dari indeks A."""
    if a_index is None:
        return ""
    if a_index < 30:
        return "Tenang"
    if a_index < 50:
        return "Badai Kecil"
    if a_index < 100:
        return "Badai Menengah"
    return "Badai Besar"


class KIndexDaily(models.Model):
    """Indeks K per 3 jam (UTC) Stasiun Jayapura, satu baris per hari.

    Sumber: berkas Excel pengolahan stasiun (grafik_kindeks <tahun>.xlsx) untuk tanggal
    sebelum KINDEX_FMI_START; mulai tanggal itu hasil hitung sendiri metode FMI dari data
    mentah LEMI JYP (magnet.kindex_fmi, sumber "lokal"), atau citra FMI K-Indices BMKG
    (fetch_fmi_indices) untuk hari yang belum punya data mentah. k_values berisi 8 nilai;
    slot tanpa data = None.
    """

    SUMBER_EXCEL = 'excel'
    SUMBER_FMI = 'fmi'
    SUMBER_LOKAL = 'lokal'
    MIN_BLOCKS_FOR_CRITERIA = 6
    SUMBER_CHOICES = [
        (SUMBER_EXCEL, 'Excel pengolahan stasiun'),
        (SUMBER_FMI, 'Citra FMI K-Indices BMKG'),
        (SUMBER_LOKAL, 'Hitung lokal FMI dari data LEMI JYP'),
    ]

    tanggal = models.DateField(unique=True, verbose_name="Tanggal (UTC)")
    k_values = models.JSONField(default=list, blank=True, verbose_name="Indeks K per 3 jam (8 nilai)")
    k_coverage = models.JSONField(default=list, blank=True, verbose_name="Kelengkapan data per blok (%)")
    a_index = models.FloatField(null=True, blank=True, verbose_name="Indeks A (dihitung dari K)")
    a_index_source = models.FloatField(null=True, blank=True, verbose_name="Indeks A di berkas sumber")
    keterangan = models.CharField(max_length=100, blank=True, verbose_name="Keterangan")
    sumber = models.CharField(max_length=10, choices=SUMBER_CHOICES, default=SUMBER_EXCEL, verbose_name="Sumber")
    source_file = models.CharField(max_length=255, blank=True, verbose_name="Berkas sumber")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['tanggal']
        verbose_name = "Indeks K Harian"
        verbose_name_plural = "Indeks K Harian"

    def __str__(self):
        return f"K {self.tanggal}: {self.k_values or self.keterangan}"

    @property
    def valid_k(self):
        return [k for k in (self.k_values or []) if k is not None]

    @property
    def has_data(self):
        return bool(self.valid_k)

    @property
    def is_complete(self):
        return len(self.k_values or []) == 8 and len(self.valid_k) == 8

    @property
    def k_max(self):
        return max(self.valid_k) if self.has_data else None

    @property
    def criteria(self):
        return a_index_criteria(self.a_index)

    @property
    def criteria_label(self):
        """Kriteria untuk tampilan: hari dengan terlalu sedikit blok tidak diberi vonis."""
        if self.has_data and len(self.valid_k) < self.MIN_BLOCKS_FOR_CRITERIA:
            return "Data kurang"
        return self.criteria

    @property
    def partial_blocks(self):
        """Blok yang punya nilai K tapi datanya kurang: K bisa terlalu rendah/tinggi."""
        return [i for i, (k, c) in enumerate(zip(self.k_values or [], self.k_coverage or []))
                if k is not None and c < 90]

    def save(self, *args, **kwargs):
        valid = self.valid_k
        # Seperti berkas Excel stasiun: rata-rata dari slot yang tersedia.
        self.a_index = sum(K_TO_A[int(k)] for k in valid) / len(valid) if valid else None
        super().save(*args, **kwargs)

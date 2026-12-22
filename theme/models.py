from django.db import models
from django.contrib.auth.models import User


class ActivityLog(models.Model):
    LOGIN  = 'LOGIN'
    LOGOUT = 'LOGOUT'
    ACTION = 'ACTION'
    ACTION_CHOICES = [
        (LOGIN,  'Login'),
        (LOGOUT, 'Logout'),
        (ACTION, 'Action'),
    ]

    user        = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='activity_logs')
    username    = models.CharField(max_length=150)          # kept even after user deletion
    action      = models.CharField(max_length=10, choices=ACTION_CHOICES, db_index=True)
    path        = models.CharField(max_length=500, blank=True)
    description = models.CharField(max_length=500, blank=True)
    ip_address  = models.GenericIPAddressField(null=True, blank=True)
    timestamp   = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'Activity Log'
        verbose_name_plural = 'Activity Logs'

    def __str__(self):
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.username} — {self.get_action_display()} {self.description}"


class GempaCsvUnduhan(models.Model):
    """Catatan unduhan Export CSV di halaman publik /gempa/: siapa (email), data apa (rentang + filter), kapan.

    Email diminta lewat pop-up sebelum unduhan; tidak diverifikasi. Dipakai untuk statistik pengguna data.
    """
    email = models.EmailField('email')
    tanggal_mulai = models.DateField('tanggal mulai')
    tanggal_akhir = models.DateField('tanggal akhir')
    filter = models.CharField('filter dan urutan', max_length=300, blank=True)
    ip_address = models.GenericIPAddressField('alamat IP', null=True, blank=True)
    waktu = models.DateTimeField('waktu', auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-waktu']
        verbose_name = 'Unduhan CSV gempa'
        verbose_name_plural = 'Unduhan CSV gempa'

    def __str__(self):
        return f'{self.email} · {self.tanggal_mulai}–{self.tanggal_akhir}'


class KunjunganHarian(models.Model):
    """Jumlah pengunjung unik per hari (WIT) per negara, untuk panel Pengunjung di beranda.

    Hanya agregat: tidak ada IP atau identitas yang disimpan. Keunikan harian ditentukan di
    middleware lewat hash bergaram di cache (kedaluwarsa setelah sehari). Negara dari header
    CF-IPCountry Cloudflare; 'XX' bila tidak diketahui."""
    tanggal = models.DateField(db_index=True)
    negara  = models.CharField(max_length=2)
    jumlah  = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['tanggal', 'negara'], name='kunjungan_harian_unik')]
        verbose_name = 'Kunjungan harian'
        verbose_name_plural = 'Kunjungan harian'

    def __str__(self):
        return f'{self.tanggal} {self.negara}: {self.jumlah}'

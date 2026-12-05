from django.contrib import admin
from django.utils.html import format_html

from .models import Paket, Percobaan, Peserta, Sertifikat, Soal


class SoalInline(admin.StackedInline):
    model = Soal
    extra = 0
    fields = (('nomor', 'kompetensi', 'topik'), 'teks', 'opsi', 'nilai', 'pembahasan')
    show_change_link = True


@admin.register(Paket)
class PaketAdmin(admin.ModelAdmin):
    list_display = ('nomor', 'judul', 'jabatan', 'jenjang', 'terbit', 'diperbarui', 'lihat')
    list_editable = ('terbit',)
    list_filter = ('jabatan', 'jenjang', 'terbit')
    search_fields = ('judul', 'tema')
    inlines = [SoalInline]

    @admin.display(description='halaman')
    def lihat(self, obj):
        return format_html('<a href="{}" target="_blank">buka ↗</a>', obj.get_absolute_url())


@admin.register(Soal)
class SoalAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'kompetensi', 'topik', 'paket')
    list_filter = ('kompetensi', 'paket__jabatan', 'paket')
    search_fields = ('teks', 'pembahasan', 'topik')
    list_select_related = ('paket',)


class PercobaanInline(admin.TabularInline):
    model = Percobaan
    extra = 0
    can_delete = False
    fields = ('paket', 'waktu', 'nilai_teknis', 'nilai_manajerial', 'nilai_sosial', 'nilai_akhir', 'lulus', 'dijawab')
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Peserta)
class PesertaAdmin(admin.ModelAdmin):
    list_display = ('nama', 'email', 'terverifikasi', 'dibuat')
    list_filter = (('terverifikasi', admin.EmptyFieldListFilter),)
    search_fields = ('nama', 'email')
    readonly_fields = ('terverifikasi', 'dibuat')
    inlines = [PercobaanInline]


@admin.register(Percobaan)
class PercobaanAdmin(admin.ModelAdmin):
    list_display = ('peserta', 'paket', 'waktu', 'nilai_akhir', 'lulus')
    list_filter = ('lulus', 'paket__jabatan', 'paket')
    search_fields = ('peserta__nama', 'peserta__email')
    list_select_related = ('peserta', 'paket')
    date_hierarchy = 'waktu'

    def has_add_permission(self, request):
        return False


@admin.register(Sertifikat)
class SertifikatAdmin(admin.ModelAdmin):
    list_display = ('nomor', 'nama', 'paket', 'nilai', 'diterbitkan', 'cek')
    search_fields = ('nomor', 'nama', 'peserta__email')
    list_select_related = ('paket', 'percobaan')
    readonly_fields = ('nomor', 'kode', 'peserta', 'paket', 'percobaan', 'diterbitkan', 'diperbarui')

    def has_add_permission(self, request):
        return False

    @admin.display(description='nilai')
    def nilai(self, obj):
        return obj.percobaan.nilai_akhir

    @admin.display(description='verifikasi')
    def cek(self, obj):
        return format_html('<a href="{}" target="_blank">buka ↗</a>', obj.get_absolute_url())

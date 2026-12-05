from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import Bagian, Kelompok, Modul, Percobaan, Sertifikat, Soal, Ujian


class ModulInline(admin.TabularInline):
    model = Modul
    extra = 0
    fields = ('jenis', 'durasi')
    show_change_link = True


@admin.register(Ujian)
class UjianAdmin(admin.ModelAdmin):
    list_display = ('nomor', 'judul', 'tema', 'terbit', 'diperbarui', 'lihat')
    list_editable = ('terbit',)
    list_filter = ('terbit',)
    search_fields = ('judul', 'tema')
    inlines = [ModulInline]

    @admin.display(description='halaman')
    def lihat(self, obj):
        return format_html('<a href="{}" target="_blank">buka ↗</a>', obj.get_absolute_url())


class BagianInline(admin.StackedInline):
    model = Bagian
    extra = 0
    fields = ('nomor', 'judul')
    show_change_link = True


@admin.register(Modul)
class ModulAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'jenis', 'durasi')
    list_filter = ('jenis',)
    inlines = [BagianInline]

    def has_module_permission(self, request):
        return False        # dibuka lewat Ujian, tidak perlu tampil di daftar aplikasi


class KelompokInline(admin.StackedInline):
    model = Kelompok
    extra = 0
    fields = ('urutan', 'tipe', 'instruksi', 'judul')
    show_change_link = True


@admin.register(Bagian)
class BagianAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'judul', 'ada_audio')
    list_filter = ('modul__jenis', 'modul__ujian')
    search_fields = ('judul', 'konteks', 'teks')
    inlines = [KelompokInline]

    @admin.display(boolean=True, description='audio')
    def ada_audio(self, obj):
        return bool(obj.audio) if obj.modul.jenis == 'listening' else None


class SoalInline(admin.StackedInline):
    model = Soal
    extra = 0
    fields = (('nomor', 'jawaban'), 'teks', 'opsi', 'alasan', 'bukti')


@admin.register(Kelompok)
class KelompokAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'tipe')
    list_filter = ('tipe', 'bagian__modul__jenis')
    inlines = [SoalInline]


@admin.register(Soal)
class SoalAdmin(admin.ModelAdmin):
    list_display = ('nomor', 'teks', 'jawaban', 'ujian', 'buka_kelompok')
    list_filter = ('kelompok__bagian__modul__jenis', 'kelompok__bagian__modul__ujian')
    search_fields = ('teks', 'alasan', 'bukti')
    list_select_related = ('kelompok__bagian__modul__ujian',)

    @admin.display(description='ujian')
    def ujian(self, obj):
        m = obj.kelompok.bagian.modul
        return f'{m.ujian.nomor:02d} · {m.get_jenis_display()}'

    @admin.display(description='kelompok')
    def buka_kelompok(self, obj):
        return format_html('<a href="{}">sunting kelompok</a>',
                           reverse('admin:ielts_kelompok_change', args=[obj.kelompok_id]))


@admin.register(Percobaan)
class PercobaanAdmin(admin.ModelAdmin):
    list_display = ('peserta', 'modul', 'waktu', 'skor', 'total', 'band')
    list_filter = ('modul__jenis', 'modul__ujian')
    search_fields = ('peserta__nama', 'peserta__email')
    list_select_related = ('peserta', 'modul__ujian')
    date_hierarchy = 'waktu'

    def has_add_permission(self, request):
        return False


@admin.register(Sertifikat)
class SertifikatAdmin(admin.ModelAdmin):
    list_display = ('nomor', 'nama', 'ujian', 'band_l', 'band_r', 'diterbitkan', 'cek')
    search_fields = ('nomor', 'nama', 'peserta__email')
    list_select_related = ('ujian', 'listening', 'reading')
    readonly_fields = ('nomor', 'kode', 'peserta', 'ujian', 'listening', 'reading', 'diterbitkan', 'diperbarui')

    def has_add_permission(self, request):
        return False

    @admin.display(description='listening')
    def band_l(self, obj):
        return obj.listening.band

    @admin.display(description='reading')
    def band_r(self, obj):
        return obj.reading.band

    @admin.display(description='verifikasi')
    def cek(self, obj):
        return format_html('<a href="{}" target="_blank">buka ↗</a>', obj.get_absolute_url())

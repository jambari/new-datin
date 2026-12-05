from django.contrib import admin
from django.utils.html import format_html

from .models import Paket, Soal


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

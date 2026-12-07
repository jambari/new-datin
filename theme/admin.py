from django.contrib import admin
from .models import ActivityLog, GempaCsvUnduhan


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display  = ('timestamp', 'username', 'action', 'description', 'path', 'ip_address')
    list_filter   = ('action', 'timestamp')
    search_fields = ('username', 'description', 'path', 'ip_address')
    readonly_fields = ('user', 'username', 'action', 'path', 'description', 'ip_address', 'timestamp')
    ordering      = ('-timestamp',)
    date_hierarchy = 'timestamp'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(GempaCsvUnduhan)
class GempaCsvUnduhanAdmin(admin.ModelAdmin):
    list_display = ('waktu', 'email', 'tanggal_mulai', 'tanggal_akhir', 'filter', 'ip_address')
    search_fields = ('email',)
    date_hierarchy = 'waktu'
    readonly_fields = ('email', 'tanggal_mulai', 'tanggal_akhir', 'filter', 'ip_address', 'waktu')

    def has_add_permission(self, request):
        return False

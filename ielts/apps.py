from django.apps import AppConfig


class IeltsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'ielts'
    verbose_name = 'IELTS Practice'

    def ready(self):
        from . import peserta  # noqa: F401  (penerima sinyal peserta_terverifikasi)

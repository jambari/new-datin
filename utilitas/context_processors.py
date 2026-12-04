"""Daftar Utilitas per grup untuk menu publik (header, panel beranda), dibangun dari jobs.TOOLS/INTERAKTIF.

Lazy: hanya dihitung bila template benar-benar memakai `menu_utilitas`.
"""
from django.utils.functional import SimpleLazyObject


def _menu():
    from .views import grup_alat
    return [(nama, daftar) for nama, daftar in grup_alat() if daftar]


def menu(request):
    return {"menu_utilitas": SimpleLazyObject(_menu)}

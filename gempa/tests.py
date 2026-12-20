"""Tests for the ported gempa catalog app (.188 -> .189).

Focus areas:
* the dedicated /gempa-admin/ site works WITHOUT OTP, while the existing
  /admin/ site (OTP) is untouched and does not gain the catalog models;
* the admin index shows only the gempa catalog;
* the notify endpoint and the GeoJSON API behave;
* the group-based post-login redirect.
"""
import datetime
import json
import os

from django.contrib import admin as django_admin
from django.contrib.auth.models import Group, User
import pathlib
import re
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .apps import (ensure_operator_groups, OPERATOR_GROUPS,
                  LEGACY_GROUP_NAME)
from .sites import gempa_admin_site
from .models import (Gempa, Balaigempa, Gempasorong, Gempanabire,
                     Satudatagempa, Gempanganjuk, Significant, City,
                     FocalMechanism)

CATALOG_MODELS = [Gempa, Balaigempa, Gempasorong, Gempanabire,
                  Satudatagempa, Gempanganjuk, Significant, City, FocalMechanism]

#: Grup operator yang dipakai di test (Angkasa punya akses ke Gempa JAY).
ANGKASA_GROUP = 'Operator Angkasa'


def make_event(model, **kwargs):
    """Create one catalog row with the minimum required fields."""
    defaults = dict(
        event_id=f'ev-{model.__name__.lower()}',
        tanggal=datetime.date(2026, 10, 1),
        origin='10:00:00',
        lintang='-2.50',
        bujur='140.70',
        magnitudo='4.5',
        depth=10,
        ket='uji',
    )
    defaults.update(kwargs)
    return model.objects.create(**defaults)


class GempaAdminSiteTest(TestCase):
    """Admin katalog terpisah, tanpa OTP; /admin/ yang lama tidak berubah."""

    def setUp(self):
        self.staff = User.objects.create_user('operator', password='pass12345',
                                             is_staff=True)
        self.staff.groups.add(Group.objects.get(name=ANGKASA_GROUP))

    def test_login_page_renders_without_otp(self):
        resp = self.client.get('/gempa-admin/login/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id_username')
        # tidak ada langkah OTP apa pun
        self.assertNotContains(resp, 'otp_token')

    def test_anonymous_is_redirected_to_login(self):
        resp = self.client.get('/gempa-admin/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/gempa-admin/login/', resp['Location'])

    def test_staff_can_open_index_and_changelist(self):
        self.client.force_login(self.staff)

        resp = self.client.get('/gempa-admin/')
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get('/gempa-admin/gempa/gempa/')
        self.assertEqual(resp.status_code, 200)

    def test_index_lists_only_the_catalog(self):
        """Halaman admin ini hanya menampilkan katalog gempa."""
        self.client.force_login(self.staff)
        resp = self.client.get('/gempa-admin/')
        # app lain di project ini tidak boleh muncul di sini
        for absent in ['Logbook', 'Repository', 'Jadwal', 'Perjadin', 'Tiket']:
            self.assertNotContains(resp, absent)
        # katalognya sendiri muncul
        self.assertContains(resp, 'Gempa JAY')

    def test_index_is_scoped_to_the_operators_own_office(self):
        """Angkasa hanya melihat katalog yang jadi haknya, bukan kantor lain."""
        self.client.force_login(self.staff)          # anggota Operator Angkasa
        body = self.client.get('/gempa-admin/').content.decode()

        for visible in ['Gempa JAY', 'Gempa PGR V (Balai)', 'Gempa Signifikan',
                        'Kota', 'Satu Data Gempa']:
            self.assertIn(visible, body)

        for hidden in ['Gempa Sorong (SWI)', 'Gempa Nabire (NBPI)',
                       'Gempa Nganjuk (NGJ)', 'Focal Mechanism']:
            self.assertNotIn(hidden, body, f'{hidden} tidak boleh terlihat oleh Angkasa')

    def test_all_office_models_are_registered_on_the_gempa_site(self):
        """Semua 9 model terdaftar di site katalog (terlepas dari izin user)."""
        registered = set(gempa_admin_site._registry.keys())
        for model in CATALOG_MODELS:
            self.assertIn(model, registered)

    def test_catalog_models_are_not_registered_on_the_otp_admin(self):
        """Regresi: /admin/ (OTP) tidak boleh ikut kebagian model katalog."""
        registered = set(django_admin.site._registry.keys())
        for model in CATALOG_MODELS:
            self.assertNotIn(model, registered,
                             f'{model.__name__} muncul di admin.site (OTP)')

    def test_non_staff_user_is_refused(self):
        plain = User.objects.create_user('plain', password='pass12345')
        self.client.force_login(plain)
        resp = self.client.get('/gempa-admin/')
        self.assertEqual(resp.status_code, 302)   # dialihkan ke login admin


class CatalogTablesTest(TestCase):
    """Tabel harus terpisah dari milik app repository (dulu sama-sama 'gempas')."""

    def test_table_names_are_namespaced(self):
        for model in CATALOG_MODELS:
            self.assertTrue(model._meta.db_table.startswith('katalog_'),
                            f'{model.__name__} memakai tabel {model._meta.db_table}')

    def test_gempa_table_does_not_collide_with_repository(self):
        from repository.models import Gempa as RepositoryGempa
        self.assertNotEqual(Gempa._meta.db_table, RepositoryGempa._meta.db_table)


class OperatorGroupTest(TestCase):
    """Satu grup per kantor, izinnya sama dengan akun per-user di .188."""

    EXPECTED = {
        'Operator Angkasa': 17,
        'Operator PGR V':   16,
        'Operator Nabire':   8,
        'Operator Sorong':   8,
    }

    def test_all_office_groups_exist_with_expected_permissions(self):
        for name, count in self.EXPECTED.items():
            with self.subTest(group=name):
                group = Group.objects.get(name=name)
                self.assertEqual(group.permissions.count(), count)

    def test_every_group_only_holds_catalog_permissions(self):
        for name in self.EXPECTED:
            group = Group.objects.get(name=name)
            apps = {p.content_type.app_label for p in group.permissions.all()}
            self.assertEqual(apps, {'gempa'}, name)

    def test_legacy_single_group_is_gone(self):
        self.assertFalse(Group.objects.filter(name=LEGACY_GROUP_NAME).exists())

    def test_nabire_cannot_touch_the_jayapura_catalog(self):
        """Inti pemisahan kantor: Nabire hanya boleh mengubah tabelnya sendiri."""
        nabire = Group.objects.get(name='Operator Nabire')
        codenames = set(nabire.permissions.values_list('codename', flat=True))
        self.assertIn('change_gempanabire', codenames)
        self.assertIn('view_gempanabire', codenames)
        self.assertNotIn('view_gempa', codenames)
        self.assertNotIn('change_gempa', codenames)
        self.assertNotIn('delete_gempasorong', codenames)

    def test_sorong_scoped_to_its_own_catalog(self):
        sorong = Group.objects.get(name='Operator Sorong')
        codenames = set(sorong.permissions.values_list('codename', flat=True))
        self.assertIn('change_gempasorong', codenames)
        self.assertNotIn('change_gempanabire', codenames)
        self.assertNotIn('change_gempa', codenames)

    def test_angkasa_sees_balaigempa_but_only_view(self):
        angkasa = Group.objects.get(name='Operator Angkasa')
        codenames = set(angkasa.permissions.values_list('codename', flat=True))
        self.assertIn('view_balaigempa', codenames)
        self.assertNotIn('change_balaigempa', codenames)

    def test_sync_is_idempotent(self):
        before = {n: Group.objects.get(name=n).permissions.count()
                  for n in self.EXPECTED}
        ensure_operator_groups(sender=None)
        after = {n: Group.objects.get(name=n).permissions.count()
                 for n in self.EXPECTED}
        self.assertEqual(before, after)

    def test_declared_codenames_all_exist(self):
        """Kalau nama izin berubah, tes ini memberi tahu lebih awal."""
        from django.contrib.auth.models import Permission
        available = set(Permission.objects
                        .filter(content_type__app_label='gempa')
                        .values_list('codename', flat=True))
        for name, spec in OPERATOR_GROUPS.items():
            with self.subTest(group=name):
                self.assertEqual(set(spec['permissions']) - available, set())


class NotifyEndpointTest(TestCase):
    def test_unknown_model_returns_400(self):
        resp = self.client.get('/gempa-notify/latest/', {'model': 'tidak-ada'})
        self.assertEqual(resp.status_code, 400)

    def test_returns_latest_event_for_model(self):
        make_event(Gempa, event_id='ev-notify', magnitudo='5.2')
        resp = self.client.get('/gempa-notify/latest/', {'model': 'gempa'})
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.content)
        self.assertEqual(data['mag'], '5.2')
        self.assertEqual(data['ket'], 'uji')
        self.assertTrue(data['template_url'].startswith('/gempa-admin/'))

    def test_empty_model_returns_null_id(self):
        resp = self.client.get('/gempa-notify/latest/', {'model': 'gempa'})
        self.assertEqual(json.loads(resp.content), {'id': None})


class EarthquakesAPITest(TestCase):
    def test_returns_geojson_feature_collection(self):
        make_event(Balaigempa, event_id='ev-api', bujur='140.70', lintang='-2.50')
        resp = self.client.get('/api/earthquakes')
        self.assertEqual(resp.status_code, 200)
        payload = json.loads(resp.content)
        self.assertEqual(payload['type'], 'FeatureCollection')
        self.assertEqual(len(payload['features']), 1)
        feature = payload['features'][0]
        self.assertEqual(feature['properties']['id'], 'ev-api')
        self.assertEqual(feature['geometry']['coordinates'], [140.70, -2.50])
        self.assertEqual(feature['properties']['time'], '2026-10-01T10:00:00Z')

    def test_rows_without_event_id_are_skipped(self):
        make_event(Balaigempa, event_id=None)
        resp = self.client.get('/api/earthquakes')
        self.assertEqual(json.loads(resp.content)['features'], [])


class PostLoginRedirectTest(TestCase):
    """Setelah login, operator mendarat di katalog kantornya sendiri."""

    LANDINGS = {
        ANGKASA_GROUP:     '/gempa-admin/gempa/gempa/',
        'Operator PGR V':  '/gempa-admin/gempa/balaigempa/',
        'Operator Nabire': '/gempa-admin/gempa/gempanabire/',
        'Operator Sorong': '/gempa-admin/gempa/gempasorong/',
    }

    def test_each_office_lands_on_its_own_catalog(self):
        for group_name, expected in self.LANDINGS.items():
            with self.subTest(group=group_name):
                username = 'op-' + group_name.split()[-1].lower()
                user = User.objects.create_user(username, password='pass12345',
                                                is_staff=True)
                user.groups.add(Group.objects.get(name=group_name))
                self.client.force_login(user)

                resp = self.client.get(reverse('post_login'))
                self.assertEqual(resp.status_code, 302)
                self.assertEqual(resp['Location'], expected)
                # halaman tujuan memang boleh dibuka user itu
                self.assertEqual(self.client.get(expected).status_code, 200)
                self.client.logout()

    def test_angkasa_example_from_the_request(self):
        """Contoh yang diminta: angkasa -> /gempa-admin/gempa/gempa/."""
        user = User.objects.create_user('angkasa_op', password='pass12345',
                                        is_staff=True, email='angkasa@bmkg.go.id')
        user.groups.add(Group.objects.get(name=ANGKASA_GROUP))
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('post_login'))['Location'],
                         '/gempa-admin/gempa/gempa/')

    def test_other_users_keep_the_old_destination(self):
        user = User.objects.create_user('biasa', password='pass12345')
        self.client.force_login(user)

        resp = self.client.get(reverse('post_login'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], '/dashboard/')

    def test_superuser_is_not_hijacked(self):
        """Superuser tidak dipaksa ke admin katalog meski jadi anggotanya."""
        user = User.objects.create_superuser('root', password='pass12345')
        user.groups.add(Group.objects.get(name=ANGKASA_GROUP))
        self.client.force_login(user)

        resp = self.client.get(reverse('post_login'))
        self.assertEqual(resp['Location'], '/dashboard/')

    def test_every_office_declares_a_reversible_landing(self):
        from django.urls import reverse as rev
        for name, spec in OPERATOR_GROUPS.items():
            with self.subTest(group=name):
                self.assertIn('landing', spec)
                self.assertTrue(rev(spec['landing']).startswith('/gempa-admin/'))


class AccountsLoginRedirectTest(TestCase):
    """End-to-end lewat /accounts/login/ — halaman yang benar-benar dipakai user."""

    def test_operator_logging_in_by_email_lands_on_its_catalog(self):
        user = User.objects.create_user('angkasa', password='rahasiaku123',
                                        is_staff=True, email='angkasa@bmkg.go.id')
        user.groups.add(Group.objects.get(name=ANGKASA_GROUP))

        resp = self.client.post('/accounts/login/',
                                {'username': 'angkasa@bmkg.go.id',
                                 'password': 'rahasiaku123'},
                                follow=True)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.redirect_chain[-1][0], '/gempa-admin/gempa/gempa/')
        self.assertContains(resp, 'Gempa JAY')

    def test_nabire_operator_lands_on_the_nabire_catalog(self):
        user = User.objects.create_user('nabire', password='rahasiaku123',
                                        is_staff=True, email='nabire@bmkg.go.id')
        user.groups.add(Group.objects.get(name='Operator Nabire'))

        resp = self.client.post('/accounts/login/',
                                {'username': 'nabire@bmkg.go.id',
                                 'password': 'rahasiaku123'},
                                follow=True)
        self.assertEqual(resp.redirect_chain[-1][0], '/gempa-admin/gempa/gempanabire/')

    def test_explicit_next_url_is_respected(self):
        """Kalau ada ?next=, hormati itu — bukan halaman katalog."""
        user = User.objects.create_user('sorong_op', password='rahasiaku123',
                                        is_staff=True, email='sorong@bmkg.go.id')
        user.groups.add(Group.objects.get(name='Operator Sorong'))

        resp = self.client.post('/accounts/login/?next=/logbook/', {
            'username': 'sorong@bmkg.go.id',
            'password': 'rahasiaku123',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], '/logbook/')

    def test_ordinary_user_still_goes_to_dashboard(self):
        User.objects.create_user('pegawai', password='rahasiaku123',
                                 email='pegawai@bmkg.go.id')
        resp = self.client.post('/accounts/login/', {
            'username': 'pegawai@bmkg.go.id',
            'password': 'rahasiaku123',
        }, follow=True)
        # dilewatkan dispatcher, tapi berakhir tetap di dashboard
        self.assertEqual(resp.redirect_chain[-1][0], '/dashboard/')
        self.assertNotIn('/gempa-admin/', str(resp.redirect_chain))
        self.assertEqual(resp.status_code, 200)


class AdminSubPageTest(TestCase):
    """Halaman custom di dalam admin (press / template / SMS / info)."""

    def setUp(self):
        self.staff = User.objects.create_user('subop', password='pass12345',
                                             is_staff=True)
        self.staff.groups.add(Group.objects.get(name=ANGKASA_GROUP))
        self.client.force_login(self.staff)
        self.gempa = make_event(Gempa, event_id='ev-sub')
        self.balai = make_event(Balaigempa, event_id='ev-balai')
        self.sorong = make_event(Gempasorong, event_id='ev-sorong')
        self.nabire = make_event(Gempanabire, event_id='ev-nabire')
        self.sig = Significant.objects.create(
            event_id='ev-sig', tanggal='2026-10-01', jam='10:00:00',
            lintang='-2.50', bujur='140.70', magnitudo='4.5', depth=10,
            lokasi='uji', dirasakan='-')

    def _url(self, model, pk, action):
        return f'/gempa-admin/gempa/{model._meta.model_name}/{pk}/{action}/'

    def test_read_only_sub_pages_render(self):
        pages = [
            (Gempa, self.gempa.pk, 'press'),
            (Gempa, self.gempa.pk, 'template-balai'),
            (Balaigempa, self.balai.pk, 'sms'),
            (Balaigempa, self.balai.pk, 'press'),
            (Gempasorong, self.sorong.pk, 'info'),
            (Gempanabire, self.nabire.pk, 'info'),
            (Significant, self.sig.pk, 'template'),
        ]
        for model, pk, action in pages:
            with self.subTest(action=action, model=model.__name__):
                resp = self.client.get(self._url(model, pk, action))
                self.assertEqual(resp.status_code, 200)

    def test_inject_is_refused_for_other_users(self):
        """inject_view hanya untuk user 'angkasa' (perilaku .188)."""
        for model, pk in [(Balaigempa, self.balai.pk), (Gempasorong, self.sorong.pk)]:
            with self.subTest(model=model.__name__):
                resp = self.client.get(self._url(model, pk, 'inject'))
                self.assertEqual(resp.status_code, 302)
        # dan tidak ada baris baru yang tersalin ke tabel JAY
        self.assertEqual(Gempa.objects.count(), 1)

    def test_kirim_sdg_copies_row_into_satu_data(self):
        before = Satudatagempa.objects.count()
        resp = self.client.get(self._url(Gempa, self.gempa.pk, 'kirim-sdg'))
        self.assertEqual(resp.status_code, 302)          # redirect ke changelist
        self.assertEqual(Satudatagempa.objects.count(), before + 1)
        created = Satudatagempa.objects.latest('id')
        self.assertEqual(created.sumber, 'BMKG-JAY')


class ImportOperatorsCommandTest(TestCase):
    """Akun operator dari .188: hash password dipakai apa adanya, grup per kantor."""

    def _fixture(self, accounts):
        import json
        import tempfile
        fd, path = tempfile.mkstemp(suffix='.json')
        with open(fd, 'w') as fh:
            json.dump(accounts, fh)
        self.addCleanup(os.unlink, path)
        return path

    def _account(self, username, password='rahasia123', **extra):
        from django.contrib.auth.hashers import make_password
        data = {
            'username': username,
            'password': make_password(password),   # hash asli dari .188
            'email': f'{username}@bmkg.go.id',
            'first_name': username.capitalize(),
            'last_name': '',
            'is_active': True,
            'is_staff': True,
            'is_superuser': False,
            'date_joined': '2024-05-09T01:10:00+00:00',
            'last_login': None,
            'permissions': [],
        }
        data.update(extra)
        return data

    def test_imported_operator_keeps_its_password(self):
        """Bukti utama: operator bisa login pakai password .188-nya."""
        path = self._fixture([self._account('nabire')])
        call_command('import_operators', path, verbosity=0)

        user = User.objects.get(username='nabire')
        self.assertTrue(user.check_password('rahasia123'))
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)
        self.assertEqual(user.email, 'nabire@bmkg.go.id')
        self.assertEqual(list(user.groups.values_list('name', flat=True)),
                         ['Operator Nabire'])

    def test_superuser_flag_is_never_imported(self):
        path = self._fixture([self._account('sorong', is_superuser=True)])
        call_command('import_operators', path, verbosity=0)
        self.assertFalse(User.objects.get(username='sorong').is_superuser)

    def test_angkasa_collision_frees_the_username_without_deleting_history(self):
        old = User.objects.create_user('angkasa', password='lama-sekali')
        old_pk = old.pk

        path = self._fixture([self._account('angkasa')])
        call_command('import_operators', path, verbosity=0)

        # akun lama TIDAK dihapus, hanya diparkir
        parked = User.objects.get(pk=old_pk)
        self.assertEqual(parked.username, 'angkasa_lama')
        self.assertFalse(parked.is_active)

        # username kini milik akun .188, dengan password .188
        new = User.objects.get(username='angkasa')
        self.assertNotEqual(new.pk, old_pk)
        self.assertTrue(new.check_password('rahasia123'))
        self.assertEqual(list(new.groups.values_list('name', flat=True)),
                         ['Operator Angkasa'])

    def test_reimport_is_idempotent(self):
        path = self._fixture([self._account('pgr5')])
        call_command('import_operators', path, verbosity=0)
        first_pk = User.objects.get(username='pgr5').pk
        call_command('import_operators', path, verbosity=0)
        user = User.objects.get(username='pgr5')
        self.assertEqual(user.pk, first_pk)          # diperbarui, bukan diduplikasi
        self.assertEqual(User.objects.filter(username='pgr5').count(), 1)

    def test_dry_run_changes_nothing(self):
        path = self._fixture([self._account('nabire')])
        call_command('import_operators', path, '--dry-run', verbosity=0)
        self.assertFalse(User.objects.filter(username='nabire').exists())


class EmailLoginTest(TestCase):
    """Operator .188 login dengan ALAMAT EMAIL (bukan username).

    Halaman /gempa-admin/login/ berlabel "Email:" dan memakai input type=email,
    jadi backend EmailOrUsernameBackend wajib aktif — tanpa itu login dengan
    angkasa@bmkg.go.id ditolak walaupun passwordnya benar.
    """

    def setUp(self):
        self.user = User.objects.create_user(
            'angkasa', password='rahasiaku123', is_staff=True,
            email='angkasa@bmkg.go.id')
        self.user.groups.add(Group.objects.get(name=ANGKASA_GROUP))

    def test_authenticate_with_email(self):
        from django.contrib.auth import authenticate
        user = authenticate(username='angkasa@bmkg.go.id', password='rahasiaku123')
        self.assertIsNotNone(user)
        self.assertEqual(user.pk, self.user.pk)

    def test_authenticate_with_email_is_case_insensitive(self):
        from django.contrib.auth import authenticate
        user = authenticate(username='ANGKASA@BMKG.GO.ID', password='rahasiaku123')
        self.assertIsNotNone(user)

    def test_authenticate_with_username_still_works(self):
        from django.contrib.auth import authenticate
        self.assertIsNotNone(
            authenticate(username='angkasa', password='rahasiaku123'))

    def test_wrong_password_is_rejected(self):
        from django.contrib.auth import authenticate
        self.assertIsNone(
            authenticate(username='angkasa@bmkg.go.id', password='salah'))

    def test_blank_username_is_rejected(self):
        """10 dari 17 user .189 beremail kosong — jangan sampai cocok semua."""
        from django.contrib.auth import authenticate
        self.assertIsNone(authenticate(username='', password='rahasiaku123'))

    def test_unknown_email_is_rejected(self):
        from django.contrib.auth import authenticate
        self.assertIsNone(
            authenticate(username='tidak@ada.go.id', password='rahasiaku123'))

    def test_real_login_form_accepts_the_email(self):
        """End-to-end: POST ke halaman login katalog pakai email -> 302."""
        resp = self.client.post(
            '/gempa-admin/login/?next=/gempa-admin/',
            {'username': 'angkasa@bmkg.go.id', 'password': 'rahasiaku123'},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], '/gempa-admin/')

    def test_non_staff_email_cannot_enter_the_admin(self):
        User.objects.create_user('bukanstaf', password='rahasiaku123',
                                is_staff=False, email='bukanstaf@bmkg.go.id')
        resp = self.client.post(
            '/gempa-admin/login/?next=/gempa-admin/',
            {'username': 'bukanstaf@bmkg.go.id', 'password': 'rahasiaku123'},
        )
        self.assertEqual(resp.status_code, 200)      # form ditolak, bukan redirect

    def test_inactive_user_is_rejected(self):
        from django.contrib.auth import authenticate
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertIsNone(
            authenticate(username='angkasa@bmkg.go.id', password='rahasiaku123'))


class GempaStaticAssetsTest(TestCase):
    """Regresi: setiap {% static %} di template gempa harus benar-benar ada.

    Kerusakan yang dicegah: template hasil port memakai aset dari .188
    (css/js/images/gjson) yang tidak ikut tercopy, sehingga halaman
    template-balai penuh 404 dan peta gagal render ('png is not defined').
    """

    #: Aset yang dipinjam dari .188 dan wajib ada.
    REQUIRED_ASSETS = [
        'css/L.Icon.Pulse.css',
        'js/L.Icon.Pulse.js',
        'images/earthquake.png',
        'images/header-balai-sep-2024.png',
        'gjson/png.js',
        'gjson/batasinapng.js',
        'gjson/indofaults.js',
        'gjson/patahan.js',
        'gjson/plates.js',
        'gjson/subduksi.js',
    ]

    def test_borrowed_assets_are_present(self):
        for ref in self.REQUIRED_ASSETS:
            with self.subTest(asset=ref):
                self.assertIsNotNone(finders.find(ref), f'aset hilang: {ref}')

    def test_every_static_tag_in_gempa_templates_resolves(self):
        """Kalau ada {% static 'x' %} yang filenya tidak ada, tes ini gagal."""
        base = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'templates'
        missing = {}
        for tpl in base.rglob('*.html'):
            text = tpl.read_text(errors='replace')
            for ref in re.findall(r"{%\s*static(?:_v)?\s+['\"]([^'\"]+)['\"]", text):
                # {% static '/x' %} tetap benar saat dirender (Django membuang
                # garis miring depan), tapi finders.find() menolaknya.
                if finders.find(ref.lstrip('/')) is None:
                    missing.setdefault(ref, set()).add(str(tpl.relative_to(base)))
        self.assertEqual(missing, {}, f'static tidak ditemukan: {missing}')

    def test_gjson_files_define_the_variables_the_templates_use(self):
        """template-balai memakai variabel 'png', 'worldPlates', dst dari gjson."""
        expected = {
            'gjson/png.js': 'var png',
            'gjson/plates.js': 'var worldPlates',
            'gjson/patahan.js': 'var',
            'gjson/subduksi.js': 'var',
        }
        for ref, needle in expected.items():
            with self.subTest(asset=ref):
                found = finders.find(ref)
                head = pathlib.Path(found).read_text(errors='replace')[:200]
                self.assertIn(needle, head)

    def test_port_note_is_not_printed_on_the_admin_page(self):
        """Komentar multi-baris {# #} dulu ikut tercetak ke halaman."""
        staff = User.objects.create_user('staticcheck', password='pass12345',
                                         is_staff=True)
        staff.groups.add(Group.objects.get(name='Operator Angkasa'))
        self.client.force_login(staff)

        body = self.client.get('/gempa-admin/gempa/gempa/').content.decode()
        self.assertNotIn('tidak ikut diport', body)

    def test_no_multiline_hash_comments_in_gempa_templates(self):
        """{#' #} Django hanya berlaku satu baris — multi-baris bocor ke halaman."""
        base = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'templates'
        offenders = []
        for tpl in base.rglob('*.html'):
            text = tpl.read_text(errors='replace')
            if re.search(r'\{#[^\n#]*\n[^\n]*#\}', text):
                offenders.append(str(tpl.relative_to(base)))
        self.assertEqual(offenders, [])


# ── Peta GMT (port dari buat_peta.sh .188) ───────────────────────────────────
import shutil
import subprocess
import tempfile
from unittest import mock

from django.test import override_settings

from gempa import gmt
from gempa.signals import gmt_generation_suspended


class GmtMapTest(TestCase):
    """Kontrak argumen + perilaku generator peta."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.work = self.tmp / 'jay'
        self.out = self.tmp / 'uploads'
        self.work.mkdir()
        self.out.mkdir()
        self.script = self.work / 'buat_peta.sh'
        self.script.write_text('#!/bin/bash\nexit 0\n')
        over = override_settings(GMT_ENABLED=True,
                                 GMT_UPLOADS_DIR=str(self.out),
                                 GMT_WORKDIR=str(self.work))
        over.enable()
        self.addCleanup(over.disable)

    def _expected(self, name):
        return self.out / name

    def test_filename_contract_matches_what_the_templates_look_for(self):
        """gmt_image() mencari PREFIX_YYYY-MM-DD_HHMMSSUTC.png."""
        self.assertEqual(gmt.map_filename('jay', '2026-10-02', '19:34:47'),
                         'JAY_2026-10-02_193447UTC.png')
        self.assertEqual(gmt.map_filename('balai', '2026-10-02', '19:34:47'),
                         'PGR5_2026-10-02_193447UTC.png')
        self.assertEqual(gmt.map_filename('nabire', '2026-10-02', '193447'),
                         'NBPI_2026-10-02_193447UTC.png')
        self.assertEqual(gmt.map_filename('sorong', '2026-10-02', '19:34:47'),
                         'SWI_2026-10-02_193447UTC.png')

    def test_generate_passes_the_exact_arguments_of_the_original_script(self):
        expected = self._expected('JAY_2026-10-02_193447UTC.png')

        def fake_run(cmd, **kwargs):
            expected.write_bytes(b'png')
            return subprocess.CompletedProcess(cmd, 0, stdout='ok', stderr='')

        with mock.patch('gempa.gmt.subprocess.run', side_effect=fake_run) as run:
            result = gmt.generate('jay', lat='-4.89', lon='134.04', mag='3.5',
                                 tanggal='2026-10-02', origin='19:34:47', depth=91)

        self.assertTrue(result.created)
        self.assertEqual(result.filename, 'JAY_2026-10-02_193447UTC.png')

        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], 'bash')
        self.assertEqual(cmd[1], str(self.script))
        self.assertEqual(cmd[2:], ['-4.89', '134.04', '3.5', '2026-10-02', '193447', '91'])

        env = run.call_args.kwargs['env']
        self.assertEqual(env['GMT_UPLOADS_DIR'], str(self.out))
        self.assertEqual(env['GMT_WORKDIR'], str(self.work))
        self.assertEqual(env['GMT_HISTORI'], str(self.tmp / 'jay' / 'histori_gmt.gmt'))

    def test_existing_map_is_skipped_unless_forced(self):
        (self.out / 'JAY_2026-10-02_193447UTC.png').write_bytes(b'png')
        with mock.patch('gempa.gmt.subprocess.run') as run:
            result = gmt.generate('jay', lat='-4.89', lon='134.04', mag='3.5',
                                  tanggal='2026-10-02', origin='19:34:47', depth=91)
        self.assertTrue(result.skipped)
        run.assert_not_called()

    def test_force_regenerates(self):
        (self.out / 'JAY_2026-10-02_193447UTC.png').write_bytes(b'png')
        with mock.patch('gempa.gmt.subprocess.run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout='', stderr='')
            result = gmt.generate('jay', lat='-4.89', lon='134.04', mag='3.5',
                                  tanggal='2026-10-02', origin='19:34:47', depth=91,
                                  force=True)
        self.assertEqual(run.call_count, 1)
        self.assertTrue(result.skipped or result.created)   # berkas dianggap ada -> skip aman

    def test_failed_script_raises(self):
        with mock.patch('gempa.gmt.subprocess.run') as run:
            run.return_value = subprocess.CompletedProcess([], 1, stdout='', stderr='GMT ERROR')
            with self.assertRaises(gmt.GmtError) as ctx:
                gmt.generate('jay', lat='-4.89', lon='134.04', mag='3.5',
                             tanggal='2026-10-02', origin='19:34:47', depth=91)
        self.assertIn('GMT ERROR', str(ctx.exception))

    def test_success_without_output_file_raises(self):
        with mock.patch('gempa.gmt.subprocess.run') as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout='ok', stderr='')
            with self.assertRaises(gmt.GmtError):
                gmt.generate('jay', lat='-4.89', lon='134.04', mag='3.5',
                             tanggal='2026-10-02', origin='19:34:47', depth=91)

    def test_invalid_inputs_are_rejected(self):
        cases = [
            dict(region='nganjuk'),                       # tidak ada script di .188
            dict(tanggal='2 Oktober 2026'),
            dict(origin='19:34'),                          # kurang detik
            dict(lat='-4.89; rm -rf /'),                   # argumen masuk shell!
            dict(lon='abc'),
            dict(mag=''),
            dict(depth='dangkal'),
        ]
        base = dict(region='jay', lat='-4.89', lon='134.04', mag='3.5',
                    tanggal='2026-10-02', origin='19:34:47', depth=91)
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(gmt.GmtError):
                    gmt.generate(**{**base, **case})

    @override_settings(GMT_ENABLED=False)
    def test_disabled_setting_skips_everything(self):
        with mock.patch('gempa.gmt.subprocess.run') as run:
            result = gmt.generate('jay', lat='-4.89', lon='134.04', mag='3.5',
                                  tanggal='2026-10-02', origin='19:34:47', depth=91)
        self.assertTrue(result.skipped)
        run.assert_not_called()


class GmtSignalTest(TestCase):
    """Event baru otomatis menjadwalkan pembuatan peta."""

    def setUp(self):
        over = override_settings(GMT_ENABLED=True)
        over.enable()
        self.addCleanup(over.disable)

    def test_new_event_queues_the_task(self):
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True):
                obj = make_event(Gempa)
        self.assertEqual(delay.call_count, 1)
        self.assertEqual(delay.call_args.args, ('jay', obj.pk))

    def test_region_mapping_per_model(self):
        for model, region in ((Gempa, 'jay'), (Balaigempa, 'balai'),
                              (Gempasorong, 'sorong'), (Gempanabire, 'nabire')):
            with self.subTest(model=model.__name__):
                with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
                    with self.captureOnCommitCallbacks(execute=True):
                        obj = make_event(model, event_id=f'ev-{region}')
                self.assertEqual(delay.call_args.args, (region, obj.pk))

    def test_incomplete_event_does_not_queue(self):
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True):
                make_event(Gempa, origin='')          # tanpa origin
        delay.assert_not_called()

    def test_suspended_context_prevents_queueing(self):
        """load_katalog membungkus loaddata: 113k event tidak boleh render peta."""
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True):
                with gmt_generation_suspended():
                    make_event(Gempa)
        delay.assert_not_called()

    def test_update_does_not_queue(self):
        obj = make_event(Gempa)
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True):
                obj.ket = 'diubah'
                obj.save()
        delay.assert_not_called()

    def test_bulk_create_does_not_queue(self):
        """loaddata/bulk tidak memicu signal — jaring pengaman kedua."""
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True):
                Gempa.objects.bulk_create([Gempa(
                    event_id='ev-bulk', tanggal=datetime.date(2026, 10, 2),
                    origin='10:00:00', lintang='-2.5', bujur='140.7',
                    magnitudo='4.5', depth=10, ket='bulk')])
        delay.assert_not_called()

    def test_broker_failure_does_not_break_the_save(self):
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay',
                        side_effect=RuntimeError('redis mati')):
            with self.captureOnCommitCallbacks(execute=True):
                obj = make_event(Gempa, event_id='ev-broker')
        self.assertTrue(Gempa.objects.filter(pk=obj.pk).exists())


class GmtAdminButtonTest(TestCase):
    """Tombol 'Buat Peta GMT' di halaman press/template."""

    def setUp(self):
        self.staff = User.objects.create_user('gmtop', password='pass12345',
                                              is_staff=True)
        self.staff.groups.add(Group.objects.get(name=ANGKASA_GROUP))
        self.client.force_login(self.staff)
        self.event = make_event(Gempa, event_id='ev-gmt')

    def test_template_page_offers_the_button(self):
        url = reverse('gempa_admin:gempa-template-balai', args=[self.event.pk])
        body = self.client.get(url).content.decode()
        self.assertIn('/buat-peta/', body)
        self.assertIn('Buat Peta GMT', body)

    def test_post_generates_the_map(self):
        url = reverse('gempa_admin:gempa-buat-peta', args=[self.event.pk])
        with mock.patch('gempa.admin.gmt.generate') as generate:
            generate.return_value = gmt.GmtResult(created=True, seconds=4.2,
                                                  filename='JAY_x.png')
            resp = self.client.post(url)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(generate.called)
        kwargs = generate.call_args.kwargs
        self.assertEqual(generate.call_args.args[0], 'jay')
        self.assertTrue(kwargs['force'])            # tombol selalu menyegarkan
        self.assertEqual(kwargs['origin'], self.event.origin)

    def test_get_is_refused(self):
        url = reverse('gempa_admin:gempa-buat-peta', args=[self.event.pk])
        with mock.patch('gempa.admin.gmt.generate') as generate:
            resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        generate.assert_not_called()

    def test_gmt_error_is_reported_not_raised(self):
        url = reverse('gempa_admin:gempa-buat-peta', args=[self.event.pk])
        with mock.patch('gempa.admin.gmt.generate',
                        side_effect=gmt.GmtError('script meledak')):
            resp = self.client.post(url, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Gagal membuat peta GMT')

    def test_every_map_admin_knows_its_region(self):
        expected = {'GempaAdmin': 'jay', 'BalaigempaAdmin': 'balai',
                    'GempasorongAdmin': 'sorong', 'GempanahireAdmin': 'nabire',
                    'SignificantAdmin': 'jay'}
        for model, adm in gempa_admin_site._registry.items():
            name = type(adm).__name__
            if name in expected:
                with self.subTest(admin=name):
                    self.assertEqual(adm.gmt_region, expected[name])

    def test_significant_maps_its_text_date_to_the_file_name(self):
        adm = gempa_admin_site._registry[Significant]
        sig = Significant.objects.create(event_id='ev-sig-gmt', tanggal='02-Okt-26',
                                         jam='19:34:47', lintang='-2.5',
                                         bujur='140.7', magnitudo='4.5', depth=10)
        tanggal, origin = adm.gmt_event_args(sig)
        self.assertEqual(tanggal, '2026-10-02')
        self.assertEqual(origin, '19:34:47')


# ── Ingest event SeisComp (pengganti insertgempa.php .188) ───────────────────
from django.test import Client as _Client

from gempa.seiscomp import INGEST_REGIONS, SeiscompError, ingest, parse_bulletin

#: Contoh isi `scbulletin -E <id> -3` (mailexportfile.txt).
BULLETIN = """Date            2026-10-02
Time            19:34:47
Latitude        -4.8900   0.5   -4.89
Longitude       134.0400  0.7   134.04
Depth           91
Magnitude       ML 3.5
preferred       3.5  0.2  ML
Public ID       20261002193447.000000
Residual        0.47  0.0  1.2
"""


class SeiscompParseTest(TestCase):
    """Parser harus sama dengan _parse_seiscomp.py di .188."""

    def test_parses_a_real_bulletin_layout(self):
        data = parse_bulletin(BULLETIN)
        self.assertEqual(data['tanggal'], '2026-10-02')
        self.assertEqual(data['origin'], '19:34:47')
        self.assertEqual(data['lintang'], '-4.8900')
        self.assertEqual(data['bujur'], '134.0400')
        self.assertEqual(data['magnitudo'], 3.5)
        self.assertEqual(data['depth'], 91)
        self.assertEqual(data['event_id'], '20261002193447.000000')

    def test_handles_conservative_crlf_and_blank_lines(self):
        data = parse_bulletin(BULLETIN.replace('\n', '\r\n') + '\n\n')
        self.assertEqual(data['event_id'], '20261002193447.000000')

    def test_second_call_without_time_is_ignored(self):
        data = parse_bulletin(BULLETIN)
        self.assertEqual(data['origin'], '19:34:47')

    def test_odd_optional_line_does_not_break_the_parse(self):
        """Satu baris pendek/aneh tidak boleh menggagalkan seluruh bulletin."""
        data = parse_bulletin('Residual        0.47\n' + BULLETIN)
        self.assertEqual(data['event_id'], '20261002193447.000000')

    def test_unparseable_required_value_is_caught_by_ingest(self):
        """Nilai wajib yang rusak -> pesan 'kurang lengkap', bukan 500."""
        with self.assertRaises(SeiscompError) as ctx:
            ingest('jay', BULLETIN.replace('Depth           91', 'Depth           dalam'))
        self.assertIn('kurang lengkap', str(ctx.exception))
        self.assertIn('depth', str(ctx.exception))


class SeiscompIngestTest(TestCase):
    """Penyimpanan: idempoten, ket & delta terisi."""

    def test_first_ingest_inserts(self):
        result = ingest('jay', BULLETIN)
        self.assertEqual(result['action'], 'inserted')
        self.assertEqual(result['model'], 'Gempa')
        self.assertEqual(result['event_id'], '20261002193447.000000')
        obj = Gempa.objects.get(event_id=result['event_id'])
        self.assertEqual(str(obj.tanggal), '2026-10-02')
        self.assertEqual(str(obj.origin), '19:34:47')
        self.assertEqual(str(obj.magnitudo), '3.5')
        self.assertEqual(obj.depth, 91)
        self.assertEqual(obj.sumber, 'angkasa')      # extra khusus region jay
        self.assertNotEqual(result['ket'], '')        # nearest city terhitung

    def test_second_ingest_updates_without_duplicating(self):
        first = ingest('jay', BULLETIN)
        changed = BULLETIN.replace('preferred       3.5', 'preferred       4.1')
        second = ingest('jay', changed)
        self.assertEqual(second['action'], 'updated')
        self.assertEqual(second['pk'], first['pk'])
        self.assertEqual(Gempa.objects.filter(event_id=first['event_id']).count(), 1)
        self.assertEqual(str(Gempa.objects.get(pk=first['pk']).magnitudo), '4.1')

    def test_created_at_is_preserved_on_update(self):
        """Waktu sebar pertama tidak boleh tertimpa sinkronisasi."""
        first = ingest('jay', BULLETIN)
        before = Gempa.objects.get(pk=first['pk']).created_at
        ingest('jay', BULLETIN.replace('preferred       3.5', 'preferred       4.2'))
        self.assertEqual(Gempa.objects.get(pk=first['pk']).created_at, before)

    def test_relocation_updates_same_row_by_event_id(self):
        """Relokasi setelah QC: baris yang sama, parameter baru."""
        first = ingest('jay', BULLETIN)
        relocated = (BULLETIN
                     .replace('Time            19:34:47', 'Time            19:34:50')
                     .replace('-4.8900', '-4.7000')
                     .replace('134.0400', '134.2500')
                     .replace('Depth           91', 'Depth           30'))
        second = ingest('jay', relocated)
        self.assertEqual(second['action'], 'updated')
        self.assertEqual(second['pk'], first['pk'])
        obj = Gempa.objects.get(pk=first['pk'])
        self.assertEqual(obj.origin, '19:34:50')
        self.assertEqual(obj.lintang, '-4.7000')
        self.assertEqual(str(obj.bujur), '134.25')
        self.assertEqual(obj.depth, 30)

    def test_resend_keeps_fields_corrected_in_admin(self):
        first = ingest('jay', BULLETIN)
        Gempa.objects.filter(pk=first['pk']).update(petugas='jambari', sumber='bmkg')
        ingest('jay', BULLETIN.replace('preferred       3.5', 'preferred       4.0'))
        obj = Gempa.objects.get(pk=first['pk'])
        self.assertEqual((obj.petugas, obj.sumber), ('jambari', 'bmkg'))
        self.assertEqual(str(obj.magnitudo), '4.0')

    def test_zero_depth_is_accepted(self):
        """Depth 0 km (fixed depth) sah, bukan 'kurang lengkap'."""
        result = ingest('jay', BULLETIN.replace('Depth           91', 'Depth           0'))
        self.assertEqual(result['depth'], 0)

    def test_parses_real_scbulletin_layout(self):
        data = parse_bulletin(
            'Event:\n    Public ID              bmg2026visy\n'
            'Origin:\n    Date                   2026-10-31\n'
            '    Time                   14:57:14.5  +/-    0.3 s\n'
            '    Latitude                -3.35 deg  +/-      3 km\n'
            '    Longitude              135.50 deg  +/-      2 km\n'
            '    Depth                      30 km   +/-    4 km\n'
            '    Residual RMS             1.37 s\n'
            '    M         3.88            7 preferred  \n')
        self.assertEqual(data['event_id'], 'bmg2026visy')
        self.assertEqual((data['origin'], data['lintang'], data['bujur'], data['depth']),
                         ('14:57:14', '-3.35', '135.50', 30))
        self.assertEqual(data['magnitudo'], 3.9)

    def test_region_maps_to_the_right_model(self):
        expected = {'jay': 'Gempa', 'balai': 'Balaigempa', 'nabire': 'Gempanabire',
                    'sorong': 'Gempasorong', 'nganjuk': 'Gempanganjuk'}
        self.assertEqual(INGEST_REGIONS, expected)

    def test_incomplete_bulletin_is_rejected(self):
        with self.assertRaises(SeiscompError) as ctx:
            ingest('jay', 'Date            2026-10-02\nTime            19:34:47\n')
        self.assertIn('kurang lengkap', str(ctx.exception))

    def test_unknown_region_is_rejected(self):
        with self.assertRaises(SeiscompError):
            ingest('bandung', BULLETIN)


class SeiscompOfficerTest(TestCase):
    """Petugas kirim pertama dan petugas QC dicatat terpisah dari jadwal dinas."""

    def setUp(self):
        from jadwal.models import Pegawai
        self.first = Pegawai.objects.create(nama='Petugas Satu', nip='1')
        self.next = Pegawai.objects.create(nama='Petugas Dua', nip='2')
        self.third = Pegawai.objects.create(nama='Petugas Tiga', nip='3')

    def _ingest(self, staff, stage='send', text=BULLETIN):
        from unittest import mock
        with mock.patch('gempa.seiscomp._on_duty_at', return_value=staff):
            return ingest('jay', text, stage=stage)

    def _names(self, field, pk):
        return set(getattr(Gempa.objects.get(pk=pk), field).values_list('nip', flat=True))

    def test_first_send_records_everyone_on_duty(self):
        r = self._ingest([self.first, self.third])
        self.assertEqual(self._names('petugas_kirim', r['pk']), {'1', '3'})
        self.assertEqual(self._names('petugas_qc', r['pk']), set())
        self.assertIsNone(Gempa.objects.get(pk=r['pk']).qc_at)

    def test_qc_records_next_shift_and_keeps_first_officer(self):
        r = self._ingest([self.first])
        self._ingest([self.next], stage='qc')
        self.assertEqual(self._names('petugas_kirim', r['pk']), {'1'})
        self.assertEqual(self._names('petugas_qc', r['pk']), {'2'})
        self.assertIsNotNone(Gempa.objects.get(pk=r['pk']).qc_at)

    def test_latest_qc_wins(self):
        r = self._ingest([self.first])
        self._ingest([self.next], stage='qc')
        self._ingest([self.third], stage='qc')
        self.assertEqual(self._names('petugas_qc', r['pk']), {'3'})

    def test_repeat_send_does_not_change_first_officer(self):
        r = self._ingest([self.first])
        self._ingest([self.next])
        self.assertEqual(self._names('petugas_kirim', r['pk']), {'1'})
        self.assertEqual(self._names('petugas_qc', r['pk']), set())

    def test_qc_without_first_send_leaves_first_officer_empty(self):
        r = self._ingest([self.next], stage='qc')
        self.assertEqual(r['action'], 'inserted')
        self.assertEqual(self._names('petugas_kirim', r['pk']), set())
        self.assertEqual(self._names('petugas_qc', r['pk']), {'2'})

    def test_roster_failure_still_saves_event(self):
        from unittest import mock
        with mock.patch('gempa.seiscomp.staff_on_duty_at', side_effect=RuntimeError('x')):
            r = ingest('jay', BULLETIN)
        self.assertEqual(r['officers'], [])
        self.assertTrue(Gempa.objects.filter(pk=r['pk']).exists())

    def test_other_regions_are_unaffected(self):
        r = ingest('sorong', BULLETIN, stage='qc')
        self.assertEqual(r['officers'], [])

    def test_unknown_stage_is_rejected(self):
        with self.assertRaises(SeiscompError):
            ingest('jay', BULLETIN, stage='lain')


class SeiscompBackfillTest(TestCase):
    """Rencana hanya membaca; penerapan memakai event_id dan bisa diulang."""
    EID = '20261002193447.000000'

    def setUp(self):
        from jadwal.models import Pegawai
        self.a = Pegawai.objects.create(nama='A', nip='a')
        self.b = Pegawai.objects.create(nama='B', nip='b')

    def _item(self, text=BULLETIN, qc=True):
        from django.utils import timezone
        base = timezone.now() - datetime.timedelta(hours=1)
        return {'event_id': self.EID, 'clicks': 2, 'last_text': text,
                'first_click': (base - datetime.timedelta(hours=5)).isoformat(),
                'last_click': base.isoformat(),
                'last_qc': base.isoformat() if qc else None}

    def _roster(self):
        from unittest import mock
        def on_duty(when):
            from django.utils import timezone
            return [self.a] if when < timezone.now() - datetime.timedelta(hours=3) else [self.b]
        return mock.patch('gempa.backfill._on_duty_at', on_duty), mock.patch(
            'gempa.seiscomp._on_duty_at', on_duty)

    def _apply(self, item, row=None):
        from gempa.backfill import apply_event, plan_event
        plan = plan_event(item, row)
        p1, p2 = self._roster()
        with p1, p2:
            apply_event(item, plan)
        return plan

    def _old_row(self, text=BULLETIN):
        r = ingest('jay', text)
        old = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
        Gempa.objects.filter(pk=r['pk']).update(updated_at=old)
        return Gempa.objects.get(pk=r['pk'])

    def test_plan_writes_nothing(self):
        from gempa.backfill import INSERT, plan_event
        plan = plan_event(self._item())
        self.assertEqual(plan['action'], INSERT)
        self.assertFalse(Gempa.objects.exists())

    def test_insert_uses_first_click_and_both_officers(self):
        item = self._item()
        self._apply(item)
        g = Gempa.objects.get(event_id=self.EID)
        self.assertEqual(g.created_at.isoformat(), item['first_click'])
        self.assertEqual(g.qc_at.isoformat(), item['last_qc'])
        self.assertEqual(list(g.petugas_kirim.all()), [self.a])
        self.assertEqual(list(g.petugas_qc.all()), [self.b])

    def test_update_keeps_row_and_created_at(self):
        row = self._old_row()
        created = row.created_at
        plan = self._apply(self._item(BULLETIN.replace('preferred       3.5', 'preferred       4.4')), row)
        self.assertEqual(plan['action'], 'update')
        self.assertEqual(Gempa.objects.filter(event_id=self.EID).count(), 1)
        g = Gempa.objects.get(event_id=self.EID)
        self.assertEqual(str(g.magnitudo), '4.4')
        self.assertEqual(g.created_at, created)

    def test_row_changed_after_last_click_keeps_parameters(self):
        r = ingest('jay', BULLETIN)
        row = Gempa.objects.get(pk=r['pk'])
        plan = self._apply(self._item(BULLETIN.replace('preferred       3.5', 'preferred       4.4')), row)
        self.assertEqual(plan['action'], 'keep_newer')
        g = Gempa.objects.get(pk=r['pk'])
        self.assertEqual(str(g.magnitudo), '3.5')
        self.assertEqual(list(g.petugas_qc.all()), [self.b])

    def test_second_run_is_no_change(self):
        from gempa.backfill import plan_event
        item = self._item(BULLETIN.replace('preferred       3.5', 'preferred       4.4'))
        self._apply(item, self._old_row())
        Gempa.objects.update(updated_at=datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc))
        again = plan_event(item, Gempa.objects.get(event_id=self.EID))
        self.assertEqual(again['action'], 'no_change')

    def test_wrong_bulletin_is_invalid(self):
        from gempa.backfill import plan_event
        item = dict(self._item(), event_id='lain')
        self.assertEqual(plan_event(item)['action'], 'invalid')

    def test_delayed_qc_does_not_replace_newer_qc(self):
        from django.utils import timezone
        now = timezone.now()
        r = ingest('jay', BULLETIN, stage='qc', clicked_at=now)
        ingest('jay', BULLETIN, stage='qc', clicked_at=now - datetime.timedelta(hours=1))
        self.assertEqual(Gempa.objects.get(pk=r['pk']).qc_at, now)


class SendQcMapRedrawTest(TestCase):
    """Send QC menggambar ulang peta hanya bila parameter peta berubah."""
    MOVED = BULLETIN.replace('-4.8900', '-4.7000')

    def _ingest(self, text, stage='qc'):
        from unittest import mock
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
            with self.captureOnCommitCallbacks(execute=True):
                result = ingest('jay', text, stage=stage)
        return result, delay

    def test_relocation_redraws_with_force(self):
        first, _ = self._ingest(BULLETIN, stage='send')
        _, delay = self._ingest(self.MOVED)
        delay.assert_called_once_with('jay', first['pk'], force=True)

    def test_each_map_field_triggers_redraw(self):
        self._ingest(BULLETIN, stage='send')
        for old, new in (('19:34:47', '19:34:49'), ('134.0400', '134.5000'),
                         ('Depth           91', 'Depth           30'),
                         ('preferred       3.5', 'preferred       4.0')):
            _, delay = self._ingest(BULLETIN.replace(old, new))
            self.assertEqual(delay.call_count, 1, old)

    def test_unchanged_qc_does_not_redraw(self):
        self._ingest(BULLETIN, stage='send')
        _, delay = self._ingest(BULLETIN)
        delay.assert_not_called()

    def test_repeat_send_does_not_force_redraw(self):
        self._ingest(BULLETIN, stage='send')
        _, delay = self._ingest(self.MOVED, stage='send')
        delay.assert_not_called()

    def test_qc_that_creates_a_row_renders_once_without_force(self):
        result, delay = self._ingest(BULLETIN)
        delay.assert_called_once_with('jay', result['pk'])

    def test_broker_failure_keeps_the_update(self):
        from unittest import mock
        first, _ = self._ingest(BULLETIN, stage='send')
        with mock.patch('gempa.tasks.generate_gmt_map_task.delay', side_effect=OSError('down')):
            with self.captureOnCommitCallbacks(execute=True):
                ingest('jay', self.MOVED, stage='qc')
        self.assertEqual(Gempa.objects.get(pk=first['pk']).lintang, '-4.7000')


class GmtImageLookupTest(TestCase):
    """Peta untuk origin terbaru menang atas peta lama pada menit yang sama."""

    def _lookup(self, files, origin):
        import tempfile
        from unittest import mock
        from gempa import admin as gempa_admin
        with tempfile.TemporaryDirectory() as tmp:
            for name in files:
                open(os.path.join(tmp, name), 'w').close()
            with mock.patch.object(gempa_admin, 'GMT_UPLOADS', tmp):
                return gempa_admin.gmt_image('JAY', '2026-10-31', origin)

    def test_exact_second_beats_older_file(self):
        files = ['JAY_2026-10-31_165047UTC.png', 'JAY_2026-10-31_165048UTC.png']
        self.assertEqual(self._lookup(files, '16:50:48'), files[1])

    def test_falls_back_to_same_minute(self):
        files = ['JAY_2026-10-31_165047UTC.png']
        self.assertEqual(self._lookup(files, '16:50:48'), files[0])

    def test_other_minute_is_not_used(self):
        self.assertIsNone(self._lookup(['JAY_2026-10-31_165147UTC.png'], '16:50:48'))


@override_settings(SEISCOMP_INGEST_TOKEN='tok-rahasia-123')
class SeiscompIngestApiTest(TestCase):
    """Endpoint POST /api/gempa/ingest/<region>/."""

    URL = '/api/gempa/ingest/jay/'

    def _post(self, body=BULLETIN, token='tok-rahasia-123', url=None,
              content_type='text/plain'):
        headers = {}
        if token is not None:
            headers['HTTP_AUTHORIZATION'] = f'Bearer {token}'
        return self.client.post(url or self.URL, data=body,
                                content_type=content_type, **headers)

    def test_clicked_at_in_wit_gives_correct_delta(self):
        from urllib.parse import quote
        # Origin 19:34:47 UTC, klik 04:36:47 WIT esoknya = 19:36:47 UTC.
        resp = self._post(url=self.URL + '?clicked_at=' + quote('2026-10-03T04:36:47+09:00'))
        self.assertEqual(resp.json()['delta'], '00:02:00 ONTIME')

    def test_clicked_at_must_have_a_timezone(self):
        self.assertEqual(self._post(url=self.URL + '?clicked_at=2026-10-02T10:00:00').status_code, 400)

    def test_clicked_at_sets_created_at_on_new_row(self):
        from urllib.parse import quote
        resp = self._post(url=self.URL + '?clicked_at=' + quote('2026-10-02T10:00:00+09:00'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Gempa.objects.get(pk=resp.json()['pk']).created_at.isoformat(),
                         '2026-10-02T01:00:00+00:00')

    def test_requires_a_token(self):
        self.assertEqual(self._post(token=None).status_code, 401)
        self.assertEqual(self._post(token='salah').status_code, 401)
        self.assertEqual(Gempa.objects.count(), 0)

    def test_accepts_the_raw_bulletin(self):
        resp = self._post()
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['action'], 'inserted')
        self.assertEqual(data['region'], 'jay')
        self.assertTrue(Gempa.objects.filter(event_id=data['event_id']).exists())

    def test_unknown_region_is_404(self):
        resp = self._post(url='/api/gempa/ingest/bandung/')
        self.assertEqual(resp.status_code, 404)
        self.assertIn('region', resp.json()['error'])

    def test_empty_body_is_400(self):
        self.assertEqual(self._post(body='   ').status_code, 400)

    def test_incomplete_body_is_400_with_reason(self):
        resp = self._post(body='Date            2026-10-02\n')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('kurang lengkap', resp.json()['error'])

    def test_repeat_delivery_is_idempotent(self):
        first = self._post().json()
        second = self._post().json()
        self.assertEqual(second['action'], 'updated')
        self.assertEqual(second['pk'], first['pk'])
        self.assertEqual(Gempa.objects.count(), 1)

    def test_new_event_queues_the_gmt_map(self):
        """Peta GMT otomatis dibuat untuk event baru (lihat gempa/signals.py)."""
        # GMT_ENABLED=False di dev (tidak ada /var/www/gmt), jadi dinyalakan khusus di sini.
        with override_settings(GMT_ENABLED=True):
            with mock.patch('gempa.tasks.generate_gmt_map_task.delay') as delay:
                with self.captureOnCommitCallbacks(execute=True):
                    resp = self._post()
        self.assertEqual(resp.json()['action'], 'inserted')
        self.assertEqual(delay.call_count, 1)
        self.assertEqual(delay.call_args.args[0], 'jay')

    def test_csrf_is_not_required_for_the_api(self):
        """Bukti csrf_exempt: klien yang menegakkan CSRF pun tetap diterima."""
        strict = _Client(enforce_csrf_checks=True)
        resp = strict.post(self.URL, data=BULLETIN, content_type='text/plain',
                           HTTP_AUTHORIZATION='Bearer tok-rahasia-123')
        self.assertEqual(resp.status_code, 200)

    def test_json_body_is_not_accepted_as_bulletin(self):
        """Klien salah format harus dapat pesan jelas, bukan 500."""
        resp = self._post(body='{"latitude": -4.89}')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('kurang lengkap', resp.json()['error'])

    def test_get_is_rejected(self):
        resp = self.client.get(self.URL)
        self.assertEqual(resp.status_code, 405)


# ── Tombol "Copy Info Gempa" di halaman peta/press ───────────────────────────
# Empat halaman balai regional (JAY/NBPI/SWI) menaruh tombol DI BAWAH dan DI
# LUAR #streetmap-baru; halaman SMS/signifikan tetap di dalam kolom peta.
PETA_TEMPLATES = ['angkasatemplatebalai.html', 'angkasatemplatebalai_gfz.html',
                  'balaisms.html', 'sorongtemplatebalai.html',
                  'nabiretemplatebalai.html', 'significanttemplate.html']
REGIONAL_BALAI_TEMPLATES = ['angkasatemplatebalai.html', 'angkasatemplatebalai_gfz.html',
                            'sorongtemplatebalai.html', 'nabiretemplatebalai.html']
PETA_HELPER = 'js/peta_copy_info.js'


class PetaCopyButtonTest(TestCase):
    """Tombol salin info gempa; letaknya di bawah peta."""

    def _read(self, name):
        path = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'templates' / 'gempa' / name
        self.assertTrue(path.exists(), f'{name} tidak ada')
        return path.read_text()

    def _helper(self):
        return (pathlib.Path(settings.BASE_DIR) / 'gempa' /
                'static' / PETA_HELPER).read_text()

    def test_every_peta_page_has_the_info_line_and_the_copy_button(self):
        for name in PETA_TEMPLATES:
            with self.subTest(template=name):
                html = self._read(name)
                self.assertIn('id="info-gempa"', html)
                self.assertIn('id="btn-copy-info"', html)
                self.assertIn('data-target="info-gempa"', html)
                self.assertIn("{% static_v 'js/peta_copy_info.js' %}", html)

    def test_capture_feature_is_gone(self):
        """Tombol capture, html2canvas, dan opsi render-nya tidak boleh tersisa."""
        for name in PETA_TEMPLATES:
            with self.subTest(template=name):
                html = self._read(name)
                for gone in ('btn-capture-peta', 'data-h2c-url', 'Capture Peta',
                             'preferCanvas', 'any3d', 'foreignObject'):
                    self.assertNotIn(gone, html)
        helper = self._helper()
        for gone in ('html2canvas(', 'loadHtml2Canvas', 'foreignObjectRendering',
                     'mapLooksBlank', 'toBlob'):
            self.assertNotIn(gone, helper)

    def test_copy_button_sits_below_the_map(self):
        """Tombol salin selalu setelah peta. Di halaman balai regional tombol
        berada DI BAWAH dan DI LUAR #streetmap-baru; di halaman SMS/signifikan
        tetap di dalam kolom sebelum baris info."""
        for name in PETA_TEMPLATES:
            with self.subTest(template=name):
                html = self._read(name)
                map_at = html.index('id="map-baru"')
                bar_at = html.index('peta-copy-bar')
                info_at = html.index('id="info-gempa"')
                self.assertGreater(bar_at, map_at, 'tombol harus setelah peta')
                if name in REGIONAL_BALAI_TEMPLATES:
                    street_close = html.index('</div>', info_at)
                    self.assertLess(info_at, street_close,
                                    'baris info tetap di dalam streetmap-baru')
                    self.assertGreater(bar_at, street_close,
                                       'tombol harus di luar/di bawah streetmap-baru')
                else:
                    close_at = html.index('</div>', info_at)
                    self.assertLess(bar_at, info_at,
                                    'tombol harus sebelum baris info gempa')
                    self.assertLess(info_at, close_at,
                                    'baris info tetap di dalam kolom')

    def test_helper_is_not_positioned_over_the_page(self):
        """Dulu toolbar memakai position:fixed/absolute; sekarang ikut alur normal."""
        helper = self._helper()
        self.assertIn('.peta-copy-bar{display:flex', helper)
        self.assertNotIn('position:fixed', helper)
        self.assertNotIn('position: absolute', helper)
        self.assertIn('@media print{.peta-copy-bar{display:none !important;}}', helper)

    def test_copy_bar_has_top_margin(self):
        """Jarak tombol dari #streetmap-baru cukup (tidak menempel)."""
        helper = self._helper()
        self.assertIn('margin:16px 0 0', helper)

    def test_helper_asset_exists_and_is_served(self):
        path = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'static' / PETA_HELPER
        self.assertTrue(path.exists())
        self.assertGreater(path.stat().st_size, 1000)
        self.assertIsNotNone(finders.find(PETA_HELPER))

    def test_rendered_peta_page_shows_the_info_text_and_button(self):
        staff = User.objects.create_user('peta_copy_probe', password='pass12345',
                                         is_staff=True)
        staff.groups.add(Group.objects.get(name='Operator Angkasa'))
        self.client.force_login(staff)
        event = make_event(Gempa, event_id='ev-peta-copy')
        url = reverse('gempa_admin:gempa-template-balai', args=[event.pk])
        body = self.client.get(url).content.decode()

        self.assertIn('id="info-gempa"', body)
        self.assertIn('id="btn-copy-info"', body)
        self.assertIn('::BMKG-JAY', body)                     # kode SeisComp di teksnya
        self.assertIn('/static/js/peta_copy_info.js', body)
        self.assertNotIn('btn-capture-peta', body)
        self.assertNotIn('html2canvas', body)


class StaticVersionTagTest(TestCase):
    """Tanpa cache-buster, operator masih memakai berkas lama sampai 7 hari."""

    PATH = 'js/peta_copy_info.js'

    def test_adds_mtime_version_and_keeps_the_real_path(self):
        from gempa.templatetags.static_v import static_v
        url = static_v(self.PATH)
        self.assertIn('/static/js/peta_copy_info.js?v=', url)
        version = url.split('?v=')[-1]
        self.assertTrue(version.isdigit() and int(version) > 0)

    def test_version_changes_when_the_file_changes(self):
        import os
        from gempa.templatetags.static_v import static_v
        path = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'static' / self.PATH
        before = static_v(self.PATH)
        original = path.stat().st_mtime
        try:
            os.utime(path, (original + 5, original + 5))
            after = static_v(self.PATH)
        finally:
            os.utime(path, (original, original))
        self.assertNotEqual(before, after)

    def test_unknown_asset_falls_back_without_version(self):
        from gempa.templatetags.static_v import static_v
        self.assertEqual(static_v('js/tidak-ada.js'), '/static/js/tidak-ada.js')

    def test_every_peta_page_uses_it_for_the_helper(self):
        base = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'templates' / 'gempa'
        for name in PETA_TEMPLATES:
            with self.subTest(template=name):
                html = (base / name).read_text()
                self.assertIn('{% load static_v %}', html)
                self.assertIn("{% static_v 'js/peta_copy_info.js' %}", html)


# ── Laporan Bulanan & Gempa Susulan (port views.py .188) ─────────────────────

class LaporanSusulanTest(TestCase):
    """Tombol & halaman "Laporan Bulanan" / "Gempa Susulan" dari changelist."""

    def setUp(self):
        from repository.models import EventBrowser, FeltEarthquake
        self.staff = User.objects.create_user('lapbul', password='pass12345',
                                              is_staff=True, is_superuser=True)
        self.client.force_login(self.staff)

        utc = datetime.timezone.utc
        self.main = make_event(Gempa, event_id='main', magnitudo='5.6',
                               tanggal=datetime.date(2026, 10, 5), origin='03:00:00',
                               lintang='-2.50', bujur='140.70')
        # Susulan di dalam & di luar poligon uji; satu lagi sebelum gempa utama.
        make_event(Gempa, event_id='after-in', magnitudo='3.1',
                   tanggal=datetime.date(2026, 10, 6), origin='01:00:00',
                   lintang='-2.60', bujur='140.80')
        make_event(Gempa, event_id='after-out', magnitudo='3.0',
                   tanggal=datetime.date(2026, 10, 7), origin='01:00:00',
                   lintang='-5.00', bujur='138.00')
        make_event(Gempa, event_id='before', magnitudo='2.5',
                   tanggal=datetime.date(2026, 10, 1), origin='01:00:00')
        EventBrowser.objects.create(
            event_id='eb1', origin_time=datetime.datetime(2026, 10, 3, tzinfo=utc),
            magnitude=4.1, latitude=-3.0, longitude=139.0, depth_km=20)
        FeltEarthquake.objects.create(
            event_datetime=datetime.datetime(2026, 10, 6, 2, tzinfo=utc),
            latitude=-2.55, longitude=140.75, magnitude=4.0, depth_km=10,
            wilayah='Jayapura', dirasakan='III MMI')

        # Jangan pernah menghubungi USGS saat test.
        patcher = mock.patch('gempa.views._usgs_focal_mechanism', return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _events(self, response, key='all_events'):
        return json.loads(response.context[key])

    def test_changelist_shows_buttons_for_station_catalogs(self):
        for url, source in [('/gempa-admin/gempa/gempa/', 'JAY'),
                            ('/gempa-admin/gempa/balaigempa/', 'PGR5'),
                            ('/gempa-admin/gempa/gempasorong/', 'SWI'),
                            ('/gempa-admin/gempa/gempanabire/', 'NBPI')]:
            with self.subTest(url=url):
                body = self.client.get(url).content.decode()
                self.assertIn(f'/gempa-susulan/?source={source}', body)
                self.assertIn(f'/laporan-bulanan/?source={source}', body)

    def test_changelist_buttons_hidden_like_188(self):
        for url in ('/gempa-admin/gempa/significant/',
                    '/gempa-admin/gempa/satudatagempa/'):
            with self.subTest(url=url):
                body = self.client.get(url).content.decode()
                self.assertNotIn('/gempa-susulan/', body)
                self.assertNotIn('/laporan-bulanan/', body)

    def test_buttons_carry_the_date_filter(self):
        body = self.client.get('/gempa-admin/gempa/gempa/',
                               {'date_from': '2026-10-01', 'date_to': '2026-10-31'}).content.decode()
        self.assertIn('/laporan-bulanan/?source=JAY&date_from=2026-10-01&date_to=2026-10-31', body)

    def test_pages_require_catalog_login(self):
        self.client.logout()
        for url in ('/laporan-bulanan/?source=JAY', '/gempa-susulan/?source=JAY'):
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 302)
                self.assertTrue(r['Location'].startswith('/gempa-admin/login/'))

    def test_laporan_bulanan_station_source(self):
        r = self.client.get('/laporan-bulanan/', {'source': 'JAY', 'date_from': '2026-10-01',
                                                   'date_to': '2026-10-31'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['formatted_bulan'], 'OKTOBER 2026')
        self.assertEqual({e['event_id'] for e in self._events(r)},
                         {'main', 'after-in', 'after-out', 'before'})
        # Gempa dirasakan dibaca langsung dari repository (di .188 lewat API .189).
        felt = self._events(r, 'dirasakan_events')
        self.assertEqual(len(felt), 1)
        self.assertEqual(felt[0]['wilayah'], 'Jayapura')

    def test_laporan_bulanan_integrasi_source_reads_eventbrowser(self):
        r = self.client.get('/laporan-bulanan/', {'source': 'Integrasi', 'year': 2026, 'month': 10})
        self.assertEqual(r.status_code, 200)
        events = self._events(r)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['source'], 'Integrasi')

    def test_laporan_bulanan_bad_date_falls_back_to_month(self):
        r = self.client.get('/laporan-bulanan/', {'source': 'JAY', 'date_from': 'kemarin',
                                                   'date_to': '2026-10-31', 'year': 2026, 'month': 10})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['date_from'], '2026-10-01')

    def test_gempa_susulan_lists_aftershocks_of_selected_mainshock(self):
        r = self.client.get('/gempa-susulan/', {'source': 'JAY', 'event_pk': self.main.pk,
                                                 'date_to': '2026-10-31T23:59', 'polygon': '[]'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['selected_event_pk'], str(self.main.pk))
        self.assertEqual({e['event_id'] for e in self._events(r)},
                         {'main', 'after-in', 'after-out'})
        self.assertEqual(r.context['felt_count'], 1)
        self.assertIn('gempa-susulan/focal/save/', r.content.decode())

    def test_gempa_susulan_polygon_filter(self):
        poly = json.dumps([[-2.0, 140.0], [-2.0, 141.5], [-3.5, 141.5], [-3.5, 140.0]])
        r = self.client.get('/gempa-susulan/', {'source': 'JAY', 'event_pk': self.main.pk,
                                                 'date_to': '2026-10-31T23:59', 'polygon': poly})
        self.assertEqual({e['event_id'] for e in self._events(r)}, {'main', 'after-in'})

    def test_focal_save_and_position(self):
        url = reverse('gempa:focal-save')
        r = self.client.post(url, {'source': 'JAY', 'event_pk': self.main.pk, 'strike': 120,
                                   'dip': 30, 'rake': 90, 'next': '/gempa-susulan/?source=JAY'})
        self.assertRedirects(r, '/gempa-susulan/?source=JAY', fetch_redirect_response=False)
        fm = FocalMechanism.objects.get(source='JAY', event_pk=self.main.pk)
        self.assertFalse(fm.is_auto)
        self.assertEqual(fm.origin_label, '2026-10-05 03:00:00')

        r = self.client.post(reverse('gempa:focal-position-save'),
                             {'source': 'JAY', 'event_pk': self.main.pk,
                              'offset_lat': '-1.5', 'offset_lon': '141.2'})
        self.assertEqual(r.json(), {'ok': True})
        fm.refresh_from_db()
        self.assertEqual((fm.offset_lat, fm.offset_lon), (-1.5, 141.2))

        r = self.client.get('/gempa-susulan/', {'source': 'JAY', 'event_pk': self.main.pk})
        self.assertEqual(json.loads(r.context['focal_json'])['strike'], 120)

    def test_focal_save_rejects_offsite_next_and_get(self):
        r = self.client.post(reverse('gempa:focal-save'),
                             {'source': 'JAY', 'event_pk': self.main.pk, 'strike': 1,
                              'dip': 1, 'rake': 1, 'next': 'https://evil.example/'})
        self.assertEqual(r['Location'], reverse('gempa:gempa-susulan'))
        self.assertEqual(self.client.get(reverse('gempa:focal-save')).status_code, 405)
        self.assertEqual(self.client.get(reverse('gempa:focal-position-save')).status_code, 405)

    def test_repository_apis_unchanged(self):
        r = self.client.get('/api/gempa/laporan-bulanan/', {'year': 2026, 'month': 10})
        self.assertEqual(len(r.json()), 1)
        r = self.client.get('/api/gempa/dirasakan/', {'year': 2026, 'month': 10})
        self.assertEqual(r.json()[0]['dirasakan'], 'III MMI')


# ── Sumber terdekat (model sumber gempa PuSGeN 2024) ────────────────────────
from gempa.faults import nama_megathrust, nama_struktur, sumber_terdekat, zona_megathrust


class SumberTerdekatTest(TestCase):
    def test_layers_are_the_official_pusgen_2024_shapefiles(self):
        from gempa.faults import _lines, _read_js, _zones
        props = _lines()[0]
        self.assertEqual(len(props), 402)
        self.assertEqual({p['tipe'] for p in props}, {'geser', 'naik', 'turun'})
        self.assertTrue(all(p['nama'] and p['segmen'] for p in props))
        self.assertEqual(len(_zones()), 14)
        static = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'static' / 'gjson'
        trench = _read_js(static / 'subduksi.js')
        self.assertIn('Papua', {f['properties']['nama'] for f in trench['features']})
        for name in ('indofaults.js', 'subduksi.js'):                  # salinan untuk peta repository sama
            other = pathlib.Path(settings.BASE_DIR) / 'repository' / 'static' / 'repository' / 'js' / name
            self.assertEqual((static / name).read_bytes(), other.read_bytes())

    def test_known_locations(self):
        s = sumber_terdekat('-2.66', 139.50, 49)          # gempa Lereh, 71 km BL Jayapura
        self.assertEqual((s['nama'], s['segmen'], s['tipe']), ('Sesar Mamberamo', 'Mawe', 'sesar geser mengiri'))
        self.assertLess(s['jarak_km'], 10)
        self.assertEqual(s['mmax'], 7.5)
        self.assertEqual(s['megathrust'], 'Megathrust Papua')
        self.assertFalse(s['dalam'])
        self.assertEqual(sumber_terdekat(-0.9, 131.3)['nama'], 'Sesar Sorong')
        self.assertEqual(sumber_terdekat(-1.8, 134.15)['segmen'], 'Rumberpon')
        palu = sumber_terdekat(-0.9, 119.85)
        self.assertEqual((palu['nama'], palu['segmen'], palu['megathrust']), ('Sesar Palukoro', 'Palu-Saluki', None))

    def test_far_deep_and_invalid(self):
        far = sumber_terdekat(-8.5, 138.0)                             # Laut Arafura
        self.assertFalse(far['ada'])
        self.assertIsNone(far['megathrust'])
        self.assertTrue(sumber_terdekat(-4.5, 136.9, 120)['dalam'])
        self.assertIsNone(sumber_terdekat('', None))
        self.assertEqual(zona_megathrust(-9.0, 110.5), 'Megathrust Jawa Timur')

    def test_popup_lines_match_template_balai_wording(self):
        from gempa.faults import sumber_terdekat_baris
        lines = sumber_terdekat_baris('-2.66', 139.50, 49)
        self.assertTrue(lines[0].startswith('Sesar Mamberamo (segmen Mawe) · sesar geser mengiri, Mmaks 7.5 · ±'))
        self.assertEqual(lines[1], 'Di atas zona sumber Megathrust Papua')
        self.assertEqual(sumber_terdekat_baris(-8.5, 138.0), ['Tidak ada sesar aktif PuSGeN dalam 150 km'])
        self.assertIn('lempeng menunjam', sumber_terdekat_baris(-4.5, 136.9, 120)[-1])
        self.assertEqual(sumber_terdekat_baris('', None), [])
        # episenter (skenario) tepat di jalur sesar: bukan "±1 km"
        self.assertEqual(sumber_terdekat_baris(-4.814, 140.640, 10)[0],
                         'Sesar Yumakot · sesar geser mengiri, Mmaks 7.4 · di jalur sesar')

    def test_public_maps_carry_nearest_source_in_popup_data(self):
        import json as _json
        from django.utils import timezone as _tz
        from qc_review.models import Event as QCEvent
        QCEvent.objects.create(public_id='bmg2026popup', origin_time=_tz.now() - datetime.timedelta(hours=1),
                               latitude=-2.66, longitude=139.50, depth_km=49, magnitude=4.2, region='Papua')
        for url in ('/', '/gempa/'):
            resp = self.client.get(url)
            events = _json.loads(resp.context['events_json'])
            self.assertTrue(events[0]['sumber'][0].startswith('Sesar Mamberamo'), url)
            self.assertContains(resp, 'Sumber Gempa Terdekat')

    def test_names(self):
        self.assertEqual(nama_struktur('Sorong Fault'), 'Sesar Sorong')
        self.assertEqual(nama_struktur('Manokwari Thurst'), 'Sesar Naik Manokwari')      # salah ketik di sumber
        self.assertEqual(nama_struktur('Papua Fold Thurst Belt'), 'Sabuk Lipatan-Anjakan Papua')
        self.assertEqual(nama_struktur('North Buru Fault'), 'Sesar Buru Utara')
        self.assertEqual(nama_struktur('Aru Trough'), 'Palung Aru')
        self.assertEqual(nama_struktur('Mamberamo'), 'Sesar Mamberamo')
        self.assertEqual(nama_megathrust('Megathrust Western Java'), 'Megathrust Jawa Barat')

    def test_template_balai_shows_the_hint(self):
        staff = User.objects.create_user('sumber_probe', password='pass12345', is_staff=True)
        staff.groups.add(Group.objects.get(name=ANGKASA_GROUP))
        self.client.force_login(staff)
        event = make_event(Gempa, event_id='ev-sumber', lintang='-2.66', bujur='139.50', depth=49)
        body = self.client.get(reverse('gempa_admin:gempa-template-balai', args=[event.pk])).content.decode()
        self.assertIn('Sumber terdekat: <b>Sesar Mamberamo</b> (segmen Mawe)', body)
        self.assertIn('Di atas zona sumber <b>Megathrust Papua</b>', body)
        self.assertIn('Zona Waktu', body)


class PusgenLayerSymbolTest(TestCase):
    """Sesar naik/turun dan palung membawa 'gigi' (sisi hanging wall / lempeng atas di kiri garis)."""

    def test_teeth_flags(self):
        from gempa.faults import _read_js
        static = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'static' / 'gjson'
        faults = _read_js(static / 'indofaults.js')['features']
        self.assertEqual(sum(1 for f in faults if f['properties'].get('gigi')), 192)
        self.assertFalse(any(f['properties'].get('gigi') for f in faults if f['properties']['tipe'] == 'geser'))
        on_trench = sorted(f['properties']['segmen'] for f in faults if f['properties'].get('palung'))
        self.assertEqual(on_trench, ['North Papua Thrust East', 'North Papua Thrust West'])   # gigi dari palung saja
        trench = _read_js(static / 'subduksi.js')['features']
        self.assertTrue(all(f['properties'].get('gigi') and f['properties']['tipe'] == 'subduksi' for f in trench))

    def test_papua_trench_teeth_face_south(self):
        """Palung Papua: lempeng atas (Papua) di selatan, jadi di kiri arah garis (garis berjalan ke barat)."""
        from gempa.faults import _read_js
        static = pathlib.Path(settings.BASE_DIR) / 'gempa' / 'static' / 'gjson'
        papua = next(f for f in _read_js(static / 'subduksi.js')['features'] if f['properties']['nama'] == 'Papua')
        coords = papua['geometry']['coordinates']
        self.assertGreater(coords[0][0], coords[-1][0])

    def test_template_balai_loads_the_symbol_layer(self):
        staff = User.objects.create_user('gigi_probe', password='pass12345', is_staff=True)
        staff.groups.add(Group.objects.get(name=ANGKASA_GROUP))
        self.client.force_login(staff)
        event = make_event(Gempa, event_id='ev-gigi')
        body = self.client.get(reverse('gempa_admin:gempa-template-balai', args=[event.pk])).content.decode()
        self.assertIn('js/pusgen_layer.js?v=', body)
        self.assertIn('L.pusgenLayer(indoFaults', body)
        self.assertIn('L.pusgenLayer(subDuksi', body)


class TerdampakTest(TestCase):
    """Kolom terdampak yang diisi lewat Edit harus tampil di template Peta/SMS/Press, walaupun centang
    Terasa belum dicentang (kasus JAY: terdampak diisi, terasa tertinggal False)."""

    def setUp(self):
        self.admin = User.objects.create_superuser('root', 'r@example.com', 'pass12345')
        self.client.force_login(self.admin)

    def test_template_menampilkan_terdampak_tanpa_centang(self):
        jay = make_event(Gempa, terasa=False, terdampak='II-III MMI di Manokwari')
        pgr = make_event(Balaigempa, terasa=False, terdampak='III MMI Sarmi')
        for url, teks in ((reverse('gempa_admin:gempa-template-balai', args=[jay.pk]), 'II-III MMI di Manokwari'),
                          (reverse('gempa_admin:gempa-template-balai', args=[jay.pk]) + '?gfz=1', 'II-III MMI di Manokwari'),
                          (reverse('gempa_admin:gempa-press', args=[jay.pk]), 'DIRASAKAN DI II-III MMI di Manokwari'),
                          (reverse('gempa_admin:balaigempa-sms', args=[pgr.pk]), 'III MMI Sarmi')):
            self.assertContains(self.client.get(url), teks, msg_prefix=url)

    def test_tanpa_terdampak_tidak_ada_teks_tambahan(self):
        jay = make_event(Gempa, terasa=False, terdampak='')
        html = self.client.get(reverse('gempa_admin:gempa-template-balai', args=[jay.pk])).content.decode()
        self.assertIn('Kedlmn:10 Km ::BMKG-JAY', html)

    def test_edit_mengisi_terdampak_menyalakan_terasa(self):
        from .admin import GempaAdmin
        from django.test import RequestFactory
        jay = make_event(Gempa, terasa=False)
        jay.terdampak = 'II MMI Jayapura'
        ma = GempaAdmin(Gempa, gempa_admin_site)
        req = RequestFactory().post('/'); req.user = self.admin
        form = type('F', (), {'cleaned_data': {}})()
        ma.save_model(req, jay, form, True)
        jay.refresh_from_db()
        self.assertTrue(jay.terasa)
        jay.terdampak = ''                  # mengosongkan terdampak tidak menghapus centang yang sudah ada
        ma.save_model(req, jay, form, True)
        jay.refresh_from_db()
        self.assertTrue(jay.terasa)

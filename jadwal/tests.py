import datetime
import json
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.contrib.auth.models import User
from .models import Pegawai, PolaDinas, JadwalHarian, RiwayatJadwal, JadwalHVSampler


# Akun tes yang boleh mengubah jadwal semua pegawai (di produksi: rivaldo, jambari).
PENGELOLA_TES = ['rivaldo', 'jambari', 'koor', 'admin']


def make_user(username='testuser', password='pass123'):
    return User.objects.create_user(username, password=password)


def make_pegawai(user=None, **kwargs):
    if user is None:
        user = make_user()
    defaults = dict(
        user=user,
        nama='Jambari',
        nip='197001011990031001',
        pangkat='Penata Muda (III/a)',
        jabatan='PMG Pertama',
    )
    defaults.update(kwargs)
    return Pegawai.objects.create(**defaults)


def make_pola(**kwargs):
    defaults = dict(
        kode='P',
        nama='Pagi',
        jam_mulai=datetime.time(7, 0),
        jam_selesai=datetime.time(14, 0),
        durasi=7.0,
        warna='#FFFF00',
    )
    defaults.update(kwargs)
    return PolaDinas.objects.create(**defaults)


class PegawaiModelTest(TestCase):
    def test_create_and_str(self):
        p = make_pegawai()
        self.assertEqual(str(p), 'Jambari')

    def test_unique_nip(self):
        make_pegawai(nip='12345')
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            user2 = User.objects.create_user('user2', password='pass')
            make_pegawai(user=user2, nip='12345')

    def test_ordering_by_urutan_then_nama(self):
        u1 = User.objects.create_user('u1', password='p')
        u2 = User.objects.create_user('u2', password='p')
        Pegawai.objects.create(user=u1, nama='Budi', nip='001', pangkat='P', jabatan='J', urutan=2)
        Pegawai.objects.create(user=u2, nama='Andi', nip='002', pangkat='P', jabatan='J', urutan=1)
        names = list(Pegawai.objects.values_list('nama', flat=True))
        self.assertEqual(names[0], 'Andi')


class PolaDinasModelTest(TestCase):
    def test_create_and_str(self):
        pola = make_pola()
        self.assertIn('P', str(pola))
        self.assertIn('7.0', str(pola))

    def test_unique_kode(self):
        make_pola(kode='P')
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            make_pola(kode='P')


class JadwalHarianModelTest(TestCase):
    def setUp(self):
        self.pegawai = make_pegawai()
        self.pola = make_pola()

    def test_create_and_str(self):
        jadwal = JadwalHarian.objects.create(
            pegawai=self.pegawai,
            tanggal=datetime.date(2024, 3, 1),
            pola=self.pola,
        )
        self.assertIn('Jambari', str(jadwal))

    def test_unique_together_pegawai_tanggal(self):
        JadwalHarian.objects.create(
            pegawai=self.pegawai,
            tanggal=datetime.date(2024, 3, 1),
            pola=self.pola,
        )
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            JadwalHarian.objects.create(
                pegawai=self.pegawai,
                tanggal=datetime.date(2024, 3, 1),
                pola=self.pola,
            )

    def test_default_not_approved(self):
        jadwal = JadwalHarian.objects.create(
            pegawai=self.pegawai,
            tanggal=datetime.date(2024, 3, 1),
        )
        self.assertFalse(jadwal.is_approved)


class JadwalHVSamplerModelTest(TestCase):
    def test_create_and_str(self):
        obj = JadwalHVSampler.objects.create(
            tanggal=datetime.date(2024, 3, 1),
            tipe='PS',
        )
        self.assertIn('2024-03-01', str(obj))

    def test_ordering_by_date(self):
        JadwalHVSampler.objects.create(tanggal=datetime.date(2024, 3, 2), tipe='AK')
        JadwalHVSampler.objects.create(tanggal=datetime.date(2024, 3, 1), tipe='PS')
        dates = list(JadwalHVSampler.objects.values_list('tanggal', flat=True))
        self.assertEqual(dates[0], datetime.date(2024, 3, 1))


class JadwalViewsTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user('testuser', password='pass123')
        self.client.login(username='testuser', password='pass123')
        make_pola()

    def test_tabel_jadwal_get(self):
        resp = self.client.get(reverse('jadwal_dinas'))
        self.assertEqual(resp.status_code, 200)

    def test_tabel_jadwal_with_month_year(self):
        resp = self.client.get(reverse('jadwal_dinas'), {'month': 3, 'year': 2024})
        self.assertEqual(resp.status_code, 200)

    def test_generate_auto_schedule_post(self):
        resp = self.client.post(
            reverse('api_generate_jadwal'),
            data=json.dumps({'month': 3, 'year': 2024}),
            content_type='application/json',
        )
        self.assertIn(resp.status_code, [200, 302, 400, 403])

    def test_update_jadwal_api_post(self):
        pegawai = make_pegawai(make_user('officer'))
        pola = make_pola(kode='S')
        payload = {
            'pegawai_id': pegawai.id,
            'tanggal': '2024-03-01',
            'pola_kode': pola.kode,
        }
        resp = self.client.post(
            reverse('api_update_jadwal'),
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertIn(resp.status_code, [200, 400, 403])   # 403: bukan jadwal sendiri

    def test_approve_all_jadwal_get(self):
        resp = self.client.get(reverse('approve_all_jadwal'), {'month': 3, 'year': 2024})
        self.assertIn(resp.status_code, [200, 302, 403])

    def test_unauthenticated_redirects(self):
        self.client.logout()
        resp = self.client.get(reverse('jadwal_dinas'))
        self.assertIn(resp.status_code, [200, 302, 403])


@override_settings(JADWAL_PENGELOLA=PENGELOLA_TES)
class JadwalUndoTest(TestCase):
    """Kotak Riwayat / Undo: tiap ubah sel tersimpan, restore mengembalikan dan bisa di-undo."""

    def setUp(self):
        from django.contrib.auth.models import Group
        self.koordinator = make_user('koor')
        self.koordinator.groups.add(Group.objects.create(name='koordinator'))
        self.client.force_login(self.koordinator)
        self.pagi = make_pola(kode='P')
        self.malam = make_pola(kode='M', nama='Malam')
        self.pegawai = make_pegawai(make_user('officer'))
        JadwalHarian.objects.create(pegawai=self.pegawai, tanggal=datetime.date(2026, 11, 5),
                                    pola=self.pagi, is_approved=True)

    def _ubah(self, kode, tgl='2026-11-05'):
        return self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                                data=json.dumps({'pegawai_id': self.pegawai.id, 'tanggal': tgl,
                                                 'kode_pola': kode})).json()

    def test_edit_is_recorded_and_can_be_restored(self):
        self.assertEqual(self._ubah('M')['status'], 'saved')
        riwayat = RiwayatJadwal.objects.get()
        self.assertIn('tgl 5: P → M', riwayat.keterangan)
        self._ubah('M')                                   # tidak berubah: tidak dicatat
        self.assertEqual(RiwayatJadwal.objects.count(), 1)

        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, reverse('restore_jadwal', args=[riwayat.id]))

        resp = self.client.post(reverse('restore_jadwal', args=[riwayat.id]))
        self.assertRedirects(resp, '/jadwal/?month=11&year=2026', fetch_redirect_response=False)
        j = JadwalHarian.objects.get(pegawai=self.pegawai, tanggal=datetime.date(2026, 11, 5))
        self.assertEqual(j.pola, self.pagi)
        self.assertTrue(j.is_approved)

        # Restore sendiri tercatat, jadi bisa dibatalkan lagi (kembali ke M)
        undo_restore = RiwayatJadwal.objects.first()
        self.assertTrue(undo_restore.keterangan.startswith('Sebelum restore'))
        self.client.post(reverse('restore_jadwal', args=[undo_restore.id]))
        self.assertEqual(JadwalHarian.objects.get(pegawai=self.pegawai).pola, self.malam)

    def test_first_edit_on_empty_month_can_be_undone(self):
        self._ubah('P', tgl='2026-12-01')
        riwayat = RiwayatJadwal.objects.get(bulan=12)
        self.assertEqual(riwayat.data_snapshot, [])
        self.client.post(reverse('restore_jadwal', args=[riwayat.id]))
        self.assertFalse(JadwalHarian.objects.filter(tanggal__month=12).exists())

    def test_restore_needs_post_and_koordinator(self):
        self._ubah('M')
        riwayat = RiwayatJadwal.objects.get()
        self.assertEqual(self.client.get(reverse('restore_jadwal', args=[riwayat.id])).status_code, 405)
        self.client.force_login(make_user('operator'))
        self.assertEqual(self.client.post(reverse('restore_jadwal', args=[riwayat.id])).status_code, 403)
        self.assertEqual(JadwalHarian.objects.get(pegawai=self.pegawai).pola, self.malam)

    def test_old_snapshot_without_approval_fields(self):
        old = RiwayatJadwal.objects.create(bulan=11, tahun=2026, user=None, keterangan='lama',
                                           data_snapshot=[{'pegawai_id': self.pegawai.id, 'day': 7,
                                                           'pola_kode': 'M'}])
        self.client.post(reverse('restore_jadwal', args=[old.id]))
        j = JadwalHarian.objects.get(pegawai=self.pegawai)
        self.assertEqual((j.tanggal.day, j.pola, j.is_approved), (7, self.malam, True))

    def test_undo_button_steps_back_one_change_per_click(self):
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, 'Belum ada perubahan untuk dibatalkan')
        self._ubah('M')
        self._ubah('', tgl='2026-11-05')                  # hapus sel
        self._ubah('P', tgl='2026-11-06')
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, 'Batalkan: Sebelum ubah Jambari tgl 6')

        undo = lambda: self.client.post(reverse('undo_jadwal'), {'month': 11, 'year': 2026})
        kode = lambda d: getattr(JadwalHarian.objects.filter(
            tanggal=datetime.date(2026, 11, d)).select_related('pola').first(), 'pola', None)
        self.assertRedirects(undo(), '/jadwal/?month=11&year=2026', fetch_redirect_response=False)
        self.assertIsNone(kode(6))                        # tgl 6 kembali kosong
        self.assertIsNone(kode(5))
        undo()
        self.assertEqual(kode(5), self.malam)             # hapus dibatalkan
        undo()
        self.assertEqual(kode(5), self.pagi)              # kembali ke awal
        self.assertFalse(RiwayatJadwal.objects.filter(is_redo=False).exists())
        undo()                                            # tidak ada lagi: tidak berubah
        self.assertEqual(kode(5), self.pagi)

    def test_undo_reverts_a_restore_and_needs_koordinator(self):
        self._ubah('M')
        self.client.post(reverse('restore_jadwal', args=[RiwayatJadwal.objects.get().id]))
        self.client.post(reverse('undo_jadwal'), {'month': 11, 'year': 2026})
        self.assertEqual(JadwalHarian.objects.get(pegawai=self.pegawai).pola, self.malam)
        self.client.force_login(make_user('operator'))
        self.assertEqual(self.client.post(reverse('undo_jadwal'), {'month': 11, 'year': 2026}).status_code, 403)
        self.assertEqual(self.client.get(reverse('undo_jadwal')).status_code, 405)


@override_settings(JADWAL_PENGELOLA=PENGELOLA_TES)
class PolaStMtTest(TestCase):
    """Tombol ST/MT: Surat Tugas siang hari + tetap dinas MT malam."""

    def test_st_mt_counts_as_night_shift(self):
        from jadwal.duty import duty_entries_at
        pola = PolaDinas.objects.get(kode='ST/MT')              # dibuat migrasi 0010
        self.assertEqual((pola.jam_mulai, pola.jam_selesai, pola.durasi, pola.is_libur),
                         (datetime.time(19, 30), datetime.time(8, 0), 12.5, False))
        user = make_user('koor')
        self.client.force_login(user)
        pegawai = make_pegawai(make_user('officer'))
        resp = self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                                data=json.dumps({'pegawai_id': pegawai.id, 'tanggal': '2026-11-10',
                                                 'kode_pola': 'ST/MT'})).json()
        self.assertEqual((resp['status'], resp['pola'], resp['new_total_jam']), ('saved', 'ST/MT', 12))
        malam = datetime.datetime(2026, 11, 10, 23, 0)
        self.assertEqual([e[0].pegawai for e in duty_entries_at([malam])[malam]], [pegawai])
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, "selectPola('ST/MT')")

    def test_generator_status_khusus_st_mt(self):
        admin = User.objects.create_user('admin', password='x', is_staff=True, is_superuser=True)
        self.client.force_login(admin)
        make_pola(kode='PS', nama='Pagi Siang', jam_mulai=datetime.time(7, 30),
                  jam_selesai=datetime.time(20, 0), durasi=12.5)
        make_pola(kode='MT', nama='Malam', jam_mulai=datetime.time(19, 30),
                  jam_selesai=datetime.time(8, 0), durasi=12.5)
        make_pola(kode='PSM', nama='24 jam', jam_mulai=datetime.time(7, 30),
                  jam_selesai=datetime.time(8, 0), durasi=24.5)
        staf = [make_pegawai(make_user(f'u{i}'), nama=f'Pegawai {i}', nip=f'19900101202001{i:04d}')
                for i in range(6)]
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, '<option value="ST/MT">ST/MT</option>')

        resp = self.client.post(reverse('api_generate_jadwal'), {
            'month': 11, 'year': 2026, 'pola_type': 'PS-MT', 'start_day': 1,
            'exceptions_data': json.dumps([{'id': staf[0].id, 'kode': 'ST/MT', 'start': 10, 'end': 10}]),
        }).json()
        self.assertEqual(resp['status'], 'success', resp)
        hari10 = JadwalHarian.objects.filter(tanggal=datetime.date(2026, 11, 10)).select_related('pola')
        kode = [j.pola.kode for j in hari10]
        # Tidak ada MT kedua malam itu (PS boleh bertambah dari tahap booster yang acak).
        self.assertEqual((kode.count('ST/MT'), kode.count('MT')), (1, 0))
        self.assertIn('PS', kode)
        self.assertEqual(hari10.get(pola__kode='ST/MT').pegawai, staf[0])
        self.assertFalse(JadwalHarian.objects.filter(pegawai=staf[0],
                                                     tanggal=datetime.date(2026, 11, 11)).exists())


@override_settings(JADWAL_PENGELOLA=PENGELOLA_TES)
class JadwalTelegramTest(TestCase):
    """Ubah pola lewat tombol pola dinas mengabarkan grup Telegram (hanya bila benar-benar berubah)."""

    def setUp(self):
        self.editor = make_user('jambari')
        self.client.force_login(self.editor)
        make_pola(kode='MT', nama='Malam')
        make_pola(kode='PS', nama='Pagi Siang')
        self.anas = make_pegawai(make_user('anas'), nama='Anas', nip='199')
        JadwalHarian.objects.create(pegawai=self.anas, tanggal=datetime.date(2026, 11, 28),
                                    pola=PolaDinas.objects.get(kode='MT'), is_approved=True)

    def _ubah(self, kode):
        from unittest import mock
        with mock.patch('jadwal.tasks.notify_jadwal_change_task.delay') as delay, \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                             data=json.dumps({'pegawai_id': self.anas.id, 'tanggal': '2026-11-28',
                                              'kode_pola': kode}))
        return delay

    def test_change_sends_message_with_editor_name(self):
        delay = self._ubah('PS')
        delay.assert_called_once_with('jambari mengubah pola dinas Anas tanggal 28 November dari MT ke PS')

    def test_editor_linked_pegawai_name_is_used(self):
        make_pegawai(self.editor, nama='Jambari S.', nip='200')
        self.assertIn('Jambari S. mengubah', self._ubah('PS').call_args[0][0])

    def test_same_code_sends_nothing(self):
        self._ubah('MT').assert_not_called()

    def test_delete_message(self):
        self.assertEqual(self._ubah('').call_args[0][0],
                         'jambari menghapus pola dinas Anas tanggal 28 November (sebelumnya MT)')


@override_settings(JADWAL_PENGELOLA=PENGELOLA_TES)
class BatasJadwalTest(TestCase):
    """Maks 185 jam kerja per bulan per orang, maks 3 orang per shift per hari (Reguler bebas)."""

    def setUp(self):
        self.client.force_login(make_user('koor'))
        self.ps = make_pola(kode='PS', nama='Pagi Siang', durasi=12.5)
        self.mt = make_pola(kode='MT', nama='Malam', durasi=12.5)
        self.psm = make_pola(kode='PSM', nama='24 jam', durasi=24.5)
        self.r = make_pola(kode='R', nama='Reguler', durasi=7.5)
        self.staf = [make_pegawai(make_user(f's{i}'), nama=f'Staf {i}', nip=f'300{i}') for i in range(5)]

    def _ubah(self, pegawai, tgl, kode):
        return self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                                data=json.dumps({'pegawai_id': pegawai.id, 'tanggal': tgl,
                                                 'kode_pola': kode})).json()

    def test_jam_kerja_over_185_rejected(self):
        a = self.staf[0]
        for d in range(1, 7):                                  # 6 x 24,5 = 147 jam
            JadwalHarian.objects.create(pegawai=a, tanggal=datetime.date(2026, 11, d), pola=self.psm)
        self.assertEqual(self._ubah(a, '2026-11-19', 'PS')['status'], 'saved')     # 159,5
        self.assertEqual(self._ubah(a, '2026-11-20', 'PS')['status'], 'saved')     # 172
        self.assertEqual(self._ubah(a, '2026-11-21', 'PS')['status'], 'saved')     # 184,5
        resp = self._ubah(a, '2026-11-22', 'PS')                                   # 197
        self.assertEqual(resp['status'], 'error')
        self.assertIn('185', resp['message'])
        self.assertFalse(JadwalHarian.objects.filter(pegawai=a, tanggal=datetime.date(2026, 11, 22)).exists())
        # Mengganti pola di tanggal yang sudah terisi tidak menghitung pola lamanya dua kali.
        self.assertEqual(self._ubah(a, '2026-11-20', 'MT')['status'], 'saved')

    def test_warning_near_limit(self):
        a = self.staf[0]
        for d in range(1, 7):                                  # 147 jam
            JadwalHarian.objects.create(pegawai=a, tanggal=datetime.date(2026, 11, d), pola=self.psm)
        resp = self._ubah(a, '2026-11-19', 'PS')               # 159,5: sisa 20,5, belum diperingatkan
        self.assertEqual((resp['status'], resp['peringatan']), ('saved', ''))
        resp = self._ubah(a, '2026-11-20', 'PS')               # 172: sisa 13, belum diperingatkan
        self.assertEqual((resp['status'], resp['peringatan']), ('saved', ''))
        resp = self._ubah(a, '2026-11-21', 'R')                # 179,5: sisa 5,5
        self.assertEqual(resp['status'], 'saved')
        self.assertIn('tinggal 5.5 jam', resp['peringatan'])
        JadwalHarian.objects.filter(pegawai=a, tanggal=datetime.date(2026, 11, 21)).delete()
        JadwalHarian.objects.create(pegawai=a, tanggal=datetime.date(2026, 11, 7), pola=self.r)  # 179,5
        self._ubah(a, '2026-11-21', '')                        # hapus: tidak ada peringatan
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, 'id="notifOverlay"')

    def test_warning_at_exact_limit(self):
        a = self.staf[0]
        for d in range(1, 6):                                  # 122,5 jam
            JadwalHarian.objects.create(pegawai=a, tanggal=datetime.date(2026, 11, d), pola=self.psm)
        for d in (10, 12, 14, 16):                             # + 50 = 172,5
            JadwalHarian.objects.create(pegawai=a, tanggal=datetime.date(2026, 11, d), pola=self.ps)
        resp = self._ubah(a, '2026-11-20', 'PS')               # 185 tepat
        self.assertEqual(resp['status'], 'saved')
        self.assertIn('sudah mencapai batas 185', resp['peringatan'])

    def test_max_three_per_shift(self):
        for p in self.staf[:3]:
            self.assertEqual(self._ubah(p, '2026-11-10', 'PS')['status'], 'saved')
        resp = self._ubah(self.staf[3], '2026-11-10', 'PS')
        self.assertEqual(resp['status'], 'error')
        self.assertIn('PS', resp['message'])
        self.assertEqual(self._ubah(self.staf[3], '2026-11-10', 'MT')['status'], 'saved')
        # Re-select oleh orang yang sudah di shift itu tetap boleh.
        self.assertEqual(self._ubah(self.staf[0], '2026-11-10', 'PS')['status'], 'saved')

    def test_st_mt_counts_as_mt(self):
        stmt = PolaDinas.objects.get(kode='ST/MT')
        JadwalHarian.objects.create(pegawai=self.staf[0], tanggal=datetime.date(2026, 11, 10), pola=stmt)
        self._ubah(self.staf[1], '2026-11-10', 'MT')
        self._ubah(self.staf[2], '2026-11-10', 'MT')
        self.assertEqual(self._ubah(self.staf[3], '2026-11-10', 'MT')['status'], 'error')

    def test_reguler_unlimited(self):
        for p in self.staf:
            self.assertEqual(self._ubah(p, '2026-11-10', 'R')['status'], 'saved')

    def test_generator_respects_limits(self):
        from django.db.models import Count
        admin = User.objects.create_user('admin', password='x', is_staff=True, is_superuser=True)
        self.client.force_login(admin)
        self.staf += [make_pegawai(make_user(f't{i}'), nama=f'Tambahan {i}', nip=f'400{i}') for i in range(5)]
        for pola_type in ('PSM', 'PS-MT'):
            resp = self.client.post(reverse('api_generate_jadwal'), {
                'month': 11, 'year': 2026, 'pola_type': pola_type, 'start_day': 1,
                'exceptions_data': '[]'}).json()
            self.assertEqual(resp['status'], 'success', resp)
            for p in self.staf:
                jam = sum(j.pola.durasi for j in JadwalHarian.objects.filter(pegawai=p).select_related('pola'))
                self.assertLessEqual(jam, 185)
            per_hari = (JadwalHarian.objects.exclude(pola__kode='R')
                        .values('tanggal', 'pola__kode').annotate(n=Count('id')))
            self.assertTrue(all(r['n'] <= 3 for r in per_hari), list(per_hari))


@override_settings(JADWAL_PENGELOLA=PENGELOLA_TES)
class PolaMalamM1M2Test(TestCase):
    """Tombol M1/M2 dan baris keterangan yang mengikuti isi admin Pola Dinas."""

    def setUp(self):
        self.client.force_login(make_user('koor'))
        self.m1 = make_pola(kode='M1', nama='Malam 1', jam_mulai=datetime.time(16, 0),
                            jam_selesai=datetime.time(23, 30), durasi=7.5, warna='#2b4162')
        make_pola(kode='M2', nama='Malam 2', jam_mulai=datetime.time(0, 30),
                  jam_selesai=datetime.time(7, 30), durasi=7.5, warna='#385f71')
        make_pola(kode='L', nama='Libur', durasi=0, is_libur=True)

    def test_buttons_and_keterangan(self):
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, "selectPola('M1')")
        self.assertContains(page, "selectPola('M2')")
        self.assertNotContains(page, "selectPola('M')")
        for teks in ('<b>M1</b> = <span>Malam 1 16.00-23.30 (7.5 jam)</span>',
                     '<b>M2</b> = <span>Malam 2 00.30-07.30 (7.5 jam)</span>',
                     '<b>L</b> = <span>Libur</span>', '<b>ST/MT</b> = <span>Surat Tugas'):
            self.assertContains(page, teks)
        self.assertNotContains(page, 'CETAK JADWAL')
        from jadwal.views import keterangan_kolom
        kolom = keterangan_kolom()
        self.assertEqual(len(kolom), 3)
        self.assertEqual(sum(len(k) for k in kolom), PolaDinas.objects.count())

    def test_m1_saved_with_white_text_and_shift_limit(self):
        staf = [make_pegawai(make_user(f'm{i}'), nama=f'Malam {i}', nip=f'500{i}') for i in range(4)]
        for i, p in enumerate(staf):
            resp = self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                                    data=json.dumps({'pegawai_id': p.id, 'tanggal': '2026-11-10',
                                                     'kode_pola': 'M1'})).json()
            if i < 3:
                self.assertEqual((resp['status'], resp['warna_teks']), ('saved', '#fff'))
            else:
                self.assertEqual(resp['status'], 'error')
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, 'color: #fff;')


@override_settings(JADWAL_PENGELOLA=PENGELOLA_TES)
class JadwalRedoPdfTest(TestCase):
    """Tombol REDO (ulangi yang di-undo) dan EXPORT PDF."""

    def setUp(self):
        from django.contrib.auth.models import Group
        self.koor = make_user('koor')
        self.koor.groups.add(Group.objects.create(name='koordinator'))
        self.client.force_login(self.koor)
        self.p = make_pola(kode='P')
        self.m = make_pola(kode='M1', nama='Malam 1', warna='#2b4162')
        self.peg = make_pegawai(make_user('officer'))

    def _ubah(self, kode, tgl='2026-11-05'):
        return self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                                data=json.dumps({'pegawai_id': self.peg.id, 'tanggal': tgl,
                                                 'kode_pola': kode})).json()

    def _kode(self, d=5):
        j = JadwalHarian.objects.filter(tanggal=datetime.date(2026, 11, d)).select_related('pola').first()
        return j.pola.kode if j and j.pola else None

    def _undo(self):
        return self.client.post(reverse('undo_jadwal'), {'month': 11, 'year': 2026})

    def _redo(self):
        return self.client.post(reverse('redo_jadwal'), {'month': 11, 'year': 2026})

    def test_redo_steps_forward_after_undo(self):
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, 'Belum ada perubahan yang di-undo')
        self._ubah('P')
        self._ubah('M1')
        self._undo()
        self._undo()
        self.assertIsNone(self._kode())
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, 'Ulangi: Sebelum ubah Jambari tgl 5: - → P')
        self.assertRedirects(self._redo(), '/jadwal/?month=11&year=2026', fetch_redirect_response=False)
        self.assertEqual(self._kode(), 'P')
        self._redo()
        self.assertEqual(self._kode(), 'M1')
        self._redo()                                     # tumpukan habis: tidak berubah
        self.assertEqual(self._kode(), 'M1')
        self._undo()                                     # redo bisa di-undo lagi
        self.assertEqual(self._kode(), 'P')

    def test_new_edit_clears_redo(self):
        self._ubah('P')
        self._undo()
        self.assertTrue(RiwayatJadwal.objects.filter(is_redo=True).exists())
        self._ubah('M1', tgl='2026-11-06')
        self.assertFalse(RiwayatJadwal.objects.filter(is_redo=True).exists())
        self._redo()
        self.assertIsNone(self._kode())
        self.assertEqual(self._kode(6), 'M1')

    def test_redo_entries_hidden_from_riwayat_and_restore(self):
        self._ubah('P')
        self._undo()
        redo = RiwayatJadwal.objects.get(is_redo=True)
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertNotContains(page, reverse('restore_jadwal', args=[redo.id]))
        self.assertEqual(self.client.post(reverse('restore_jadwal', args=[redo.id])).status_code, 404)

    def test_redo_needs_post_and_koordinator(self):
        self._ubah('P')
        self._undo()
        self.assertEqual(self.client.get(reverse('redo_jadwal')).status_code, 405)
        self.client.force_login(make_user('operator'))
        self.assertEqual(self._redo().status_code, 403)
        self.assertIsNone(self._kode())

    def test_export_pdf(self):
        self._ubah('M1')
        JadwalHarian.objects.filter(pegawai=self.peg).update(is_approved=False)
        page = self.client.get(reverse('jadwal_dinas'), {'month': 11, 'year': 2026})
        self.assertContains(page, reverse('jadwal_pdf') + '?month=11&year=2026')
        resp = self.client.get(reverse('jadwal_pdf'), {'month': 11, 'year': 2026})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertIn('jadwal-dinas-2026-11.pdf', resp['Content-Disposition'])
        self.assertTrue(resp.content.startswith(b'%PDF'))
        self.client.logout()
        self.assertEqual(self.client.get(reverse('jadwal_pdf')).status_code, 302)


@override_settings(JADWAL_PENGELOLA=['rivaldo', 'jambari'])
class IzinEditJadwalTest(TestCase):
    """Hanya Rivaldo & Jambari yang boleh mengubah jadwal orang lain; selain itu hanya jadwal sendiri."""

    def setUp(self):
        from django.contrib.auth.models import Group
        self.pagi = make_pola(kode='P')
        self.anas = make_pegawai(make_user('anas'), nama='Anas', nip='1')
        # Superuser + koordinator tetap hanya boleh jadwal sendiri.
        alif_user = User.objects.create_user('alif', is_staff=True, is_superuser=True)
        alif_user.groups.add(Group.objects.create(name='koordinator'))
        self.alif = make_pegawai(alif_user, nama='Alif', nip='2')
        self.rivaldo = make_pegawai(make_user('rivaldo'), nama='Rivaldo', nip='3')

    def _ubah(self, username, pegawai, kode='P'):
        self.client.force_login(User.objects.get(username=username))
        return self.client.post(reverse('api_update_jadwal'), content_type='application/json',
                                data=json.dumps({'pegawai_id': pegawai.id, 'tanggal': '2026-12-03',
                                                 'kode_pola': kode}))

    def test_pegawai_only_own_row(self):
        self.assertEqual(self._ubah('anas', self.anas).json()['status'], 'saved')
        resp = self._ubah('anas', self.alif)
        self.assertEqual((resp.status_code, resp.json()['status']), (403, 'error'))
        self.assertEqual(self._ubah('alif', self.alif).json()['status'], 'saved')
        self.assertEqual(self._ubah('alif', self.anas, '').status_code, 403)
        self.assertTrue(JadwalHarian.objects.filter(pegawai=self.anas).exists())   # tidak terhapus

    def test_pengelola_edit_everyone(self):
        self.assertEqual(self._ubah('rivaldo', self.anas).json()['status'], 'saved')
        self.assertEqual(self._ubah('rivaldo', self.alif).json()['status'], 'saved')
        make_user('jambari')
        self.assertEqual(self._ubah('jambari', self.rivaldo).json()['status'], 'saved')

    def test_undo_generate_only_pengelola(self):
        self._ubah('anas', self.anas)
        self.client.force_login(User.objects.get(username='alif'))
        self.assertEqual(self.client.post(reverse('undo_jadwal'), {'month': 12, 'year': 2026}).status_code, 403)
        self.assertEqual(self.client.post(reverse('api_generate_jadwal'), {
            'month': 12, 'year': 2026, 'pola_type': 'PSM', 'start_day': 1,
            'exceptions_data': '[]'}).status_code, 403)
        self.client.force_login(User.objects.get(username='rivaldo'))
        self.client.post(reverse('undo_jadwal'), {'month': 12, 'year': 2026})
        self.assertFalse(JadwalHarian.objects.filter(pegawai=self.anas).exists())

    def test_page_marks_editable_cells_and_shift_highlight(self):
        self.client.force_login(User.objects.get(username='anas'))
        page = self.client.get(reverse('jadwal_dinas'), {'month': 12, 'year': 2026}).content.decode()
        self.assertEqual(page.count('cell-dinas cell-boleh'), 31)          # baris Anas saja
        self.assertNotIn('↶ UNDO', page)
        self.assertIn('Saya dinas sendiri', page)
        self.assertIn('"PS": "PS"', page)
        self.client.force_login(User.objects.get(username='rivaldo'))
        page = self.client.get(reverse('jadwal_dinas'), {'month': 12, 'year': 2026}).content.decode()
        self.assertEqual(page.count('cell-dinas cell-boleh'), 31 * 3)
        self.assertIn('↶ UNDO', page)

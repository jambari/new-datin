from django.db.models import Q
import calendar
from datetime import date, datetime, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from .models import Pegawai, JadwalHarian, PolaDinas, RiwayatJadwal, Lapbul
import random
from django.http import JsonResponse, HttpResponseForbidden
from django.utils import timezone
from django.contrib.auth.models import User
from django.views.decorators.http import require_POST
from django.db import transaction
import json
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings


# ---- Batas jadwal ----------------------------------------------------------
MAX_JAM_KERJA = 185.0     # jam kerja maksimal per pegawai per bulan
PERINGATAN_SISA_JAM = 12.5   # peringatan bila sisa jam < satu shift PS/MT
MAX_PER_SHIFT = 3         # pegawai maksimal per pola shift per hari (Reguler tidak dibatasi)
# Pola shift dan kelompok hitungnya. ST/MT ikut MT karena orangnya dinas malam.
SHIFT_GROUP = {'PSM': 'PSM', 'PS': 'PS', 'MT': 'MT', 'ST/MT': 'MT', 'P': 'P', 'S': 'S', 'M': 'M',
               'M1': 'M1', 'M2': 'M2'}


def warna_teks(warna):
    """Warna huruf yang terbaca di atas latar `warna` (#rgb/#rrggbb): putih untuk latar gelap."""
    h = (warna or '').lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    try:
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return '#000'
    return '#fff' if (0.299 * r + 0.587 * g + 0.114 * b) < 140 else '#000'


def keterangan_pola():
    """Isi KETERANGAN di bawah tabel, dari semua PolaDinas di admin: [(kode, uraian), ...]."""
    bagian = []
    for p in PolaDinas.objects.order_by('id'):
        if p.is_libur or not p.durasi:
            bagian.append((p.kode, p.nama))
        else:
            bagian.append((p.kode, f"{p.nama} {p.jam_mulai:%H.%M}-{p.jam_selesai:%H.%M} ({p.durasi:g} jam)"))
    return bagian


KETERANGAN_KOLOM = 3


def keterangan_kolom(n_kolom=KETERANGAN_KOLOM):
    """Keterangan dibagi n kolom, diisi dari atas ke bawah lalu ke kolom berikutnya."""
    items = keterangan_pola()
    per_kolom = -(-len(items) // n_kolom) if items else 0
    return [items[i * per_kolom:(i + 1) * per_kolom] for i in range(n_kolom)]


def is_pengelola_jadwal(user):
    """Pengelola (settings.JADWAL_PENGELOLA) boleh mengubah jadwal siapa pun."""
    return user.is_authenticated and user.username.lower() in settings.JADWAL_PENGELOLA


def boleh_edit_jadwal(user, pegawai):
    """Pengelola boleh semua baris; pegawai lain hanya barisnya sendiri."""
    return is_pengelola_jadwal(user) or (user.is_authenticated and pegawai.user_id == user.id)


def jam_kerja_bulan(pegawai, year, month, kecuali_tanggal=None):
    """Total durasi pola pegawai dalam sebulan (sama dengan kolom Total Jam)."""
    qs = JadwalHarian.objects.filter(pegawai=pegawai, tanggal__year=year, tanggal__month=month,
                                     pola__isnull=False)
    if kecuali_tanggal:
        qs = qs.exclude(tanggal=kecuali_tanggal)
    return float(qs.aggregate(t=Sum('pola__durasi'))['t'] or 0)


def jumlah_shift(tanggal, kode, kecuali_pegawai=None):
    """Banyak pegawai pada kelompok shift `kode` di tanggal itu (0 bila bukan pola shift)."""
    grup = SHIFT_GROUP.get(kode)
    if not grup:
        return 0
    kode_grup = [k for k, g in SHIFT_GROUP.items() if g == grup]
    qs = JadwalHarian.objects.filter(tanggal=tanggal, pola__kode__in=kode_grup)
    if kecuali_pegawai:
        qs = qs.exclude(pegawai=kecuali_pegawai)
    return qs.count()


def cek_batas_jadwal(pegawai, tanggal, pola):
    """Pesan kesalahan bila memberi `pola` ke pegawai di tanggal itu melanggar batas, atau None."""
    jam = jam_kerja_bulan(pegawai, tanggal.year, tanggal.month, kecuali_tanggal=tanggal) + (pola.durasi or 0)
    if jam > MAX_JAM_KERJA:
        return (f"Jam kerja {pegawai.nama} bulan ini menjadi {jam:g} jam, "
                f"melebihi batas {MAX_JAM_KERJA:g} jam.")
    if pola.kode in SHIFT_GROUP and jumlah_shift(tanggal, pola.kode, kecuali_pegawai=pegawai) >= MAX_PER_SHIFT:
        grup = SHIFT_GROUP[pola.kode]
        return (f"Shift {grup} tanggal {tanggal.day} sudah diisi {MAX_PER_SHIFT} orang "
                f"(maksimal {MAX_PER_SHIFT}, Reguler tidak dihitung).")
    return None


def _laporan_bulan(year, month):
    """Baris tabel jadwal sebulan (dipakai halaman & PDF): (pegawai_list, laporan)."""
    _, num_days = calendar.monthrange(year, month)
    list_tanggal = range(1, num_days + 1)
    start_of_month = date(year, month, 1)
    # Ambil semua pegawai
    pegawai_list = Pegawai.objects.filter(
        Q(tanggal_keluar__isnull=True) | Q(tanggal_keluar__gte=start_of_month)
    )

    # Struktur Data untuk Tabel
    laporan = []
    
    for p in pegawai_list:
        row = {
            'pegawai': p,
            'hari': {}, # Dictionary tanggal: data
            'total_jam': 0,
            'uang_makan': 0
        }

        # Ambil jadwal pegawai ini dalam bulan terpilih
        jadwal_bulan = JadwalHarian.objects.filter(
            pegawai=p,
            tanggal__year=year,
            tanggal__month=month
        ).select_related('pola')

        # Map jadwal ke tanggal
        jadwal_map = {j.tanggal.day: j for j in jadwal_bulan}

        for tgl in list_tanggal:
            current_date = date(year, month, tgl)
            is_weekend = current_date.weekday() >= 5 # 5=Sat, 6=Sun
            
            data_sel = jadwal_map.get(tgl)
            cell_data = {'kode': '', 'warna': '#ffffff', 'is_approved': True}

            if data_sel:
                # Prioritas 1: Keterangan Lain (DL, Cuti, TB)
                cell_data['is_approved'] = data_sel.is_approved
                if data_sel.keterangan_lain:
                    if data_sel.keterangan_lain == 'TB':
                        cell_data['kode'] = 'TB'
                        cell_data['warna'] = '#cccccc' # Abu-abu
                    elif data_sel.keterangan_lain == 'DL':
                        cell_data['kode'] = 'DL'
                        cell_data['warna'] = '#ffff00' # Kuning (misal)
                    elif data_sel.keterangan_lain == 'CUTI':
                        cell_data['kode'] = 'C'
                        cell_data['warna'] = '#ffcccc'
                    # Hitung jam untuk DL? Tergantung aturan.
                    # Asumsi DL dihitung standar 7.5 jam x hari kerja
                    if data_sel.keterangan_lain == 'DL':
                        row['total_jam'] += 7.5
                
                # Prioritas 2: Pola Dinas
                elif data_sel.pola:
                    cell_data['kode'] = data_sel.pola.kode
                    cell_data['warna'] = data_sel.pola.warna
                    cell_data['teks'] = warna_teks(data_sel.pola.warna)
                    row['total_jam'] += data_sel.pola.durasi
            
            else:
                # Jika kosong
                if p.is_reguler and is_weekend:
                    cell_data['kode'] = 'L' # Libur weekend reguler
                    cell_data['warna'] = '#e0e0e0'
                else:
                    cell_data['kode'] = ''
            
            row['hari'][tgl] = cell_data

        # Hitung Uang Makan = Total Jam / 7.5
        # Menggunakan floor division (pembulatan ke bawah) atau float
        if row['total_jam'] > 0:
            row['uang_makan'] = int(row['total_jam'] / 7.5)
        
        laporan.append(row)
    return pegawai_list, laporan


@login_required
def tabel_jadwal(request):
    # Ambil parameter bulan dan tahun dari URL, atau default ke bulan ini
    today = date.today()
    try:
        selected_month = int(request.GET.get('month', today.month))
        selected_year = int(request.GET.get('year', today.year))
    except ValueError:
        selected_month = today.month
        selected_year = today.year

    # Ganti dengan Dictionary Bahasa Indonesia:
    NAMA_BULAN = {
        1: 'JANUARI', 2: 'FEBRUARI', 3: 'MARET', 4: 'APRIL',
        5: 'MEI', 6: 'JUNI', 7: 'JULI', 8: 'AGUSTUS',
        9: 'SEPTEMBER', 10: 'OKTOBER', 11: 'NOVEMBER', 12: 'DESEMBER'
    }

    month_name = NAMA_BULAN[selected_month]
    _, num_days = calendar.monthrange(selected_year, selected_month)
    list_tanggal = range(1, num_days + 1)

    pegawai_list, laporan = _laporan_bulan(selected_year, selected_month)

    history_list = RiwayatJadwal.objects.filter(
        bulan=selected_month,
        tahun=selected_year,
        is_redo=False,
    ).select_related('user')[:RIWAYAT_TAMPIL]
    redo_last = RiwayatJadwal.objects.filter(
        bulan=selected_month, tahun=selected_year, is_redo=True).order_by('-created_at', '-id').first()

    context = {
        'month': selected_month,
        'year': selected_year,
        'month_name': month_name,
        'days_range': list_tanggal,
        'laporan': laporan,
        'pegawai_all': pegawai_list,
        'today_year': today.year,
        'next_month': selected_month + 1 if selected_month < 12 else 1,
        'next_year': selected_year if selected_month < 12 else selected_year + 1,
        'prev_month': selected_month - 1 if selected_month > 1 else 12,
        'prev_year': selected_year if selected_month > 1 else selected_year - 1,
        'history_list': history_list,
        'redo_last': redo_last,
        'max_jam_kerja': MAX_JAM_KERJA,
        'keterangan_kolom': keterangan_kolom(),
        'is_pengelola': is_pengelola_jadwal(request.user),
        'pegawai_saya_id': Pegawai.objects.filter(user=request.user).values_list('id', flat=True).first(),
        'max_per_shift': MAX_PER_SHIFT,
        'shift_group_json': json.dumps(SHIFT_GROUP),
    }

    return render(request, 'jadwal/tabel_dinas.html', context)

@require_POST
@login_required
def generate_auto_schedule(request):
    if not _boleh_kelola(request.user):
        return JsonResponse({'status': 'error', 'message': 'Hanya pengelola jadwal yang bisa generate.'},
                            status=403)
    try:
        month = int(request.POST.get('month'))
        year = int(request.POST.get('year'))
        pola_type = request.POST.get('pola_type')
        start_day = int(request.POST.get('start_day', 1))
        
        exceptions_json = request.POST.get('exceptions_data', '[]')
        exceptions_list = json.loads(exceptions_json)

        MIN_JAM_KERJA = 138.0
        _, num_days = calendar.monthrange(year, month)
        days_list = list(range(start_day, num_days + 1))
        
        # Tentukan Tanggal Mulai Generate
        start_date_obj = date(year, month, start_day)
        create_backup(month, year, request.user, note=f"Backup sebelum Generate Pola {request.POST.get('pola_type')}")

        with transaction.atomic():
            # 1. BERSIHKAN JADWAL (Hanya dari tanggal start_day ke depan)
            JadwalHarian.objects.filter(
                tanggal__year=year, 
                tanggal__month=month, 
                tanggal__day__gte=start_day
            ).delete()

            # ===================================================
            # TAHAP 1: TERAPKAN EXCEPTIONS (LN/CB/TB/ST/C/ST-MT)
            # ===================================================
            for exc in exceptions_list:
                try:
                    p_id = int(exc['id'])
                    kode = exc['kode']
                    t_start = int(exc['start'])
                    t_end = int(exc['end'])
                    
                    pegawai = Pegawai.objects.get(id=p_id)
                    pola_exc = PolaDinas.objects.get(kode=kode)
                    
                    for d in range(t_start, t_end + 1):
                        if d >= start_day and d <= num_days:
                            JadwalHarian.objects.update_or_create(
                                pegawai=pegawai,
                                tanggal=date(year, month, d),
                                defaults={'pola': pola_exc}
                            )
                except: continue

            # ===================================================
            # TAHAP 2: ISI PEGAWAI REGULER (R)
            # ===================================================
            try:
                pola_reguler = PolaDinas.objects.get(kode='R')
                pegawai_reguler = Pegawai.objects.filter(is_reguler=True)
                for peg in pegawai_reguler:
                    for d in days_list:
                        tgl = date(year, month, d)
                        # Senin-Jumat & Bukan Libur Nasional (LN/CB)
                        if tgl.weekday() < 5: 
                            if not JadwalHarian.objects.filter(pegawai=peg, tanggal=tgl).exists():
                                JadwalHarian.objects.create(pegawai=peg, tanggal=tgl, pola=pola_reguler)
            except PolaDinas.DoesNotExist: pass

            # ===================================================
            # TAHAP 3: ISI PEGAWAI SHIFT (SMART LOGIC)
            # ===================================================
            pegawai_shift = list(Pegawai.objects.filter(is_reguler=False))
            if not pegawai_shift:
                 return JsonResponse({'status': 'error', 'message': 'Tidak ada pegawai shift.'})

            # A. SETUP TRACKER JAM KERJA (Saldo Awal)
            # Jam kerja yang SUDAH ada: tgl 1 s.d start_day-1, plus Status Khusus Tahap 1
            # (ST/MT = 12,5 jam dinas malam; LN/CB/TB/ST/C = 0 jam).
            jam_tracker = {p.id: 0.0 for p in pegawai_shift}

            existing = JadwalHarian.objects.filter(
                tanggal__year=year, tanggal__month=month, pegawai__is_reguler=False
            ).select_related('pola')
            
            for j in existing:
                if j.pola and j.pola.durasi: jam_tracker[j.pegawai.id] += j.pola.durasi

            # B. SETUP POLA
            pola_main = PolaDinas.objects.get(kode='PSM') if pola_type == 'PSM' else PolaDinas.objects.get(kode='PS')
            pola_sec = PolaDinas.objects.get(kode='MT') if pola_type == 'PS-MT' else None

            # C. LOOPING HARI (ALGORITMA UTAMA)
            for day in days_list:
                current_date = date(year, month, day)
                yesterday = current_date - timedelta(days=1)
                
                # C.1: CEK SIAPA YANG DINAS KEMARIN (Termasuk Lintas Bulan)
                # Query DB untuk melihat jadwal kemarin
                jadwal_kemarin = JadwalHarian.objects.filter(tanggal=yesterday).values_list('pegawai_id', flat=True)
                # Ubah ke set agar pencarian cepat
                id_petugas_kemarin = set(jadwal_kemarin) 

                # C.2: CARI KANDIDAT YANG ELIGIBLE (MEMENUHI SYARAT)
                candidates = []
                for p in pegawai_shift:
                    # Syarat 1: Tidak sedang Cuti/TB/ST hari ini (Cek Exception Tahap 1)
                    is_busy_today = JadwalHarian.objects.filter(pegawai=p, tanggal=current_date).exists()
                    
                    # Syarat 2: TIDAK DINAS KEMARIN (Aturan Istirahat)
                    worked_yesterday = p.id in id_petugas_kemarin
                    
                    # Syarat 3: tidak melewati batas jam kerja bulanan
                    within_max = jam_tracker[p.id] + (pola_main.durasi or 0) <= MAX_JAM_KERJA

                    if not is_busy_today and not worked_yesterday and within_max:
                        # Masukkan ke daftar kandidat beserta jam kerjanya saat ini
                        candidates.append({
                            'pegawai': p,
                            'current_hours': jam_tracker[p.id]
                        })

                # C.3: SORTIR KANDIDAT BERDASARKAN JAM KERJA TERENDAH
                # Agar pembagian jam rata, prioritaskan yang jamnya paling sedikit
                candidates.sort(key=lambda x: x['current_hours']) # Ascending sort

                if not candidates:
                    # DARURAT: Tidak ada yang bisa dinas (Semua kerja kemarin / Cuti)
                    # Solusi: Terpaksa ambil yang kerja kemarin (Double Shift) atau biarkan kosong?
                    # Kita biarkan kosong agar admin sadar ada konflik, atau ambil random.
                    continue 

                # C.4: ASSIGN JADWAL
                # Petugas 1
                p1_data = candidates[0]
                p1 = p1_data['pegawai']
                sisa = candidates
                if jumlah_shift(current_date, pola_main.kode) < MAX_PER_SHIFT:   # shift utama belum penuh
                    JadwalHarian.objects.create(pegawai=p1, tanggal=current_date, pola=pola_main)
                    jam_tracker[p1.id] += pola_main.durasi
                    sisa = candidates[1:]

                # Petugas 2 (Jika PS-MT). Pegawai ST/MT hari itu sudah mengisi dinas malam.
                malam_terisi = JadwalHarian.objects.filter(tanggal=current_date, pola__kode='ST/MT').exists()
                cand_malam = [c for c in sisa if pola_sec and
                              jam_tracker[c['pegawai'].id] + pola_sec.durasi <= MAX_JAM_KERJA]
                if (pola_type == 'PS-MT' and cand_malam and not malam_terisi
                        and jumlah_shift(current_date, pola_sec.kode) < MAX_PER_SHIFT):
                    p2_data = cand_malam[0]
                    p2 = p2_data['pegawai']
                    JadwalHarian.objects.create(pegawai=p2, tanggal=current_date, pola=pola_sec)
                    jam_tracker[p2.id] += pola_sec.durasi

            # ===================================================
            # TAHAP 4: BOOSTER (HANYA MENGISI SLOT LIBUR)
            # ===================================================
            # Isi kekurangan jam dengan syarat ketat:
            # 1. Tidak boleh tabrakan jadwal sendiri
            # 2. Tidak boleh tabrakan dengan jadwal kemarin (istirahat)
            # 3. Tidak boleh tabrakan dengan jadwal besok (biar besok fit)
            
            pola_booster = pola_main
            for p in pegawai_shift:
                safety = 0
                while jam_tracker[p.id] < MIN_JAM_KERJA and safety < 100:
                    random.shuffle(days_list)
                    filled = False
                    for d_chk in days_list:
                        t_chk = date(year, month, d_chk)
                        y_chk = t_chk - timedelta(days=1)
                        tm_chk = t_chk + timedelta(days=1)

                        # Cek Ketersediaan Penuh
                        busy_today = JadwalHarian.objects.filter(pegawai=p, tanggal=t_chk).exists()
                        busy_yesterday = JadwalHarian.objects.filter(pegawai=p, tanggal=y_chk).exists()
                        busy_tomorrow = JadwalHarian.objects.filter(pegawai=p, tanggal=tm_chk).exists()

                        # Syarat Booster: Hari ini kosong, Kemarin Kosong, Besok Kosong (Ideal)
                        # Atau minimal Kemarin Kosong.
                        penuh = jumlah_shift(t_chk, pola_booster.kode) >= MAX_PER_SHIFT
                        lewat_batas = jam_tracker[p.id] + (pola_booster.durasi or 0) > MAX_JAM_KERJA
                        if not busy_today and not busy_yesterday and not penuh and not lewat_batas:
                             # Cek juga apakah slot di hari itu sudah penuh? (Max 2 atau 3 org)
                             # Optional: Jika ingin strict max 2 orang per hari, query count dulu.
                             
                             JadwalHarian.objects.create(pegawai=p, tanggal=t_chk, pola=pola_booster)
                             jam_tracker[p.id] += pola_booster.durasi
                             filled = True
                             break
                    
                    if not filled: break
                    safety += 1

        return JsonResponse({'status': 'success', 'message': 'Jadwal sukses! Aturan libur setelah dinas & Lintas bulan telah diterapkan.'})

    except Exception as e:
        import traceback
        return JsonResponse({'status': 'error', 'message': str(e)})
    
@csrf_exempt
@login_required
def update_jadwal_api(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            pegawai_id = data.get('pegawai_id')
            tanggal_str = data.get('tanggal') 
            kode_pola = data.get('kode_pola') 

            pegawai = Pegawai.objects.get(id=pegawai_id)
            tgl = datetime.strptime(tanggal_str, "%Y-%m-%d").date()

            if not boleh_edit_jadwal(request.user, pegawai):
                return JsonResponse({'status': 'error',
                                     'message': 'Anda hanya bisa mengubah jadwal Anda sendiri.'}, status=403)

            if kode_pola:
                pola_cek = PolaDinas.objects.filter(kode=kode_pola).first()
                pesan = pola_cek and cek_batas_jadwal(pegawai, tgl, pola_cek)
                if pesan:
                    return JsonResponse({'status': 'error', 'message': pesan})

            # Simpan keadaan bulan ini sebelum diubah, supaya bisa di-undo dari kotak Riwayat.
            lama = JadwalHarian.objects.filter(pegawai=pegawai, tanggal=tgl).select_related('pola').first()
            kode_lama = lama.pola.kode if lama and lama.pola else ''
            if kode_lama != (kode_pola or ''):
                create_backup(tgl.month, tgl.year, request.user,
                              note=f"Sebelum ubah {pegawai.nama} tgl {tgl.day}: "
                                   f"{kode_lama or '-'} → {kode_pola or '-'}")
            
            # Cek apakah user adalah koordinator
            is_koordinator = request.user.groups.filter(name='koordinator').exists()
            # Jika koordinator, otomatis approved. Jika operasional, butuh approval.
            status_approval = True if is_koordinator else False

            pola_obj = None
            if not kode_pola:
                # Menghapus jadwal dianggap aksi yang sudah approved
                JadwalHarian.objects.filter(pegawai=pegawai, tanggal=tgl).delete()
                status_res, warna_res, kode_res = 'deleted', 'transparent', ''
                status_approval = True 
            else:
                pola_obj = PolaDinas.objects.filter(kode=kode_pola).first()
                if not pola_obj:
                     return JsonResponse({'status': 'error', 'message': 'Pola tidak valid'})

                # Simpan jadwal dengan status approval dan pencatat editor
                JadwalHarian.objects.update_or_create(
                    pegawai=pegawai,
                    tanggal=tgl,
                    defaults={
                        'pola': pola_obj,
                        'is_approved': status_approval,
                        'edited_by': request.user
                    }
                )
                status_res, warna_res, kode_res = 'saved', pola_obj.warna, pola_obj.kode

            # Hitung ulang Total Jam & Uang Makan
            month, year = tgl.month, tgl.year
            jadwal_sebulan = JadwalHarian.objects.filter(
                pegawai=pegawai, tanggal__month=month, tanggal__year=year
            ).select_related('pola')

            total_jam_baru = sum(j.pola.durasi for j in jadwal_sebulan if j.pola and j.pola.durasi)
            uang_makan_baru = int(total_jam_baru / 7.5)

            if kode_lama != (kode_pola or ''):
                _kabarkan_perubahan(request.user, pegawai, tgl, kode_lama, kode_pola or '')

            peringatan = ''
            if kode_pola and MAX_JAM_KERJA - total_jam_baru < PERINGATAN_SISA_JAM:
                sisa = MAX_JAM_KERJA - total_jam_baru
                peringatan = (f"Jam kerja {pegawai.nama} bulan ini sudah {total_jam_baru:g} jam, "
                              + (f"tinggal {sisa:g} jam lagi dari batas {MAX_JAM_KERJA:g} jam. "
                                 f"Satu shift PS/MT ({PERINGATAN_SISA_JAM:g} jam) lagi akan melebihi batas."
                                 if sisa > 0 else
                                 f"sudah mencapai batas {MAX_JAM_KERJA:g} jam. Tidak bisa ditambah shift lagi."))

            return JsonResponse({
                'peringatan': peringatan,
                'status': status_res,
                'pola': kode_res,
                'warna': warna_res,
                'warna_teks': warna_teks(warna_res) if kode_res else '#000',
                'is_approved': status_approval,
                'new_total_jam': int(total_jam_baru),
                'new_uang_makan': uang_makan_baru
            })

        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)})
            
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})


NAMA_BULAN_ID = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli',
                 'Agustus', 'September', 'Oktober', 'November', 'Desember']


def _nama_pengubah(user):
    """Nama yang tampil di Telegram: nama pegawai bila akun terhubung, lalu nama lengkap, lalu username."""
    pegawai = Pegawai.objects.filter(user=user).only('nama').first()
    if pegawai:
        return pegawai.nama
    return user.get_full_name() or user.username


def pesan_perubahan_jadwal(pengubah, nama_pegawai, tgl, kode_lama, kode_baru):
    """Mis. 'jambari mengubah pola dinas Anas tanggal 28 November dari MT ke PS'."""
    from theme.telegram import esc
    awal = f"{esc(pengubah)} {{}} pola dinas {esc(nama_pegawai)} tanggal {tgl.day} {NAMA_BULAN_ID[tgl.month]}"
    if not kode_lama:
        return awal.format('mengisi') + f" dengan {esc(kode_baru)}"
    if not kode_baru:
        return awal.format('menghapus') + f" (sebelumnya {esc(kode_lama)})"
    return awal.format('mengubah') + f" dari {esc(kode_lama)} ke {esc(kode_baru)}"


def _kabarkan_perubahan(user, pegawai, tgl, kode_lama, kode_baru):
    """Antre kabar Telegram lewat Celery setelah commit; gagal kirim tidak menggagalkan simpan."""
    import logging
    from .tasks import notify_jadwal_change_task
    text = pesan_perubahan_jadwal(_nama_pengubah(user), pegawai.nama, tgl, kode_lama, kode_baru)

    def kirim():
        try:
            notify_jadwal_change_task.delay(text)
        except Exception as exc:          # broker mati: cukup dicatat
            logging.getLogger(__name__).warning('Kabar jadwal tidak terantre: %s', exc)

    transaction.on_commit(kirim)


RIWAYAT_TAMPIL = 10     # entri riwayat yang ditampilkan per bulan
RIWAYAT_SIMPAN = 50     # entri riwayat yang disimpan per bulan (yang lebih lama dihapus)


NAMA_BULAN_UPPER = [b.upper() for b in NAMA_BULAN_ID]


def build_jadwal_pdf(year, month):
    """PDF jadwal dinas sebulan (A4 landscape), isinya sama dengan tabel di halaman."""
    import io
    import os
    from django.contrib.staticfiles import finders
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _, num_days = calendar.monthrange(year, month)
    _pegawai, laporan = _laporan_bulan(year, month)

    def warna(hexstr, default=colors.white):
        try:
            return colors.HexColor(hexstr) if hexstr and hexstr != 'transparent' else default
        except (ValueError, TypeError):
            return default

    kecil = ParagraphStyle('kecil', fontName='Helvetica', fontSize=6.5, leading=7.5)
    nama_st = ParagraphStyle('nama', parent=kecil, fontName='Helvetica-Bold', fontSize=7, leading=8)
    ket_st = ParagraphStyle('ket', parent=kecil, fontName='Helvetica-Bold', fontSize=7, leading=9)
    judul = [ParagraphStyle(f'j{i}', fontName='Helvetica-Bold', fontSize=sz, leading=sz + 3, alignment=1)
             for i, sz in enumerate((12, 10.5, 9.5))]

    kop_teks = [Paragraph('BADAN METEOROLOGI KLIMATOLOGI DAN GEOFISIKA', judul[0]),
                Paragraph('STASIUN GEOFISIKA KELAS I JAYAPURA', judul[1]),
                Paragraph(f'Jadwal Dinas Operasional Bulan {NAMA_BULAN_UPPER[month]} {year}', judul[2])]
    logo_path = finders.find('repository/images/logo-bmkg.png')
    lebar = landscape(A4)[0] - 2 * cm
    if logo_path and os.path.exists(logo_path):
        kop = Table([[Image(logo_path, width=1.4 * cm, height=1.4 * cm), kop_teks, '']],
                    colWidths=[2 * cm, lebar - 4 * cm, 2 * cm])
    else:
        kop = Table([[kop_teks]], colWidths=[lebar])
    kop.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                             ('LINEBELOW', (0, 0), (-1, 0), 1.5, colors.black)]))

    header = ['No', 'Nama Petugas / NIP'] + [str(d) for d in range(1, num_days + 1)] + ['Jam', 'UM']
    data = [header]
    style = [
        ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold', 6.5),
        ('FONT', (0, 1), (-1, -1), 'Helvetica-Bold', 6.5),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('BOX', (0, 0), (-1, -1), 1.2, colors.black),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f8f9fa')),
        ('LEFTPADDING', (0, 0), (-1, -1), 1), ('RIGHTPADDING', (0, 0), (-1, -1), 1),
        ('TOPPADDING', (0, 0), (-1, -1), 1.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
    ]
    for d in range(1, num_days + 1):
        if date(year, month, d).weekday() >= 5:
            style += [('BACKGROUND', (d + 1, 0), (d + 1, 0), colors.HexColor('#ffcccc')),
                      ('TEXTCOLOR', (d + 1, 0), (d + 1, 0), colors.red)]
    for i, item in enumerate(laporan, start=1):
        p = item['pegawai']
        row = [str(i), Paragraph(f"{esc_pdf(p.nama)}<br/><font size=6 name=Helvetica color='#555555'>"
                                 f"{esc_pdf(p.nip)}</font>", nama_st)]
        for d in range(1, num_days + 1):
            cell = item['hari'][d]
            row.append(cell['kode'])
            col = d + 1
            style.append(('BACKGROUND', (col, i), (col, i), warna(cell['warna'])))
            style.append(('TEXTCOLOR', (col, i), (col, i), warna(cell.get('teks'), colors.black)))
        jam = item['total_jam']
        row += [f"{jam:.0f}", str(item['uang_makan'])]
        style.append(('BACKGROUND', (-2, i), (-1, i), colors.HexColor('#fffde7')))
        if jam > MAX_JAM_KERJA:
            style.append(('TEXTCOLOR', (-2, i), (-2, i), colors.HexColor('#dd0000')))
        data.append(row)

    w_no, w_nama, w_jam, w_um = 0.7 * cm, 5.2 * cm, 1.0 * cm, 0.8 * cm
    w_tgl = (lebar - w_no - w_nama - w_jam - w_um) / num_days
    tabel = Table(data, colWidths=[w_no, w_nama] + [w_tgl] * num_days + [w_jam, w_um], repeatRows=1)
    tabel.setStyle(TableStyle(style))

    from zoneinfo import ZoneInfo
    kolom = keterangan_kolom()
    baris_ket = max((len(k) for k in kolom), default=0)
    ket_data = [[Paragraph(f"<b>{esc_pdf(k[r][0])}</b> = {esc_pdf(k[r][1])}", kecil) if r < len(k) else ''
                 for k in kolom] for r in range(baris_ket)]
    ket_tabel = Table(ket_data or [['']], colWidths=[lebar / KETERANGAN_KOLOM] * KETERANGAN_KOLOM, hAlign='LEFT')
    ket_tabel.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                   ('FONTSIZE', (0, 0), (-1, -1), 6.5), ('LEADING', (0, 0), (-1, -1), 7.5),
                                   ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                   ('TOPPADDING', (0, 0), (-1, -1), 0.5),
                                   ('BOTTOMPADDING', (0, 0), (-1, -1), 0.5)]))

    dicetak = timezone.now().astimezone(ZoneInfo('Asia/Jayapura')).strftime('%d-%m-%Y %H:%M WIT')

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont('Helvetica', 6.5)
        canvas.drawRightString(landscape(A4)[0] - cm, 0.5 * cm, f'Dicetak {dicetak} · halaman {doc.page}')
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=cm, rightMargin=cm,
                            topMargin=0.8 * cm, bottomMargin=0.9 * cm,
                            title=f'Jadwal Dinas {NAMA_BULAN_ID[month]} {year}')
    doc.build([kop, Spacer(1, 6), tabel, Spacer(1, 6),
               Paragraph('KETERANGAN :', ket_st), ket_tabel],
              onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def esc_pdf(teks):
    from xml.sax.saxutils import escape
    return escape(str(teks or ''))


@login_required
def jadwal_pdf(request):
    """Unduh jadwal sebulan sebagai PDF (?month=&year=)."""
    from django.http import HttpResponse
    today = date.today()
    try:
        month = int(request.GET.get('month', today.month))
        year = int(request.GET.get('year', today.year))
        date(year, month, 1)
    except ValueError:
        month, year = today.month, today.year
    resp = HttpResponse(build_jadwal_pdf(year, month), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="jadwal-dinas-{year}-{month:02d}.pdf"'
    return resp


def _boleh_kelola(user):
    """Generate, Undo, Redo, Restore mengubah jadwal semua orang: hanya pengelola jadwal."""
    return is_pengelola_jadwal(user)


def create_backup(month, year, user, note="Backup Otomatis", is_redo=False, clear_redo=True):
    """Simpan seluruh jadwal satu bulan ke RiwayatJadwal (juga bila bulan itu masih kosong).

    Riwayat biasa (is_redo=False) adalah tumpukan UNDO; is_redo=True tumpukan REDO.
    Perubahan baru (clear_redo=True) mengosongkan tumpukan REDO bulan itu, seperti editor biasa.
    """
    data_list = [
        {
            'pegawai_id': j.pegawai_id,
            'day': j.tanggal.day,
            'pola_kode': j.pola.kode if j.pola else None,
            'is_approved': j.is_approved,
            'edited_by_id': j.edited_by_id,
            'keterangan_lain': j.keterangan_lain,
        }
        for j in JadwalHarian.objects.filter(tanggal__year=year, tanggal__month=month).select_related('pola')
    ]
    if clear_redo and not is_redo:
        RiwayatJadwal.objects.filter(bulan=month, tahun=year, is_redo=True).delete()
    RiwayatJadwal.objects.create(
        bulan=month,
        tahun=year,
        user=user if getattr(user, 'is_authenticated', False) else None,
        keterangan=note[:150],
        data_snapshot=data_list,
        is_redo=is_redo,
    )
    lama = (RiwayatJadwal.objects.filter(bulan=month, tahun=year, is_redo=is_redo)
            .values_list('id', flat=True)[RIWAYAT_SIMPAN:])
    RiwayatJadwal.objects.filter(id__in=list(lama)).delete()


def _apply_snapshot(backup):
    """Ganti seluruh jadwal bulan backup dengan isi snapshot-nya."""
    month, year = backup.bulan, backup.tahun
    pegawai_ids = set(Pegawai.objects.values_list('id', flat=True))
    user_ids = set(User.objects.values_list('id', flat=True))
    pola_by_kode = {p.kode: p for p in PolaDinas.objects.all()}
    _, num_days = calendar.monthrange(year, month)

    JadwalHarian.objects.filter(tanggal__year=year, tanggal__month=month).delete()
    rows = []
    for item in backup.data_snapshot:
        pola = pola_by_kode.get(item.get('pola_kode')) if item.get('pola_kode') else None
        day = item.get('day')
        # Lewati pegawai/pola yang sudah dihapus dari data master
        if item.get('pegawai_id') not in pegawai_ids or not isinstance(day, int) or not 1 <= day <= num_days:
            continue
        if item.get('pola_kode') and pola is None:
            continue
        rows.append(JadwalHarian(
            pegawai_id=item['pegawai_id'],
            tanggal=date(year, month, day),
            pola=pola,
            # Riwayat lama belum menyimpan status persetujuan: anggap sudah disetujui.
            is_approved=item.get('is_approved', True),
            edited_by_id=item.get('edited_by_id') if item.get('edited_by_id') in user_ids else None,
            keterangan_lain=item.get('keterangan_lain'),
        ))
    JadwalHarian.objects.bulk_create(rows)


@require_POST
@login_required
def restore_jadwal(request, backup_id):
    """Kembalikan jadwal satu bulan ke isi riwayat. Keadaan sekarang disimpan dulu, jadi restore bisa di-undo."""
    if not _boleh_kelola(request.user):
        return HttpResponseForbidden("Hanya pengelola jadwal yang bisa restore jadwal.")
    backup = get_object_or_404(RiwayatJadwal, id=backup_id, is_redo=False)
    with transaction.atomic():
        create_backup(backup.bulan, backup.tahun, request.user,
                      note=f"Sebelum restore ke {timezone.localtime(backup.created_at):%d %b %H:%M}")
        _apply_snapshot(backup)
    return redirect(f'/jadwal/?month={backup.bulan}&year={backup.tahun}')


@require_POST
@login_required
def undo_jadwal(request):
    """Tombol Undo di atas tabel: batalkan perubahan terakhir bulan ini (satu langkah tiap klik).

    Riwayat terbaru dipakai lalu dihapus, jadi klik berikutnya mundur satu langkah lagi.
    """
    if not _boleh_kelola(request.user):
        return HttpResponseForbidden("Hanya pengelola jadwal yang bisa undo jadwal.")
    try:
        month, year = int(request.POST.get('month')), int(request.POST.get('year'))
        date(year, month, 1)
    except (TypeError, ValueError):
        return HttpResponseForbidden("Bulan tidak valid.")
    with transaction.atomic():
        backup = (RiwayatJadwal.objects.select_for_update()
                  .filter(bulan=month, tahun=year, is_redo=False).order_by('-created_at', '-id').first())
        if backup is not None:
            # Keadaan sekarang masuk tumpukan REDO dengan keterangan perubahan yang dibatalkan.
            create_backup(month, year, request.user, note=backup.keterangan, is_redo=True)
            _apply_snapshot(backup)
            backup.delete()
    return redirect(f'/jadwal/?month={month}&year={year}')


def _bulan_dari_post(request):
    month, year = int(request.POST.get('month')), int(request.POST.get('year'))
    date(year, month, 1)
    return month, year


@require_POST
@login_required
def redo_jadwal(request):
    """Tombol Redo: ulangi perubahan yang terakhir di-undo (satu langkah tiap klik).

    Hanya tersedia setelah Undo; perubahan baru apa pun mengosongkan tumpukan Redo.
    """
    if not _boleh_kelola(request.user):
        return HttpResponseForbidden("Hanya pengelola jadwal yang bisa redo jadwal.")
    try:
        month, year = _bulan_dari_post(request)
    except (TypeError, ValueError):
        return HttpResponseForbidden("Bulan tidak valid.")
    with transaction.atomic():
        redo = (RiwayatJadwal.objects.select_for_update()
                .filter(bulan=month, tahun=year, is_redo=True).order_by('-created_at', '-id').first())
        if redo is not None:
            create_backup(month, year, request.user, note=redo.keterangan, clear_redo=False)
            _apply_snapshot(redo)
            redo.delete()
    return redirect(f'/jadwal/?month={month}&year={year}')


@login_required
def approve_all_jadwal(request):
    # Pastikan hanya koordinator yang bisa akses
    if not request.user.groups.filter(name='koordinator').exists():
        return JsonResponse({'status': 'error', 'message': 'Hanya Koordinator yang bisa menyetujui'}, status=403)
    
    month = request.GET.get('month')
    year = request.GET.get('year')
    
    if month and year:
        # Set is_approved jadi True untuk semua jadwal di bulan tersebut
        JadwalHarian.objects.filter(
            tanggal__month=month, 
            tanggal__year=year, 
            is_approved=False
        ).update(is_approved=True)
        
        return redirect(f'/jadwal/?month={month}&year={year}')
    
    return JsonResponse({'status': 'error', 'message': 'Parameter tidak lengkap'})

# ── Pegawai CRUD ──────────────────────────────────────────────────────────────

@login_required
def pegawai_list(request):
    pegawai = Pegawai.objects.all()
    return render(request, 'jadwal/pegawai_list.html', {'pegawai_list': pegawai})


@login_required
def pegawai_create(request):
    if request.method == 'POST':
        _save_pegawai(request, Pegawai())
        return redirect('pegawai_list')
    return render(request, 'jadwal/pegawai_form.html', {'title': 'Tambah Pegawai'})


@login_required
def pegawai_update(request, pk):
    obj = get_object_or_404(Pegawai, pk=pk)
    if request.method == 'POST':
        _save_pegawai(request, obj)
        return redirect('pegawai_list')
    return render(request, 'jadwal/pegawai_form.html', {'object': obj, 'title': 'Edit Pegawai'})


@login_required
def pegawai_delete(request, pk):
    obj = get_object_or_404(Pegawai, pk=pk)
    if request.method == 'POST':
        obj.delete()
        return redirect('pegawai_list')
    return render(request, 'jadwal/pegawai_confirm_delete.html', {'object': obj})


def _save_pegawai(request, obj):
    p = request.POST
    obj.nama           = p.get('nama', '').strip()
    obj.nip            = p.get('nip', '').strip()
    obj.pangkat        = p.get('pangkat', '').strip()
    obj.jabatan        = p.get('jabatan', '').strip()
    obj.is_reguler     = p.get('is_reguler') == '1'
    obj.urutan         = int(p.get('urutan') or 0)
    tanggal_keluar     = p.get('tanggal_keluar', '').strip()
    obj.tanggal_keluar = tanggal_keluar if tanggal_keluar else None
    obj.save()
    return obj


# ── Lapbul CRUD ────────────────────────────────────────────────────────────

@login_required
def lapbul_list(request):
    qs = Lapbul.objects.all()
    paginator = Paginator(qs, 12)
    page = request.GET.get('page')
    try:
        lapbul_page = paginator.page(page)
    except PageNotAnInteger:
        lapbul_page = paginator.page(1)
    except EmptyPage:
        lapbul_page = paginator.page(paginator.num_pages)
    return render(request, 'jadwal/lapbul_list.html', {'lapbul_list': lapbul_page, 'page_obj': lapbul_page})


@login_required
def lapbul_create(request):
    if not request.user.is_superuser:
        return render(request, 'jadwal/lapbul_access_denied.html', status=403)
    if request.method == 'POST':
        _save_lapbul(request, Lapbul())
        return redirect('lapbul_list')
    pegawai_list = Pegawai.objects.filter(tanggal_keluar__isnull=True).order_by('urutan', 'nama')
    return render(request, 'jadwal/lapbul_form.html', {'title': 'Tambah Lapbul', 'bulan_choices': Lapbul.BULAN_CHOICES, 'pegawai_list': pegawai_list, 'is_staff': True})


@login_required
def lapbul_update(request, pk):
    obj = get_object_or_404(Lapbul, pk=pk)
    # Staff can edit; regular user only if PIC
    is_pic = False
    try:
        peg = request.user.pegawai
        is_pic = peg in [obj.pic_lapbul_obs, obj.pic_lapbul_datin]
    except Exception:
        pass
    if not request.user.is_superuser and not is_pic:
        return render(request, 'jadwal/lapbul_access_denied.html', status=403)
    if request.method == 'POST':
        # Non-staff can only upload files
        if not request.user.is_superuser:
            _save_lapbul_files(request, obj)
        else:
            _save_lapbul(request, obj)
        return redirect('lapbul_list')
    pegawai_list = Pegawai.objects.filter(tanggal_keluar__isnull=True).order_by('urutan', 'nama')
    context = {
        'object': obj, 'title': 'Edit Lapbul',
        'bulan_choices': Lapbul.BULAN_CHOICES,
        'pegawai_list': pegawai_list,
        'is_staff': request.user.is_superuser,
    }
    return render(request, 'jadwal/lapbul_form.html', context)


@login_required
def lapbul_delete(request, pk):
    obj = get_object_or_404(Lapbul, pk=pk)
    if request.method == 'POST':
        obj.delete()
        return redirect('lapbul_list')
    return render(request, 'jadwal/lapbul_confirm_delete.html', {'object': obj})


def _save_lapbul(request, obj):
    p = request.POST
    obj.lapbul_obs       = p.get('lapbul_obs', '').strip()
    obj.lapbul_datin     = p.get('lapbul_datin', '').strip()
    obj.bulan            = int(p.get('bulan', 1))
    obj.data_bulan       = p.get('data_bulan', '').strip()
    obj.tahun            = int(p.get('tahun', 2026))
    obj.deadline         = int(p.get('deadline', 5))

    pic_obs_id = p.get('pic_lapbul_obs', '').strip()
    obj.pic_lapbul_obs = Pegawai.objects.filter(pk=pic_obs_id).first() if pic_obs_id else None

    pic_datin_id = p.get('pic_lapbul_datin', '').strip()
    obj.pic_lapbul_datin = Pegawai.objects.filter(pk=pic_datin_id).first() if pic_datin_id else None

    # Handle file uploads
    for field_name in ['file_lapbul_obs', 'file_lapbul_datin']:
        uploaded = request.FILES.get(field_name)
        if uploaded:
            old_f = getattr(obj, field_name)
            if old_f:
                old_f.delete(save=False)
            setattr(obj, field_name, uploaded)

    obj.save()
    return obj


def _save_lapbul_files(request, obj):
    """Hanya simpan file upload -- untuk non-staff PIC."""
    for field_name in ['file_lapbul_obs', 'file_lapbul_datin']:
        uploaded = request.FILES.get(field_name)
        if uploaded:
            old_f = getattr(obj, field_name)
            if old_f:
                old_f.delete(save=False)
            setattr(obj, field_name, uploaded)
    obj.save()
    return obj

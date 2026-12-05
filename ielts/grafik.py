"""Gambar grafik Writing Task 1 dari spesifikasi data (JSON) dengan matplotlib.

Spesifikasi:
  {"jenis": "garis"|"batang"|"batang_h", "judul": ..., "x": [...], "satuan": "...", "seri": [{"nama": ..., "y": [...]}]}
  {"jenis": "pai", "judul": ..., "pai": [{"judul": ..., "label": [...], "nilai": [...]}]}
Jenis "tabel" tidak digambar: ditampilkan sebagai tabel HTML oleh templat.
"""
import io

WARNA = ['#2563eb', '#dc2626', '#059669', '#d97706', '#7c3aed', '#0891b2', '#db2777', '#4b5563']


def perlu_gambar(spek):
    return bool(spek) and spek.get('jenis') in ('garis', 'batang', 'batang_h', 'pai')


def png(spek):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10.5, 'axes.spines.top': False,
                         'axes.spines.right': False, 'axes.edgecolor': '#94a3b8', 'axes.titleweight': 'bold',
                         'axes.titlesize': 12.5})
    jenis = spek['jenis']
    if jenis == 'pai':
        pai = spek['pai']
        fig, axes = plt.subplots(1, len(pai), figsize=(5.2 * len(pai), 5.2))
        axes = axes if len(pai) > 1 else [axes]
        semua = []
        for p in pai:
            for lb in p['label']:
                if lb not in semua:
                    semua.append(lb)
        for ax, p in zip(axes, pai):
            warna = [WARNA[semua.index(lb) % len(WARNA)] for lb in p['label']]
            ax.pie(p['nilai'], colors=warna, startangle=90, counterclock=False,
                   autopct=lambda v: f'{v:.0f}%', pctdistance=0.74,
                   wedgeprops={'linewidth': 1.5, 'edgecolor': 'white'}, textprops={'color': 'white', 'weight': 'bold'})
            ax.set_title(p['judul'], fontsize=11.5)
        fig.legend(handles=[plt.matplotlib.patches.Patch(color=WARNA[i % len(WARNA)], label=lb)
                            for i, lb in enumerate(semua)], loc='lower center', ncol=min(4, len(semua)), frameon=False)
        fig.suptitle(spek.get('judul', ''), fontweight='bold', fontsize=13)
        fig.subplots_adjust(bottom=0.16, top=0.85)
    else:
        fig, ax = plt.subplots(figsize=(9.6, 5.6))
        x, seri = spek['x'], spek['seri']
        if jenis == 'garis':
            for i, s in enumerate(seri):
                ax.plot(x, s['y'], marker='o', ms=4.5, lw=2.2, color=WARNA[i % len(WARNA)], label=s['nama'])
            ax.grid(axis='y', color='#e2e8f0')
        else:
            import numpy as np
            pos = np.arange(len(x))
            lebar = 0.8 / len(seri)
            for i, s in enumerate(seri):
                geser = pos - 0.4 + lebar * (i + 0.5)
                if jenis == 'batang_h':
                    ax.barh(geser, s['y'], height=lebar * 0.92, color=WARNA[i % len(WARNA)], label=s['nama'])
                else:
                    ax.bar(geser, s['y'], width=lebar * 0.92, color=WARNA[i % len(WARNA)], label=s['nama'])
            if jenis == 'batang_h':
                ax.set_yticks(pos, x)
                ax.invert_yaxis()
                ax.grid(axis='x', color='#e2e8f0')
            else:
                ax.set_xticks(pos, x)
                ax.grid(axis='y', color='#e2e8f0')
        ax.set_axisbelow(True)
        satuan = spek.get('satuan', '')
        (ax.set_xlabel if jenis == 'batang_h' else ax.set_ylabel)(satuan)
        if spek.get('sumbu_x'):
            (ax.set_ylabel if jenis == 'batang_h' else ax.set_xlabel)(spek['sumbu_x'])
        ax.set_title(spek.get('judul', ''), pad=14)
        if len(seri) > 1:
            ax.legend(frameon=False, loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=min(4, len(seri)))
        fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=110, facecolor='white')
    plt.close(fig)
    return buf.getvalue()

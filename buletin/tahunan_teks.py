"""Teks tetap Buletin Tahunan Gempa yang menggantikan teks template (sudah disunting: ejaan, istilah, kalimat).

Markah sederhana untuk format di dalam paragraf: **tebal**, *miring*. Kunci GEOLOGI adalah awal teks paragraf
template yang diganti (lihat TahunanDoc._ganti_teks); paragraf template yang tidak ada di sini dibiarkan.
"""

PENGANTAR_PEMBUKA = (
    "Puji syukur kami panjatkan ke hadirat Tuhan Yang Maha Esa atas terselesaikannya Buletin Gempabumi Tahun {y}. "
    "Kami menyampaikan terima kasih kepada seluruh pegawai Stasiun Geofisika Kelas I Jayapura, khususnya tim "
    "operasional, atas dedikasi dan kerja kerasnya dalam pengamatan, pengolahan, dan analisis data gempabumi "
    "sehingga buletin ini dapat tersusun. Gempabumi yang terekam oleh jaringan seismograf BMKG dianalisis "
    "menggunakan perangkat lunak SeisComP, kemudian informasinya disebarluaskan kepada instansi terkait dan "
    "masyarakat sesuai dengan tugas dan fungsi Stasiun Geofisika Kelas I Jayapura.")

PENGANTAR_PENUTUP = (
    "Kami menyadari bahwa buletin ini masih memiliki kekurangan. Oleh karena itu, kritik dan saran yang membangun "
    "sangat kami harapkan demi penyempurnaan edisi berikutnya.")

# (awal teks paragraf template, teks pengganti)
GEOLOGI = [
    ("Wilayah Papua terletak pada ujung pertemuan",
     "Wilayah Papua terletak pada zona pertemuan dua lempeng tektonik utama, yaitu Lempeng Pasifik yang bergerak "
     "relatif ke arah barat dan Lempeng Indo-Australia yang bergerak relatif ke arah utara. Kondisi geologi serta "
     "zona sesar di Papua dan sekitarnya ditunjukkan pada Gambar 1 dan Gambar 2 berikut."),
    ("Gambar 1. Geologi Papua",
     "**Gambar 1.** *Geologi Papua dan Papua Barat. AB (Aru Basin), WO (Waigeo), MI (Misool), SF (Sorong Fault), "
     "ST (Seram Trench), SB (Salawati Basin), BB (Bintuni Basin), LFB (Lengguru Fold Belt), WN (Wandamen "
     "Peninsula), CB (Cenderawasih Bay), BK (Biak), WA (Waipona Basin), WT (Weyland Thrust), TM (Timika), GR "
     "(Grasberg Mine), G (Gauttier atau Foja Mountains), Y (Yapen), C (Cyclops Mountains), WM (Wamena). (Sumber: "
     "Davies, H. L., 2012, The geology of New Guinea – the cordilleran margin of the Australian continent)*"),
    ("Gambar 2 Regional tektonik",
     "**Gambar 2.** Tatanan tektonik regional dan kegempaan Papua. KF: Sesar Koor; SFZ: Zona Sesar Sorong; YFZ: "
     "Zona Sesar Yapen; GFTB: Sabuk Lipatan Gautier-Torateli; TAF: Sesar Tarera-Aiduna; LFTB: Sabuk Sesar dan "
     "Lipatan Lengguru; CW: Teluk Cenderawasih; MFTB: Sabuk Sesar Anjak Mamberamo; TFTB: Sabuk Lipatan "
     "Taminabuan; PFTB: Sabuk Sesar Anjak dan Lipatan Papua; WOT: Sesar Anjak Weyland; WT: Palung Wapoga "
     "(*Wapoga Trough*). (Sumber: *Peta Sumber dan Bahaya Gempa Indonesia Tahun 2023*, Pusat Studi Gempa "
     "Nasional, Pusat Litbang Perumahan dan Permukiman)"),
    ("Pada bagian utara Pulau Papua (wilayah badan burung)",
     "Di bagian utara Pulau Papua (wilayah badan burung) terdapat Sabuk Sesar Anjak Mamberamo (MFTB) yang "
     "terbentuk akibat lompatan ke kanan pada sistem sesar mendatar mengiri. Zona ini mengakomodasi interaksi "
     "pergerakan Lempeng Pasifik dan Lempeng Australia, serta memanjang ke timur hingga bertemu Zona Sesar "
     "Bewani-Torricelli dan batas antara Lempeng Bismarck Utara dan Lempeng Bismarck Selatan di Papua Nugini (PNG). "
     "Zona ini aktif secara seismik, dengan gempabumi tercatat hingga kedalaman 200 km. Selain itu, zona ini "
     "mengakomodasi pemendekan kerak akibat konvergensi Lempeng Pasifik dan Australia dengan laju sekitar 22 mm "
     "per tahun."),
    ("Di bagian utara Pulau Papua (mulai dari pantai utara",
     "Di lepas pantai utara Pulau Papua, mulai dari pantai utara wilayah badan burung, terdapat Palung New Guinea "
     "yang memanjang hingga Palung Wewak (PNG). Palung ini merupakan zona subduksi aktif yang penting secara "
     "tektonik. Studi tomografi seismik oleh Hall dan Spakman (2002) serta Tregoning dan Gorbatov (2004) "
     "menunjukkan adanya zona kecepatan gelombang seismik tinggi di bawah bagian tengah Pulau Papua, yang "
     "mengindikasikan bahwa Lempeng Caroline menunjam di bawah Pulau Papua."),
    ("Pegunungan Tengah Papua membentang",
     "Pegunungan Tengah Papua membentang sekitar 1.300 km dari barat hingga timur Papua Nugini (PNG) dengan lebar "
     "100–150 km, dan puncaknya mencapai ketinggian lebih dari 4.000 meter di atas permukaan laut. Pegunungan ini "
     "terbentuk akibat tumbukan antara Busur Melanesia dan Benua Australia. Di bagian selatan Pegunungan Tengah "
     "terdapat Sabuk Sesar Anjak dan Lipatan Papua (PFTB) yang membatasi pegunungan dengan Dataran Akimeugah, yang "
     "tersusun atas endapan konglomerat muda. Zona ini bersifat miring (*oblique*), dengan pola bercabang dan "
     "berbelok ke arah barat laut–tenggara, berupa sesar naik (*thrust fault*) dan lipatan yang saling "
     "berimbrikasi dengan kemiringan ke arah utara."),
    ("Di bagian barat Pegunungan Tengah Papua",
     "Di bagian barat Pegunungan Tengah, Sabuk Lipatan Papua terhubung dengan Sesar Tarera-Aiduna (TAF), yaitu "
     "sesar mendatar berarah barat–timur sepanjang sekitar 130 km. Penelitian Teas dkk. (2009) dan Jongsma dkk. "
     "(1989) menunjukkan bahwa Sesar Tarera-Aiduna berlanjut hingga Sabuk Lipatan Seram (*Seram Fold-Thrust "
     "Belt*). Di selatan Sesar Tarera-Aiduna terdapat zona deformasi yang mencerminkan interaksi Lempeng "
     "Australia dan Lempeng Pasifik, yang berbatasan langsung dengan Palung Aru (*Aru Trough*)."),
    ("Di sebelah utara ujung barat Pegunungan Tengah",
     "Di sebelah utara ujung barat Pegunungan Tengah terdapat Palung Wapoga (*Wapoga Trough*, WT) yang terbentuk "
     "oleh aktivitas sesar mendatar mengiri. Arah pergerakannya sejajar dengan Teluk Cenderawasih (CW), yaitu "
     "timur laut–barat daya. Palung Wapoga berlanjut dan terhubung dengan Sesar Tarera-Aiduna (TAF), sehingga "
     "keduanya merupakan bagian dari satu sistem tektonik."),
    ("Sesar-sesar aktif yang ada di Papua",
     "Sesar-sesar aktif di Papua dikelompokkan menjadi beberapa zona, yaitu Zona Sesar Yapen, Zona Sesar "
     "Tarera-Aiduna, Zona Sesar Sungkup Weyland, Zona Sesar Mamberamo, Zona Sesar dan Lipatan Papua, Zona Sesar "
     "Wapoga, dan Zona Subduksi New Guinea (Palung New Guinea) (Sumber: *Peta Sumber dan Bahaya Gempa Indonesia "
     "Tahun 2023*)."),
    ("Zona Sesar Yapen dibagi",
     "Zona Sesar Yapen terbagi menjadi beberapa segmen, yaitu Sesar Ransiki-Num, Sesar Randaway, dan Sesar Jobi. "
     "Pembagian segmen ini didasarkan pada data batimetri *multibeam* beresolusi 25 m dan data radar beresolusi "
     "30 m (Pamumpuni, 2016). Zona Sesar Yapen berada di sebelah timur Ransiki dan menerus berarah barat–timur "
     "hingga Pulau Yapen, lalu menyatu dengan Zona Sesar Mamberamo di utara Pulau Papua. Sesar-sesar di Pulau "
     "Yapen (Sesar Randaway dan Sesar Jobi) berarah barat-barat laut – timur-tenggara dan umumnya berupa sesar "
     "mendatar. Di Teluk Cenderawasih, Sesar Yapen membentuk punggungan sesar."),
    ("Zona Sesar Tarera Aiduna", "**Zona Sesar Tarera-Aiduna**"),
    ("Sesar Tarera Aiduna terletak",
     "Sesar Tarera-Aiduna terletak di Kabupaten Kaimana dan merupakan batas antara Blok Kepala Burung (*Bird’s "
     "Head Block*) dan Blok Sunda (*Sunda Block*). Sesar ini memanjang dari barat laut Kepulauan Aru hingga Teluk "
     "Triton, Kaimana, lalu bertemu dengan Sesar Weyland dan Sesar Lengguru yang juga merupakan batas lempeng "
     "mikro (Baldwin dkk., 2012). Seismisitas di sekitar Sesar Tarera-Aiduna cukup tinggi karena sesar ini "
     "merupakan batas lempeng mikro Kepala Burung."),
    ("Sesar Weyland memanjang",
     "Sesar Weyland memanjang dari utara Manokwari hingga bertemu dengan ujung Sesar Tarera-Aiduna dan Sesar "
     "Lengguru, serta merupakan batas lempeng mikro Kepala Burung (*Bird’s Head*). Sesar Weyland sangat aktif; "
     "beberapa gempabumi yang dirasakan di Manokwari dan Ransiki bersumber dari sesar ini, salah satunya "
     "gempabumi 28 Desember 2023 dengan magnitudo 6,1."),
    ("Zona Sesar Mamberamo terletak",
     "Zona Sesar Mamberamo membentang dari ujung timur Pulau Yapen hingga Jayapura. Dari ujung timur Pulau Yapen "
     "(137° BT) ke timur hingga Sungai Mamberamo (138° BT), zona sesar ini berarah barat–timur sepanjang ±96 km. "
     "Di timur Sungai Mamberamo, zona sesar berbelok ke arah tenggara sepanjang ±83 km melalui lembah Sungai "
     "Apauwar hingga selatan Kota Sarmi (138°40′ BT). Pada segmen ini zona sesar berupa sesar naik dengan "
     "morfologi *hanging wall* berupa perbukitan dan *footwall* berupa dataran; lebar zonanya berkisar 10 km di "
     "sekitar Sungai Mamberamo hingga 30 km di beberapa bagian. Dari selatan Kota Sarmi, zona sesar kembali "
     "berarah barat–timur hingga 139°30′ BT. Pada 139°40′ BT, zona sesar bergeser ke selatan sejauh ±43 km "
     "(2°40′ LS). Daerah 2°15′–2°40′ LS dan 139°10′–139°40′ BT didominasi morfologi poton (gunung lumpur). Dari "
     "139°40′ BT hingga 141° BT, Zona Sesar Mamberamo berarah tenggara dengan beberapa sesar pendek berarah "
     "barat–timur yang merupakan sesar mendatar."),
    ("Daerah Bukit Nawa",
     "Daerah Bukit Nawa di selatan Jayapura tersusun atas perbukitan batuan Mesozoikum dan dataran endapan lumpur "
     "hasil erupsi poton (gunung lumpur, *mud volcano*). Sesar-sesar naik berarah barat laut–tenggara dengan "
     "kemiringan ke barat daya membatasi perbukitan dan dataran endapan lumpur tersebut; sesar utamanya adalah "
     "Sesar Waruta, Sesar Pawasi, dan Sesar Anabranch. Di bagian utara, Bukit Nawa menyatu dengan Zona Sesar "
     "Mamberamo, sedangkan di bagian selatan berakhir di utara Zona Sesar dan Lipatan Papua. Gempabumi di daerah "
     "ini umumnya bermekanisme sesar naik, meskipun gempabumi bermekanisme sesar mendatar juga terjadi. "
     "Kedalaman gempabumi di sekitar Bukit Nawa mencapai 100 km."),
    ("Zona Sesar dan Lipatan Papua memanjang",
     "Zona Sesar dan Lipatan Papua memanjang barat–timur dari bagian timur Leher Burung hingga Papua Nugini, di "
     "sisi selatan Pegunungan Tengah Papua. Zona sesar anjak ini melibatkan batuan berumur tua hingga muda, dari "
     "Paleozoikum hingga Resen, dan didominasi oleh lipatan dengan lebar zona puluhan kilometer serta sesar-sesar "
     "naik yang miring ke utara."),
    ("Bagian Barat Zona Sesar dan Lipatan Papua",
     "Bagian barat zona ini, dari Antiklin Umar (135°20′ BT) hingga selatan Kubah Baupo (136°40′ BT), didominasi "
     "antiklin yang morfologinya masih terjaga. Di sekitar Timika, sesar naik dan lipatan tersusun rapat dan "
     "sejajar sepanjang ±100 km dari 136°40′ BT hingga 137°20′ BT. Di daerah ini juga terdapat endapan muda yang "
     "tersesarkan pada 137° BT."),
    ("Zona Sesar Waipoga", "**Zona Sesar Wapoga**"),
    ("Zona Sesar Waipoga dicirikan",
     "Zona Sesar Wapoga dicirikan oleh struktur sesar naik dan lipatan berarah timur laut–barat daya yang sejajar "
     "dengan garis pantai di tenggara Teluk Cenderawasih. Gempabumi besar yang pernah terjadi di zona ini antara "
     "lain gempabumi Nabire tahun 2004. Kegempaan di wilayah ini umumnya bermekanisme sesar mendatar dengan arah "
     "jurus barat daya–timur laut, meskipun gempabumi bermekanisme sesar naik juga pernah terjadi. Di selatan "
     "Nabire (135°25′ BT), tepatnya di dataran Sungai Wanggar, tampak batas antara dataran dengan perbukitan dan "
     "punggungan di utaranya, serta dataran aluvial yang terpotong."),
    ("Pada Teluk Cenderawasih",
     "Di Teluk Cenderawasih terdapat sesar naik yang membentuk antiklin. Jurus sesar-sesar naik ini searah dengan "
     "jurus mekanisme fokus gempabumi di daerah tersebut, yaitu timur laut–barat daya. Berdasarkan kegempaan, "
     "morfologi batimetri, dan penampang seismik, Zona Sesar Wapoga merupakan sesar mendatar (Sapiie dkk., 1999; "
     "Pamumpuni, 2016) yang mengakomodasi lompatan ke kiri dari Zona Sesar Mamberamo ke Sesar Tarera-Aiduna, "
     "disertai pemendekan yang tegak lurus terhadap sesar."),
    ("Zona Subduksi New Guinea merupakan",
     "Zona Subduksi New Guinea terbentuk akibat tumbukan Lempeng Pasifik dan Lempeng Australia yang menyebabkan "
     "perubahan polaritas subduksi. Gempabumi di zona ini umumnya terjadi di sekitar Palung New Guinea, di lepas "
     "pantai utara Pulau Papua."),
]

# Daftar Istilah: (awal teks paragraf template, teks pengganti). Kunci berakhir titik dua agar
# "Gempabumi:" tidak tertukar dengan "Gempabumi Merusak:".
ISTILAH = [
    ("Gempabumi:",
     "**Gempabumi:** guncangan tiba-tiba di permukaan bumi akibat pelepasan energi ketika batuan yang kaku tidak "
     "lagi mampu menahan tekanan sehingga patah atau bergeser. Guncangan ini dapat pula terjadi akibat pergeseran "
     "tiba-tiba lapisan batuan di bawah permukaan bumi pada kedalaman tertentu."),
    ("OT (Origin Time):",
     "**OT (*Origin Time*):** waktu terjadinya gempabumi di hiposenter, yaitu saat sejumlah besar energi mulai "
     "dilepaskan dari sumber gempabumi."),
    ("Episenter:",
     "**Episenter:** titik di permukaan bumi yang berada tepat di atas hiposenter."),
    ("Magnitudo:",
     "**Magnitudo:** ukuran kekuatan gempabumi, yaitu ekspresi energi yang dipancarkan oleh sumber gempabumi dalam "
     "bentuk gelombang seismik."),
    ("Gempabumi Merusak:",
     "**Gempabumi Merusak:** gempabumi yang menimbulkan kerusakan bangunan dan infrastruktur lainnya, dan dapat "
     "menimbulkan korban jiwa."),
    ("Hiposenter:",
     "**Hiposenter:** titik sumber gempabumi di dalam bumi; kedalamannya dinyatakan dalam kilometer (km)."),
    ("Lintang:",
     "**Lintang:** koordinat lintang tempat terjadinya gempabumi (°); lintang selatan (LS) bertanda minus (−), "
     "lintang utara (LU) tanpa tanda."),
    ("Bujur:",
     "**Bujur:** koordinat bujur tempat terjadinya gempabumi (°); bujur timur (BT) atau bujur barat (BB)."),
    ("MMI:",
     "**MMI:** *Modified Mercalli Intensity*, skala intensitas gempabumi yang ditentukan berdasarkan dampak yang "
     "dirasakan dan ditimbulkan di suatu tempat."),
    ("Remark:",
     "**Remark:** lokasi tempat gempabumi dirasakan."),
    ("MB:",
     "**mb:** magnitudo yang dihitung dari gelombang badan (*body wave*)."),
    ("ML:",
     "**ML:** magnitudo lokal, dihitung dari gelombang seismik yang terekam pada jarak dekat."),
    ("M W:",
     "**Mw:** magnitudo momen, dihitung dari momen seismik sumber gempabumi."),
    ("Azimuth:",
     "**Gap Azimut:** celah azimut terbesar antara dua stasiun pencatat yang berurutan, dilihat dari episenter, "
     "dalam derajat (°)."),
]

# Untuk Kyoushvi

Daftar hal yang perlu kamu coba atau putuskan. Claude Code menambahkan item di sini sambil terus bekerja; kamu tidak perlu menjawab sekarang kecuali ditandai **[MENGHALANGI]**.

## NoTables: normal wajah seperti file Tangtang (X-32, 10 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-32_notables_face_normals.png`. Kolom: Goo (file
  Tangtang asli) · Animate X-31 · Animate X-32, dengan zoom wajah. Selisih wajah Tangtang 2,46 → 2,14, mata
  2,07 → 1,94; bagian lain tetap.
- Penulis file Tangtang mengedit wajah dan memberinya normal sendiri (bayangan pipi dan hidung). Wajah dari FBX masih
  memakai normal FBX. Apply **NoTables** kini memindahkan normal wajah file ke wajah karakter (per face terdekat,
  sekali, dalam pose rest); normal lama disimpan di mesh dan kembali saat memilih **AKE**.
- Wajah karakter lain, atau wajah yang digeser/di-scale, tidak sejajar dengan file: dilewati dan disebut di pesan. Begitu
  juga wajah yang mesh-nya dipakai objek lain (duplikat Alt+D), karena normal milik mesh, bukan objek. Pindah shader
  saat mesh karakter di Edit Mode tetap ditolak (keluar dari Edit Mode dulu), seperti sejak X-28.
- Coba (restart Blender dulu, sesudah merge): Tangtang dari FBX, preset Endfield **NoTables**; lihat bayangan wajah di
  viewport lalu render F12; pilih **AKE** lalu **NoTables** lagi.

## NoTables: mata seperti file Tangtang (X-31, 9 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-31_notables_face_nodes.png`. Kolom: Goo (file
  Tangtang asli) · Animate X-30 · Animate X-31, dengan zoom mata. Selisih mata Tangtang 4,17 → 2,07; bagian lain tetap.
- Wajah punya modifier `Face_ALPHA` yang menampilkan iris dan alis lagi di atas rambut (tembus poni). Setelah NoTables
  modifier itu masih menunjuk material template AKE, jadi tidak memilih wajah apa pun, dan dorongannya 10 (file 0,1).
  Apply **NoTables** kini mengisinya seperti file: material NoTables wajah, material ALPHA dari file
  (`NT M_actor_..._iris_01 ALPHA`, tekstur karakter sendiri), dan salinan grup `NT Face_ALPHA` dengan dorongan 0,1.
  Grup `Face_ALPHA` AKE tidak diubah. Kembali ke AKE memulihkan semuanya.
- Coba (restart Blender dulu, sesudah merge): Tangtang dari FBX, preset Endfield **NoTables**; lihat mata di balik poni
  di viewport lalu render F12; pilih **AKE** lalu **NoTables** lagi.

## NoTables: outline kain hanya di render, seperti file Tangtang (X-30, 9 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-30_notables_outline_viewport.png`. Kolom: Goo (file
  Tangtang asli) · Animate X-29 · Animate X-30, dengan zoom lengan baju. Selisih karakter Tangtang 1,76 → 1,43; kain
  4,3 → 3,5; rambut 1,6 → 1,0.
- File Tangtang mematikan outline badan, kain dan wajah **di viewport** (di render tetap ada). Apply **NoTables** kini
  ikut begitu: di viewport, garis di tepi tiap potongan kain, gesper dan lengan hilang seperti di Goo. Render (F12)
  tidak berubah. Kembali ke AKE menyalakannya lagi. Karakter lain (bukan Tangtang) tidak berubah.
- Coba (restart Blender dulu, sesudah merge): Tangtang dari FBX, preset Endfield **NoTables**; lihat kain di viewport
  lalu render F12; pilih **AKE** lalu **NoTables** lagi.

## NoTables: normal mesh seperti file Tangtang (X-29, 8 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-29_notables_normals.png`. Kolom: Goo (file Tangtang
  asli) · Animate X-28 · Animate X-29, dengan zoom rambut. Selisih karakter Tangtang 2,15 → 1,76; rambut 3,4 → 1,6;
  kain 5,1 → 4,3.
- Apply **NoTables** kini menshading mesh seperti file: mesh file adalah data game tanpa custom normal, jadi Animate
  menambah modifier `NT File Normals` (memisah mesh di seam dan tepi tajam seperti file, lalu memakai normal Blender
  sendiri). Mesh aslinya tidak diubah; kembali ke AKE menghapus modifier itu. Wajah tidak diubah (di file, wajah punya
  normal hasil edit penulisnya). Karakter lain (bukan Tangtang) tidak berubah.
- Viewport sedikit lebih berat (±10 ms per frame di Tangtang). Performance Mode mematikannya saat Vectors off.
- Coba (restart Blender dulu, sesudah merge): Tangtang dari FBX, preset Endfield **NoTables**, lihat rambut dan kain;
  pilih **AKE** lalu **NoTables** lagi.

## NoTables: outline seperti file Tangtang (X-28, 8 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-28_notables_outline.png`. Kolom: Goo (file Tangtang asli) · Animate X-24 ·
  Animate X-28. Selisih karakter Tangtang 2,34 → 2,15; outline 24,5 → 4,3; rambut 4,5 → 3,4. Tepi telinga dan rambut
  kini cokelat seperti di Goo.
- Apply **NoTables** kini memakai outline file Tangtang di mesh yang sama persis dengan mesh file (Tangtang: rambut,
  bulu; hairshadow tanpa outline, seperti file). Wajah, badan dan kain di file sudah diedit penulisnya, jadi tetap
  outline Animate; pesan Apply menyebutnya. Karakter lain (bukan Tangtang) tidak berubah.
- Warna outline memakai tekstur yang dipakai file (sebagian milik karakter lain, Pelica dan Chen), karena Goo
  menampilkan persis itu.
- Coba (restart Blender dulu, sesudah merge): Tangtang dari FBX, preset Endfield **NoTables**, lihat tepi telinga,
  jepit rambut dan rambut; pilih **AKE** lalu **NoTables** lagi.
- Berikutnya (kandidat X-29, tidak menghalangi): shading rambut/bulu seperti mesh file (rambut 3,4 → 3,1).

## XIYAG file: outline seperti file (X-27, 8 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-27_xiyag_outline.png`. Kolom: Goo (file 萤石 asli) ·
  Animate X-26 · Animate X-27 · X-27 dengan kubah latar file. Selisih karakter Fluorite 4,19 → 3,21; outline
  29,2 → 16,0; rambut 4,2 → 2,6; mata 6,8 → 4,0.
- Preset **XIYAG** (Endfield FBX) kini memakai outline file 萤石 (kredit: 新杨XIYAG): grup `平滑描边`, tebal 0,001,
  tanpa warna vertex, warna outline dari tekstur karakter per mesh. Mesh yang di file tanpa outline (di Fluorite 5
  dari 9) kini tanpa outline. Tombol **Outline** di Look tetap menyalakan dan mematikannya.
- Di Goo outline tidak pernah kena bayangan jatuh. Blender 5.2 tidak punya node Shader Info milik Goo, jadi salinan
  material outline diberi nilai "tidak kena bayangan".
- [ ] **Putuskan (tidak menghalangi): latar file.** File 萤石 punya kubah abu-abu (`球体.001`) dan lantai (`柱体`) di
  belakang karakter. Animate tidak mengambilnya, jadi latar lebih terang (195 vs 150) dan tepi siluet terlihat beda
  (kolom 3 vs 4). Mau Apply XIYAG ikut memasang kubah latar file (hanya terlihat kamera)? Asumsi sekarang: tidak,
  latar tetap dari Shot background.
- Coba (restart Blender dulu, sesudah merge): Fluorite dari FBX, preset Endfield **XIYAG**, lihat tepi rambut dan
  wajah; pilih **AKE** lalu **XIYAG** lagi.
- Sisa: outline 14 (batas bawah di Blender 5.2 sekitar 8), badan 8,2.

## XIYAG file: mata dan bayangan rambut di wajah seperti Goo (X-26, 8 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-26_xiyag_hair_eyes.png`. Kolom: Goo (file 萤石 asli) ·
  Animate X-25 · Animate X-26. Selisih karakter Fluorite 4,47 → 4,19; mata 20,2 → 6,8; wajah 4,4 → 1,4.
- Mata terlalu terang bukan karena warna vertex (catatan X-25 salah): slider **Eyes Brightness** AKE menyimpan nilai
  dasar per material, jadi node iris kedua file (1,5) ikut jadi 5,5 (bug B-48). Kini per node. File yang disimpan
  dengan X-25: pilih **AKE** lalu **XIYAG** lagi supaya salinan material dibuat ulang dari file.
- Bayangan helai rambut di bawah mata hilang: di Goo rambut file tidak melempar bayangan ke wajah, jadi rambut yang
  memakai material rambut file tidak lagi mendapat proxy bayangan (X-19). Wajah tetap membayangi leher.
- Coba (restart Blender dulu, sesudah merge): Fluorite dari FBX, preset Endfield **XIYAG**, lihat mata dan dahi.
- Sisa: outline file (29), badan 9,2, mata 6,8. Kenapa rambut file tidak melempar bayangan di Goo belum ketahuan
  (bukan node, bukan setelan material); aturan X-26 hasil ukur.

## XIYAG untuk karakter FBX memakai file 萤石 milik XIYAG (X-25, 8 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-25_xiyag_file.png`. Kolom: Goo (file 萤石 asli) ·
  Animate AKE · Animate X-25. Selisih karakter Fluorite 30,8 → 4,5.
- Preset **XIYAG** untuk karakter Endfield hasil FBX (bukan PMX) kini memakai material file
  `萤石_GooBlender4.2+_角色渲染工程2.0_ By 新杨XIYAG.blend` (kredit: 新杨XIYAG), seperti NoTables memakai file
  Tangtang: grup node, tekstur Mip, view (AgX Medium High Contrast, exposure 0,1), world, arah cahaya, dan jarak
  bayangan jatuh mantel dari file. Tekstur karakter tetap milik karakter itu. PMX tetap memakai CMB.
- File dicari di folder shader, file yang pernah dipilih, lalu folder Downloads. Bila tidak ketemu, kartu menulis
  "XIYAG's Goo shader file was not found" dan tombol untuk memilih file.
- Coba (restart Blender dulu, sesudah merge): Set Up Character Fluorite dari FBX, preset Endfield **XIYAG**. Apply
  jalan sendiri sesudah setup ("Applying XIYAG's file shader, about 5 to 20 s..."). Kembali ke **AKE** memulihkan
  semuanya.
- Sisa: mata 20 (iris file membaca warna vertex buatan pembuat file), bayangan helai rambut di bawah mata kiri yang
  tidak ada di Goo, outline file tidak diambil. File juga membawa Geometry Nodes buatan XIYAG pada mesh rambut dan
  wajah (arah matahari, raycast, mata tembus poni); itu calon langkah berikut (X-26).

## NoTables: mata tidak lagi gelap di atas (X-24, 7 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-24_notables_eyeshadow.png`. Kolom: Goo (file
  asli) · Animate X-23 · Animate X-24. Selisih mata 10,0 → 5,8.
- Bayangan mata (`M_eyeshadow_common_03`) di file NoTables dan di setup sama persis, tapi setup AKE merendernya
  *Blended* dan file *Dithered*: pita gelap di atas putih mata. Apply **NoTables** kini memakai cara render file;
  kembali ke **AKE** memakai cara AKE lagi.
- Coba (restart Blender dulu, sesudah merge): Set Up Character Tangtang, Apply **NoTables**, lihat mata dari dekat.
- Sisa mata ada di dalam iris: pembuat file mengedit mesh wajahnya sendiri (jumlah vertex lain, alis dipecah).
  Itu geometri, bukan shader, jadi tidak saya salin.
- Garis outline rambut ternyata beda engine: file NoTables yang sama dibuka di Blender 5.2 pun berbeda dari Goo
  (garis 1 piksel lebih terang di Goo). Tidak bisa diperbaiki dengan menyalin isi file.

## NoTables memakai world file-nya: rambut dan wajah hampir sama dengan Goo (X-23, 6 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-23_notables_world.png`. Kolom: Goo (file asli) ·
  Animate X-22 · Animate X-23. Selisih keseluruhan 6,0 → 2,4 (rambut 10,6 → 4,5, wajah 8,6 → 3,4).
- File Tangtang menyinari karakter dengan world-nya sendiri (`ENDFIELD CHARACTER WORLD`, HDR studio di dalam file).
  Apply **NoTables** kini memakai world itu. Latar render tetap abu gelap seperti di Goo; yang berubah cahayanya.
- Coba (restart Blender dulu, sesudah merge): Set Up Character Tangtang, Apply **NoTables**. Pesan menulis
  "world from NoTables' file". Kembali ke **AKE** mengembalikan world scene sebelumnya, kecuali kamu sudah memilih
  world lain sendiri.
- **Asumsi yang saya ambil:** world adalah milik scene, jadi semua karakter di scene ikut disinari world NoTables
  (sama seperti Curves X-20). Bila kamu ingin world tetap milikmu, beri tahu saya; nanti bisa dibuat saklar.
- Shot **Background** Solid/Gradient yang sedang dipakai tidak diganti (pesan menyebutnya). Di mode itu cahaya
  karakter masih warna datar, bukan HDR file.
- Belum sama dengan Goo: garis outline rambut, mata.

## NoTables: telinga gelap seperti Goo, poni bawah tidak terlalu terang (X-22, 6 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-22_notables_fur_alpha.png`. Kolom: Goo (file asli) ·
  Animate X-21 · Animate X-22. Telinga luar kini gelap seperti Goo; rambut 11,7 → 10,6.
- Penyebab telinga pucat: setup memberi bulu telinga material kain (`fur_01`), padahal file memakai material rambut.
  Apply NoTables kini memakai material yang dipakai file untuk tiap mesh.
- Penyebab poni bawah terang: file membaca tekstur rambut dengan alpha **Straight**, setup dengan **Channel Packed**.
  Material NoTables kini membaca salinan gambar dengan alpha file; material AKE tetap memakai gambarnya sendiri.
- Coba (restart Blender dulu, sesudah merge): Set Up Character Tangtang, Apply **NoTables**. Pesan kini menulis
  10 materials (dulu 12). Kembali ke **AKE** mengembalikan semua material.
- Poni bawah kini sedikit lebih gelap dari Goo. Sisanya dari world (cahaya lingkungan) file, yang belum dipakai
  Animate; itu langkah berikutnya (X-23) dan juga membuat wajah lebih mirip Goo.

## NoTables memakai arah cahaya file-nya: rambut dan kain tidak pucat lagi (X-21, 6 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-21_notables_light.png`. Kolom: Goo (file asli) ·
  Animate X-20 · Animate X-21. Selisih keseluruhan 17,3 → 5,9 (rambut 16,6 → 10,8, kain 19,4 → 4,4).
- Penyebab pucat terbesar: file Tangtang menyinari dari atas (Turn 6,5°, Height 39°), karakter Animate dari depan datar,
  jadi seluruh rambut dan kain tersinari rata.
- Coba (restart Blender dulu, sesudah merge): Set Up Character Tangtang, Apply **NoTables**. Pesan menulis
  "light from NoTables' file (Turn 6°, Height 39°)", dan slider **Turn / Height** di Look ikut menunjukkan angka itu.
  Kamu tetap bebas memutarnya sesudahnya.
- Kembali ke AKE mengembalikan arah cahaya sebelumnya, kecuali kamu sudah memutar atau menggesernya sendiri sesudah Apply.
- Cahaya yang sudah kamu beri keyframe tidak disentuh; pesan Apply menyebutnya.
- Belum sama dengan Goo: telinga (bulu) lebih terang, sebagian poni di atas penutup mata lebih terang, outline rambut.

## Ganti shader lalu simpan tidak menghilangkan material asli (B-46, 6 Des 2026)

- Coba (restart Blender dulu, sesudah merge): Set Up Character Tangtang, Apply **NoTables**, simpan, tutup, buka lagi,
  pilih **AKE** lalu Apply. Semua bagian kembali ke material AKE, dan Apply NoTables lagi tetap jalan.
- Sama untuk WuWa dengan Jonn.
- Scene yang disimpan **sebelum** perbaikan ini sudah kehilangan material aslinya. Kembali ke AKE di scene itu tidak
  mengosongkan slot lagi, tapi pesan Shader menulis "N materials could not go back": buat ulang karakternya dengan
  Set Up Character.
- Di Outliner (Blender File > Materials), material asli tampak dengan fake user (perisai) selama NoTables/Jonn
  dipakai. Itu yang membuatnya ikut tersimpan; Animate melepasnya lagi saat kembali.

## NoTables tidak pucat lagi: nilai file tetap dipakai + Curves (X-20, 6 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-20_notables_source.png`. Kolom: Goo (file asli) ·
  Animate sebelum · Animate X-20. Rambut rata-rata 108 → 83 (Goo 79); selisih keseluruhan 21,1 → 17,3.
- Coba (restart Blender dulu, sesudah merge): Set Up Character Tangtang, lalu Apply **NoTables** lagi (scene lama: AKE
  dulu lalu NoTables; scene yang sudah disimpan kena B-46, buat ulang dengan Set Up Character). Rambut gelap seperti Goo.
- Slider Body/Hair **Smoothness Max** dan **Normal Strength** di kartu Shader hilang untuk karakter NoTables: NoTables
  memakai nilai file-nya. Eyes Brightness dan Rain tetap ada.
- Apply NoTables memasang **Curves** di Color Management (kurva S dari file). Kembali ke AKE mengembalikannya, kecuali
  kamu sudah mengubah Curves sendiri.
- Belum sama dengan Goo: kilau atas rambut lebih terang, outline gelap rambut/wajah belum ada, penutup mata lebih
  terang, world file belum dipasang. Itu tahap berikutnya.

## Bayangan NoTables dengan bias 5 cm seperti Goo (X-19, 6 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-19_cast_bias.png`. Kolom: Goo 5.2.1 · Blender X-18 ·
  Blender X-19 (Kay atas, Yvonne bawah). Selisih 6 karakter terhadap Goo (MAE character) 0,98 → 0,15; semua wilayah
  di bawah 0,5.
- Coba (restart Blender dulu, sesudah merge): buka file NoTables lama. Animate menambah sendiri Sun kedua
  `Animate Cast Sun` dan collection `Animate Shadow Proxies` (salinan bayangan tak terlihat). Poni yang menempel di
  dahi kini tidak lagi membayangi wajah, persis seperti Goo.
- Catatan:
  - Viewport sedikit lebih berat (+3% per update); matikan **Cast shadows** bila terasa berat.
  - Lampu buatanmu yang punya blocker collection sendiri tidak diubah; salinan bayangan ikut membayangi cahayanya
    (console menyebut nama lampunya).
  - Mesh yang disembunyikan dengan ikon mata tetap membayangi di viewport. Ikon monitor/kamera ikut.

## XIYAG pucat di samping NoTables (B-43, 5 Des 2026)

- Coba (restart Blender dulu): buka lagi file dua karakter (satu XIYAG, satu NoTables dengan Cast shadows).
  Karakter XIYAG harus kembali seperti biasa, sama seperti saat Cast shadows dimatikan.
- Sebab: bridge XIYAG membaca semua lampu, juga Sun bayangan NoTables (kekuatan 10). Kini Sun itu tidak dibaca.

## Bayangan jatuh NoTables (X-15, 5 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\X-15_cast_shadows.png`. Kolom: file Tangtang di Goo
  5.2.1 · NoTables B-42 · NoTables dengan Cast shadows. Juga `X-15_goo_cast_shadows_mask.png`: bayangan jatuh Goo
  (kiri, putih = terang) dan punya Animate (kanan).
- Coba (restart Blender dulu): Apply NoTables, lalu nyalakan EEVEE di viewport. Ada saklar **Cast shadows** di bawah
  Dirt. Putar Light (Turn / Height): bayangan leher dan rambut samping ikut. Matikan bila viewport terasa berat.
- Temuan: di Goo, bayangan jatuh Tangtang hampir tidak ada (hanya leher di bawah dagu dan belakang rambut samping),
  jadi hasilnya hanya sedikit lebih dekat ke Goo. Rambut Goo yang jauh lebih gelap datang dari bagian lain, bukan
  dari bayangan. Asumsi: Sun lembut 40° (paling mirip pola Goo); Cycles tetap tanpa bayangan jatuh.

## Rotate Sphere untuk pose (W-11, 5 Des 2026)

- Coba (restart Blender dulu): masuk Pose Mode pada karakter, buka section **Poses & library** di tab Body, klik
  **Rotate** (sebelah Pose Character). Pilih satu bone lalu tarik: ring warna = satu sumbu, lingkaran putih luar = ke
  arah kamera, di dalam lingkaran = bebas, tahan Ctrl = per 5 derajat. Klik **Rotate** lagi: tool sebelumnya kembali.
- Selama menyala ada pilihan **Local / Gimbal**. Gimbal menunjukkan sumbu Euler yang benar-benar dipakai bone (terlihat
  saat dua sumbu hampir sejajar); bone quaternion (kebanyakan controller Rigify) memakai Local.
- Asumsi yang bisa kamu ubah: tombol ada di Poses & library, bukan di baris Pose paling atas (baris itu sudah penuh:
  batas 12 kontrol yang terbuka di tab Body), dan belum ada hotkey.

## NoTables sama dengan file Tangtang (B-42, 5 Des 2026)

- [ ] **Lihat gambar:** `test-runs\ARKNIGHTS_ENDFIELD\renders\B-42_notables_exact.png`. Kolom: file Tangtang di Goo
  5.2.1 · NoTables sebelum · NoTables B-42 · B-42 dengan arah cahaya file. Tangtang dari FBX, setup Animate.
- Yang berubah: material NT kini sama dengan material di file (semua setelan, tekstur langsung tanpa kurva warna AKE,
  per nama material). Rambut lebih gelap, manik logam tidak putih lagi, baju tidak mengkilap plastik.
- Arah cahaya file = slider **Turn 7, Height 39**. Animate mulai dari depan (Turn 0, Height 0). Geser sendiri bila
  mau seperti file; Animate tidak mengubahnya diam-diam.
- Belum sama persis dengan Goo: Goo punya bayangan lampu sungguhan, rim dari Curvature dan bayangan rambut. Node itu
  tidak ada di Blender biasa. Tanpa bayangan itu kulit dan kain B-42 sedikit lebih terang daripada di Goo.
- [x] Diputuskan Kyoushvi 5 Des 2026 ("Merge, lalu bayangan"): merge B-42 sekarang, lalu bangun bayangan lampu
  seperti Goo (U2: EEVEE saja, viewport lebih berat) sebagai pekerjaan berikutnya.

## Physics, Damped Tracking dan Animate Spring lebih halus (W-10, 5 Des 2026)

- [ ] **Coba:** restart Blender dulu (kodenya berubah). Buka Yvonne, **Make Walk** dengan **Forward**, lalu di
  Polish > Hair & cloth tekan **Physics** dan putar. Lalu tekan **Damped Tracking** (After Physics nyala) dan putar
  lagi. Yang dilihat: (1) frame pertama sampai ±frame 10: rambut dan ekor tidak tersentak; (2) ekor: dengan Damped
  Tracking sekarang sama seperti Physics, tidak mencambuk; (3) rambut samping di pipi: Limit Distance mendorong pelan,
  tidak melompat; (4) rambut panjang: ujungnya tidak tertinggal jauh. Ulangi dengan **In Place**, lalu matikan
  **After Physics** (di More) dan tekan **Damped Tracking** lagi (Damped Tracking saja). Di Kay: Engine **Animate
  Spring**, Feel **Floaty**, tekan **Physics**: rambut panjang tidak lagi mencambuk bolak-balik.
- Angka utama (Yvonne, Walk 30 fps, Limit Distance nyala; getaran = kerlip ujung rambut, makin kecil makin halus):
  Damped Tracking setelah Physics, Forward: rambut di wajah 57 -> 0 titik-frame, getaran rambut 5,3 -> 2,7, ekor
  14,5 -> 0,7. Damped Tracking saja: wajah 8 -> 0, rambut 5,7-6,5 -> 1,7-1,9, ekor 17,3-17,7 -> 0,6. Physics In Place:
  rambut 3,3 -> 0,9, sentakan di awal 7,7 -> 1,1. Kay: After Physics wajah 7223 -> 342, Animate Spring rambut
  16,4 -> 10,3, ekor 14,9 -> 7,4. Bake sama atau lebih cepat (paling lambat Kay After Physics +9,5 %). Detail:
  `docs/kyoushvi/specs/W-10.md`.
- Asumsi yang kuambil: (1) dengan After Physics, ekor dan kain tetap hasil Physics; damped tracking hanya di rambut
  yang bukan ekor (seperti temanmu: physics di ekor dan baju, damped tracking di poni, telinga, rambut). Dengan After
  Physics mati, semuanya tetap di-track. (2) Hanya rantai lebih dari 4 tulang yang diperlunak; poni 2-3 tulang tetap
  seperti W-09. (3) Tracking Softness tetap 0,4, juga untuk After Physics. (4) Ayunan rambut samping ke belakang di
  langkah pertama Walk Forward dibiarkan (reaksi alami saat badan mulai jalan). (5) Limit Distance boleh membiarkan
  ujung poni ±3 mm lebih dekat dari batasnya, tetap di luar wajah. Tidak ada tombol atau pengaturan baru.
- Pertanyaan: (a) Damped Tracking saja: ekor sekarang hampir ikut animasi (paling jauh 7 derajat; Physics 33-43) dan
  ayunan rambut tinggal setengahnya. Oke, atau dibuat lebih lemas? (b) Poni 2-3 tulang tetap seperti dulu. Kalau
  disamakan dengan rambut panjang, poni Yvonne tertinggal 4,6 cm saat mulai jalan dan lengan bajunya masuk badan.
  Setuju tetap? (c) After Physics: Tracking Softness tetap 0,4? (Setelah W-10, 0,4 sudah lebih rapi dari 0,2 versi
  lama.) (d) Saat berhenti jalan rambut masih terayun ke depan ±2 cm lalu kembali, seperti rambut sungguhan. Sesuai?
  (e) Walk Forward: rambut samping berayun ke belakang di langkah pertama, sedikit lebih besar dari ayunan saat jalan.
  Biarkan alami atau diredam? (f) Limit Distance yang lebih lembut: terasa halus, atau poni terlihat terlalu menempel
  ke pipi? (g) Damped Tracking saja: rambut samping kadang masuk bahu dan lengan atas. Mau batas bahu juga (pekerjaan
  lanjutan), atau cukup pakai After Physics / Physics? (h) Kay (60 fps) dengan After Physics: rambut jauh lebih jarang
  masuk wajah, tapi sedikit lebih bergetar dari Physics saja (±9 lawan 7). Getarannya terasa? (i) Kay dengan Animate
  Spring: rambut terasa terlalu lambat kembali setelah kepala menoleh? Ujungnya tertinggal ±5 frame (dulu 4).
  (j) Jaket Kay masih bergetar dan kadang menembus badan saat kena kaki. Mengganggu? Di frame berapa yang paling
  jelek? (k) Tali pinggang Kay (`acc__belt_a_01_jnt.L`) masih menusuk ke depan saat jalan. Boleh dibuat kaku mengikuti
  paha, atau harus tetap berayun? (l) Kalau kamu membuat animasi di 24 fps, atau Make Walk dari pose yang sudah mirip
  pose jalan: frame-frame pertama sudah tenang, tanpa sentakan di lengan baju atau rambut?

## Hair & cloth: tombol Physics dan Damped Tracking (W-09, 4 Des 2026)

- [ ] **Coba:** restart Blender, buka Yvonne, Make Walk dengan Walk Forward, lalu di Polish > Hair & cloth tekan
  **Damped Tracking** (tombol baru di sebelah **Physics**). Putar dan lihat awal jalan (frame 1-30), tengah, dan
  akhir. Lalu tekan **Physics** dan bandingkan. Sesuai pesanmu "Gunakan mmr setelah physics", tombol ini sekarang
  membuat Physics dulu, lalu damped tracking MMR di atas hasil physics (**After Physics** di More, di bawah
  **Tracking Softness**, bawaannya nyala). Matikan **After Physics** lalu tekan **Damped Tracking** lagi untuk cara
  temanmu: DT saja tanpa physics.
- [ ] **B-40 (4 Des 2026, Claude):** error "Animate is still busy with Chest: hair & cloth" setiap kali menekan
  **Physics** atau **Damped Tracking** dengan **Chest** nyala sudah diperbaiki. Restart Blender, tekan **Damped
  Tracking**, ubah **Tracking Softness**, tekan lagi: tidak ada error, dan Softness yang baru terpakai (dulu rambut
  di-bake ulang dengan nilai lama). Selama bake berjalan kedua tombol abu-abu; tunggu selesai atau tekan Esc.
- **Asumsi ronde 2** (kamu sedang tidur): "setelah physics" = Physics lalu DT untuk semua bagian yang nyala, dengan
  Engine, Feel, Body, Objects dan Limit Distance yang sama seperti tombol **Physics**. Tombol **Physics** tidak
  berubah. Kalau maksudmu lain (misalnya DT hanya untuk poni dan telinga, physics saja untuk ekor), bilang.
- Angka ronde 2 di Yvonne (Walk 30 fps, Calm, Limit Distance nyala): DT setelah physics membuat rambut lebih lincah
  dari Physics (ayunan sampai 93 derajat dari animasi, Physics 67), dan ekor tetap mencambuk seperti DT saja. Poni
  tidak masuk wajah; rambut samping menyentuh pipi paling dalam 0,4 cm (57-103 titik-frame, Physics In Place 97).
  Bake ±17-23 detik (Physics lalu DT).
- **Saran:** terasa terlalu lincah atau lemas? Turunkan **Tracking Softness** ke 0,2. Physics sudah tertinggal
  sendiri, jadi 0,4 di atasnya berarti dua kali lemas. Dengan 0,2: wajah seperti Physics (8-70 titik-frame), ayunan
  hampir sama dengan Physics (67-72 derajat), ekor lebih tenang. Bawaan tetap 0,4 (nilai MMR). **W-10:** saran ini
  tidak perlu lagi; ekor dan kain kini tetap Physics, dan 0,4 sudah lebih rapi dari 0,2 versi ini.
- Yang berbeda dari Damped Tracking MMR:
  - Berjalan maju tidak menyeret rambut ke belakang. Di MMR poni Yvonne tertinggal ±10 cm selama berjalan, di Animate
    ±0,3 cm. Yang membuat rambut berayun tetap langkah, naik-turun badan, dan putaran kepala.
  - Mulai dan berhenti berjalan juga tidak menyeret: dulu sampai 11 cm, sekarang paling jauh 4 cm, lalu kembali.
  - **Limit Distance** (checkbox baru di bawah Collide) menjaga poni dari wajah tanpa melompat-lompat.
  - Frame pertama tidak tersentak lagi oleh key pose awal Make Walk.
- Angka ronde 1 di Yvonne (DT saja, After Physics mati; Walk 30 fps, Calm). Rambut di dalam wajah: Damped
  Tracking + Limit Distance 8 titik-frame (paling dalam 0,6 cm), Physics 7-97, Damped Tracking tanpa Limit Distance
  530-3127. Kerlip rambut (makin kecil makin halus): Damped Tracking 5,7-6,5, Physics 2,1-3,3, jadi Damped Tracking
  memang lebih lincah. Bake: Damped Tracking ±8 detik, Physics ±10-16 detik. Detail: `docs/kyoushvi/specs/W-09.md`.
- **Pakai Damped Tracking dengan Limit Distance nyala** (bawaannya nyala): tanpa itu poni bisa masuk ke wajah, juga
  dengan After Physics (Walk Forward tanpa Limit Distance: 3055 titik-frame, sampai 2,6 cm).
  **Tracking Softness** ada di More: 0,4 = rambut MMR, 0 = persis gerak di bawahnya, makin besar makin lambat dan
  lemas.
- Belum ada: (1) Damped Tracking saja (After Physics mati) tidak bertabrakan dengan bahu atau badan. Temanmu
  memasang Limit Distance manual ke bahu (`肩`) untuk rambut samping. Kalau rambut samping masuk bahu, bilang.
  (2) Satu tombol berlaku untuk semua bagian yang nyala, termasuk ekor. Ekor Yvonne dengan Damped Tracking mencambuk
  (rantai 9 tulang), juga dengan After Physics; temanmu memakai physics untuk ekor. (3) Rantai panjang tertinggal
  lebih jauh di ujungnya. **W-10:** (2) dan (3) sudah diperbaiki (ekor dan kain tetap Physics dengan After Physics,
  ekor Damped Tracking saja tidak mencambuk, rantai panjang tertinggal seperti rantai 4 tulang); (1) masih terbuka,
  lihat pertanyaan W-10 (g).
- Pertanyaan: (a) Mau pilihan per rantai, misalnya Damped Tracking untuk poni dan telinga, Physics untuk ekor dan
  rambut panjang? Atau Softness per rantai? (b) Polish sekarang 14 kontrol sebelum More (tadinya 12). Terasa penuh?
  Objects bisa pindah ke More. (c) Pertanyaan "kaku" dari W-08 ronde 2 masih terbuka: kalau yang kaku itu rambut,
  coba Damped Tracking dan bilang hasilnya. (d) Key pose awal Make Walk juga membuat Physics dan Animate Spring
  sedikit tersentak di frame pertama. Diperbaiki juga? (e) After Physics: bawaan Tracking Softness 0,4 (MMR) atau
  0,2 (lebih tenang di atas physics)?
  **W-10:** (a) sebagian: After Physics kini otomatis memberi ekor dan kain Physics dan damped tracking di rambut
  lain; pilihan per rantai belum ada. (d) sudah diperbaiki (PMX Physics dan Animate Spring). (e) saran tetap 0,4,
  lihat pertanyaan W-10 (c). (b) dan (c) masih terbuka.

## Slider arah cahaya Turn / Height (X-14, 4 Des 2026)

- [x] **Sudah dicoba (4 Des 2026, "Sudah, berfungsi").** **Coba:** restart Blender, buka kartu **Character**: di bawah pilihan shader ada baris lampu dengan **Turn**
  (0 = dari depan, angka plus = dari kanan frame, minus = dari kiri, 180 = dari belakang) dan **Height** (plus = dari
  atas, minus = dari bawah). Geser keduanya: AKE, NoTables dan XIYAG ikut, tanpa perlu tahu sumbu.
- Slider selalu menunjukkan arah sebenarnya, juga setelah `Light` kamu putar dengan tangan.
- Animasi: slider tidak bisa di-key langsung (tidak ada titik kuning). Tombol **kunci** di sebelahnya menyimpan arah
  di frame ini. Bila Auto Keying menyala, atau `Light` sudah punya key rotasi, menggeser slider langsung menambah key.
- Preset Shot **Front / Left / Right / Back** tetap ada; slider menunjukkan arah setelah preset (Right = Turn 60).

## Empty `Light` untuk XIYAG (B-41, 4 Des 2026)

- [x] **Sudah dicoba (4 Des 2026, "ya sudah"): XIYAG ikut.** **Coba:** restart Blender, tekan **Apply** dengan **XIYAG** terpilih (juga bila sudah XIYAG), lalu **putar** (R, bukan G) empty `Light`: arah terang XIYAG ikut.
  Animate menambah lampu `Animate XIYAG Sun` yang menempel pada `Light`; lampu itu tidak menerangi apa pun,
  hanya dibaca XIYAG. Jangan dihapus selama XIYAG dipakai. Perbandingan:
  `test-runs\ARKNIGHTS_ENDFIELD\renders\B-41_light_three_shaders.png`.
- [x] **Terjawab (4 Des 2026, "Ya, ikut berubah"):** dengan slider Turn / Height NoTables ikut berubah, jadi
  screenshot tidak perlu lagi. Catatan lama:
- Pertanyaan NoTables: di render headless NoTables ikut berubah saat `Light` diputar (juga di rotasi (180, 180, 0)
  dari screenshot-mu: ±25 % piksel berubah, `B-41_notables_front_top_side.png`). Arah lampu hanya dari
  **putaran**; menggeser `Light` tidak mengubah apa pun (juga di AKE). Dua jebakan yang ditemukan: (1) `testt.blend`
  tersimpan dengan **Fast preview** menyala; di Fast preview modifier `Light` mati di viewport, tekan **Full look**
  dulu. (2) Di front view, **R** memutar `Light` mengelilingi sumbu Y, yang sama dengan arah cahaya dari depan, jadi
  arahnya tidak berubah; pakai slider **Turn / Height** (X-14) atau R lalu Z / X. Kalau NoTables tetap diam di Full
  look, tolong kirim screenshot viewport (mode Material Preview / Rendered) sebelum dan sesudah memutar.

## Pesan "Shader switch failed" yang tidak hilang (B-39, 4 Des 2026)

- [ ] **Coba:** restart Blender, buka `testt.blend`, tekan **Apply**: baris error lama di kartu hilang. Error
  `Face__面: mesh...` itu dari sesi sebelum fix B-38 dan tersimpan di file; di sesi sekarang NoTables dan XIYAG
  sudah berhasil (log Animate 13:24 dan 13:25).

## Bayangan, ambient dan depth rim AKE di Blender biasa (X-13, 4 Des 2026)

- [ ] **Coba:** restart Blender, Apply **AKE** lalu **NoTables** di karakter Endfield. Bandingkan dengan
  `test-runs\ARKNIGHTS_ENDFIELD\renders\X-13_goo_standins.png` (kiri ke kanan: AKE sebelum, AKE baru, NoTables
  sebelum, NoTables baru). Yang berubah: highlight rambut AKE kembali (dulu dikali 0), kulit sedikit lebih gelap
  (ambient abu 0,5, dulu putih penuh), garis depth rim tipis di siluet.
- Yang perlu kamu tahu: aku tidak punya Goo Engine 5.2 di laptop ini, jadi belum ada render Goo sebagai acuan.
  Kalau ambient terasa terlalu gelap/terang, bilang saja; satu angka (`AMBIENT` di grup
  `AKE Shader Info (Blender)`) mengatur semua. Bayangan rambut di wajah tetap mati (butuh depth layar).
- Di Goo Engine: node Goo asli tidak dihapus; link aslinya otomatis kembali saat Apply di Goo.

## Rim light NoTables di Blender biasa (X-12, 4 Des 2026)

- [ ] **Coba:** restart Blender, Apply **NoTables** di karakter Endfield, lalu putar empty `Light` ke samping atau
  belakang: garis putih tipis muncul di pinggir siluet sisi yang kena lampu (dari depan hampir tidak terlihat,
  sama seperti di Goo Engine). Perbandingan: `test-runs\ARKNIGHTS_ENDFIELD\renders\X-12_notables_rim.png`.
- Yang perlu kamu tahu: ini tiruan rim Goo dengan node Blender biasa, mirip tapi tidak sama. Permukaan yang
  menghadap samping (penutup jaket Kay) ikut bergaris putih. Di Goo Engine rim asli NoTables tetap dipakai.
- Pertanyaan bagian AKE yang memakai node Goo: dijawab "Ya, buat ulang", lihat X-13 di atas.

## Shader Endfield ketiga: NoTables (X-11, 3 Des 2026)

- [ ] **Coba:** restart Blender, buka karakter Endfield, di kartu Character pilih **NoTables** lalu **Apply**. File di
  `Downloads\Tangtang TO DISTRIBUTE.blend` sekarang ditemukan sendiri (B-37, 4 Des 2026). Kalau file dipindah dan
  muncul "the NoTables shader file was not found", tekan **Find NoTables File...** dan pilih file itu sekali. Geser **Dirt**
  untuk baju/kulit kotor berdebu. Perbandingan di Kay: `test-runs\ARKNIGHTS_ENDFIELD\renders\X-11_kay_three_shaders.png`.
- Yang perlu kamu tahu: shader inti di file itu **sama persis** dengan AKE bawaan; bedanya setelan per material (wajah
  lebih hangat dan terang, rambut lebih matte dengan highlight oranye pendek, iris lebih redup), noise kotor, dan rim
  light. Rim light-nya memakai node Goo Engine: di Blender 5.2 rim membuat karakter merah muda rata, jadi Animate
  hanya memasangnya di Goo Engine. Rain di file itu (kata pembuatnya: untuk tes) tidak dipakai.
- [x] **Kredit:** shader oleh **NoTables** (jawabanmu, 3 Des 2026), noise kotor oleh **Layla3D**. Dicatat di
  spec X-11 dan di deskripsi pilihan shader. Lisensi shader tidak tertulis di file, jadi isi file tetap tidak masuk
  repo; Animate membacanya dari komputermu saat Apply.

## Model PMX bergaya MMD (B-31, 1 Des 2026)

- [ ] **Coba:** restart Blender, **Set Up Character...** → folder `C:\Users\Raid\Downloads\小刻_运动服\小刻_运动服` (game Arknights: Endfield). Setup harus selesai tanpa error, karakter punya rig (torso, tangan/kaki IK). Cek juga gerak pinggul saat Walk/Dance terlihat wajar.

## Motion dari file teman (W-07) dan video Reference (B-34), 2 Des 2026

- [ ] **W-07:** buka file teman, kartu **No character yet** menampilkan `Rigify rig found: RIG-小刻_arm` > **Use as Motion Source** > isi nama > **Save Motion**; buka file Kay > **Poses & library** > pilih motion > **Apply**. Lepas penanda dengan **X** atau Ctrl+Z.
- [ ] **B-34:** restart Blender, buka file dengan video Reference: video tampil langsung (ukuran penuh), lalu pindah sendiri ke 50 % setelah proxy selesai dibuat (folder `BL_proxy` muncul di samping video).

## Fase 5 terakhir: E-07 (2 Des 2026)

- [ ] **Isi** `docs/kyoushvi/specs/E-07.md`: ukur menit sampai MP4 15 detik jadi dengan Animate, MMD+VMD, dan satu tool dance AI (karakter dan lagu sama). Ini baris terakhir Fase 5; sisanya sudah dibangun.

## Revisi Walk dan mata (W-01, W-02, W-03, W-06 sudah masuk, 2 Des 2026)

- [ ] **W-01:** Kay, Body > Motion > Walk Casual Female > Make Walk: tangan dan lengan baju menjauh dari pinggul. Di More ada **Keep Hands off Hips** (nyala) dan **Arm Spread** (coba 10 atau -5, lalu Update Walk).
- [ ] **W-02:** zoom ke telapak kaki saat tumit menyentuh lantai: berguling rata dengan lembut, tidak diam lalu jatuh.
- [ ] **W-03:** Polish > Make it alive > More > kotak **Eye Glances**: centang untuk lirikan otomatis (terpisah dari Blinks), **Glance Every** 1,8 s, **Glance Reach** 0,18, **Center on Blink**, **Clear Eyes**. Mau bawaannya nyala (sekarang) atau mati?
- [ ] **W-06:** tombol render sekarang **Memory Saver**. Pas, atau lebih suka Low VRAM Mode?
- [ ] **W-04/W-05 (3 Des 2026, Claude):** restart Blender, buka Kay, Walk Casual Female, lalu **Make Hair & Cloth** lagi (Floaty, Collide Body). Lihat: ekor sekarang menggantung dan berayun (tidak lurus seperti bendera), rambut jatuh di punggung tanpa mengembang kiri-kanan, jaket di sekitar lengan tidak berkedip lagi. Floaty sekarang sedikit lebih teredam (0,55, dulu 0,40); kalau terasa kurang melayang, bilang. Belum beres: tali pinggang (`acc__belt`) belum disentuh, masih ada rambut/kain yang menyentuh kulit di beberapa frame (berkurang setengahnya). Gambar sebelum/sesudah: `E:\Keshii\Dev\test-runs\W-04\w04_before_after.png`. Detail: `docs/kyoushvi/specs/W-04.md`.
- [ ] **B-36 arah lampu (3 Des 2026, Claude):** restart Blender, buka Yvonne, **Fast preview**, lalu putar empty `Light` (R) atau pilih Light Left/Right/Back: sisi yang membelakangi lampu sekarang ungu lembut (bayangan dua nada), langsung terlihat di viewport. Lalu **Full look** > Look > **Use Light Direction** sekali: rambut ikut lampu juga (dulu hanya badan). Yang perlu kamu nilai: warna dan ketajaman bayangan Fast preview (terutama di wajah), dan rambut Full look di Front sedikit berbeda dari sebelumnya. Gambar Full look lalu Fast preview Front/Left/Right/Back: `E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\renders\B-36_fast_preview_light.png`.
- [ ] **W-08 PMX physics + batas jarak (3 Des 2026, Claude):** restart Blender, buka Kay, Walk Casual Female, lalu di Hair & cloth ada baris baru **Physics** (Auto / Animate Spring / PMX Physics; hanya untuk karakter dari PMX, MMD Tools harus aktif). Auto = PMX Physics: rigid body dan joint buatan penulis model disimulasikan Bullet seperti Assign Physics MMR (kode sendiri). Rambut hampir tidak masuk kulit lagi (132 -> 1 titik), ekor tetap pakai spring Animate supaya menggantung. Bake lebih lama: ±94 detik (spring Animate ±17 detik). Yang perlu kamu nilai: (1) ujung jaket mengembang seperti rok dan satu tali belakang mencuat mendatar: begitu juga di MMR/file teman, atau perlu diredam? (2) bandingkan dengan file MMR temanmu. Kalau pilih Animate Spring, batas jarak otomatis menjaga rambut dan ekor dari badan (rambut 132 -> 31, ekor 41 -> 8 titik). Detail: `docs/kyoushvi/specs/W-08.md`.
- [ ] **W-08 ronde 2 (3 Des 2026, Claude), dari nilai 6/10 di Yvonne:** restart Blender, buka Yvonne, Make Hair & Cloth dengan Physics = PMX Physics, lalu lihat frame 52 lagi. Yang berubah: (1) poni dan rambut samping dijaga dari wajah setelah Bullet, seperti Limit Distance temanmu tapi otomatis untuk semua tulang dekat wajah (rambut di dalam wajah Yvonne 1088 -> 13 titik); (2) rambut leher/pundak lebih halus (tabrakan cara MMR: flip 53 -> 21); (3) kain yang tidak punya physics di file PMX (lengan baju Yvonne) sekarang ikut badan seperti di MMD, tidak bergetar dan tidak tembus lengan lagi. Ringkasan job menyebut berapa tulang kain yang ikut badan. Pertanyaan: (a) bagian mana yang terasa kaku? Kirim frame atau screenshot. Feel (Calm, dll.) tidak mengubah PMX Physics: redamannya dari file PMX (Yvonne 0,978). Mau slider untuk melonggarkannya? (b) Lengan baju yang ikut badan: pas, atau mau tetap bergoyang (dengan risiko tembus)?

## Revisi Walk dan wajah (W-01..W-04, 2 Des 2026, dikerjakan di Antigravity)

- [ ] W-01 tangan tidak menabrak pinggul (otomatis + slider Arm Spread), W-02 telapak kaki menapak halus, W-03 setelan gerak bola mata sendiri, W-04 rambut/ekor/tali saat Walk, W-05 kain lengan jaket saat Walk. W-06: tombol "Memory Saver (dulu Laptop Safe)" menjadi **Memory Saver** (atau Low VRAM Mode bila kamu lebih suka). Coba setelah di-merge; temuan W-04 lengkap ada di `docs/kyoushvi/specs/W-04.md`.

## Skin tone XIYAG (X-10, 1 Des 2026)

- [ ] **Coba:** restart Blender, buka karakter dengan XIYAG, geser **Skin tone** di kartu Character (ke kanan lebih pucat, ke kiri lebih hangat). Berapa nilai yang pas untuk 小刻? Kalau 1 masih kurang pucat, bilang saja: rentangnya bisa diperlebar.

## XIYAG untuk karakter tanpa preset (X-08, 1 Des 2026)

- [ ] **Coba:** restart Blender, setup 小刻 lagi (shader Endfield: XIYAG). Kartu harus menulis "No XIYAG preset of its own: Mifu's preset with this character's textures". Kalau muncul tombol **Find XIYAG Presets...**, pilih folder `E:\Keshii\Ngedit\3D Asset` sekali saja.
- [ ] **Coba (X-09):** di kartu Character pilih **Look from: Akekuri**, lalu **Apply**: rambut, wajah dan baju dari Akekuri, ekor dari Mifu. Kembali ke AKE lalu XIYAG lagi harus tetap bersih.

## Wajah PMX Endfield (B-33, 1 Des 2026)

- [ ] **Coba:** restart Blender, setup ulang 小刻 (dan Laevatain PMX) dengan shader **AKE**: wajah, mata dan kulit harus memakai teksturnya sendiri, bayangan rambut/mata tipis (bukan hitam pekat).

## Golden suite dan paket tinjauan visual (P0-05, P0-07, 1 Des 2026)

- [ ] **Coba 1 (review pack):** buka `E:\Keshii\Dev\test-runs\review\p0_07_verify\index.html` di browser: contact sheet, turntable, dan video pendek tiap fitur. Klik **Approve** atau **Reject** per fitur; pilihannya tersimpan di `decision.json`. Target: satu fitur selesai ditinjau dalam 2 menit atau kurang.
- [ ] **Coba 2 (tandatangani baseline):** bila gambar-gambar itu benar, tandatangani baseline pertama: `python tools/kyoushvi/review/pack.py --sign-baseline --from E:/Keshii/Dev/test-runs/review/p0_07_verify` (setelah itu perubahan berikutnya dibandingkan dengan baseline ini).
- [ ] **Coba 3 (golden):** `python tools/kyoushvi/golden/compare.py` setelah perubahan: daftar klip acuan yang berubah dan seberapa besar. Tes malam juga menjalankannya dan menuliskannya di laporan pagi.
- [ ] **Putuskan (tidak menghalangi; bawaan sudah dipakai):** (1) klip acuanmu sendiri (D-13): kirim daftar/path bila siap; sekarang tercatat "belum ada". (2) Fluorite ditambah sebagai karakter harness ke-9 untuk pasangan Copy Motion? (sekarang Yvonne → Elyms). (3) ambang gerbang piksel: hampir hitam 35 %, magenta 0,5 %: pas? (4) halaman tinjauan: file statis saja, atau `--serve` (server kecil) supaya `decision.json` tersimpan otomatis?

## Paket rilis (E-01, 1 Des 2026)

- [ ] **Coba 1:** di terminal repo: `python tools/kyoushvi/release.py --changelog --dry-run` → lihat jumlah commit dan usulan versi. Buka `CHANGELOG.md` di akar repo: fitur/perbaikan sejak fork, terbaru di atas.
- [ ] **Coba 2:** `python tools/kyoushvi/release.py --verify` → tunggu ±40 dtk; baris terakhir `verify GREEN` = zip bisa dipasang di Blender bersih dan tes perjalanan lulus di sana. Profil Blender kamu tidak disentuh.
- [x] **Diputuskan (1 Des 2026):** tag `kyoushvi-v0.9.0` untuk keadaan sekarang (versi zip sejak P0-01); rilis berikutnya naik ke 0.10.0. Tag hanya lokal, dibuat supervisor lewat `release.py --tag`.

## Posing di tab (U-06, 1 Des 2026)

- [ ] **Coba 1 (switch IK/FK):** tab **Body**: baris paling atas **Pose Character** + **Face Keys**, lalu **Arm L | Arm R | Leg L | Leg R** + ikon snap. Klik Pose Character, geser `hand_ik.L`, lalu klik **Arm L**: tombol tertekan (FK), lengan tidak bergeser. Putar lengan atas, klik Arm L lagi: kembali IK, tangan tetap di tempat. Ctrl+Z sekali membatalkan satu klik.
- [ ] **Coba 2 (Auto-key, Face Keys):** nyalakan Auto-key lalu ulangi: switch di-key di frame ini, frame sebelumnya tetap. **Face Keys**: key wajah muncul di Dope Sheet bersama tulang yang dipilih; klik lagi untuk menyembunyikan.
- [ ] **Coba 3 (pie, F3):** di Pose Mode tekan **Shift+Q**: pie 6 aksi. F3, ketik `Dance`: muncul `Animate > Make Dance`.
- [ ] **Putuskan (tidak menghalangi):** (1) hotkey pie Shift+Q oke? (2) lutut/siku bisa bergeser ±2,5 mm saat kembali ke IK (stretch IK bawaan Rigify); cukup, atau dicari cara lain? (3) Pose Character kini ada di baris Pose dan juga di Poses & library; hapus yang di library?

## PANDUAN dan file After Effects (E-04, E-06, 1 Des 2026)

- [ ] **Coba 1 (PANDUAN):** buka `docs\kyoushvi\PANDUAN.md` (atau link "user guide" di atas README). Ikuti bagian 2 "Dari scene kosong sampai video MP4" di Blender, dari File > New > General sampai **Play**. Catat langkah yang membingungkan atau nama tombol yang beda dari tulisan.
- [ ] **Coba 2 (After Effects):** buka file dengan lagu (Shot → Song → Add Song...). Tab **Shot** → **Background** → **Alpha**. Di bawah "Transparent: saved as PNG frames with alpha" ada centang **After Effects Files** (sudah nyala). Render Animation (Ctrl+F12). Activity menulis "After Effects files: audio.wav and markers.json in ...".
- [ ] **Coba 3 (di AE):** impor PNG sequence dan `audio.wav`, taruh keduanya di detik 0 komposisi. Klik/ketukan lagu harus pas dengan gerakan (target: meleset paling banyak 1 frame). Matikan centang lalu render ke folder baru: hanya PNG.
- [ ] **Putuskan (tidak menghalangi):** (1) tombol **Copy Debug Info** ada di panel About, yang tersembunyi selama *Show legacy panels* mati (bawaan): About selalu tampil, atau Copy Debug Info pindah ke Activity? (2) `audio.wav` mengikuti suara MP4 (vokal lipsync dimute saat lagu main); perlu `vocal.wav` terpisah untuk AE?

## Template short dan laporan kesiapan (U-10, E-02, 1 Des 2026)

- [ ] **Coba 1 (Dance):** buka file dengan karakter yang sudah di-setup, pilih karakternya. Tab **Shot** > buka lipatan **Templates** (tertutup secara bawaan supaya tab Shot tetap ≤ 12 kontrol) > **Dance** > ikon folder di kolom Song > pilih lagu > **Make Dance**. Tunggu status bar selesai, lalu **Render Video**. Hitung klik (target ≤ 8) dan detik.
- [ ] **Coba 2 (Sing, Showcase, Pose reveal):** **Sing**: pilih lagu dan file vokal (acapella) di satu dialog; mulut ikut vokal, napas, kedip, kamera Face. **Showcase**: satu klik, kamera pelan berputar. **Pose reveal**: simpan/pilih pose di Poses & library dulu, lalu klik Pose reveal.
- [ ] **Coba 3 (Esc):** tekan **Esc** di tengah template: semua yang dibuat template hilang (Activity: "... stopped"). Ctrl+Z setelah template selesai mengembalikan langkah satu per satu. Dance/Idle/lipsync buatanmu dipertahankan (Activity: "kept what was there").
- [ ] **Coba 4 (kesiapan):** Set Up Character (misalnya Changli), buka Setup Report: di bawah ada "Readiness: Changli", satu baris per fitur. `[ok]` = ketemu, `[--]` = tidak ada tapi wajar, `[!!]` = tanda merah. Di Changli ada satu `[!!]`: tulang efek mata ada di koleksi Hair.
- [ ] **Putuskan (tidak menghalangi; bawaan sudah dipakai):** (1) draf template dirender dengan 16 sampel (Fast Render) supaya ≤ 60 dtk; cukup? (2) Readiness perlu kotak sendiri di panel, atau cukup di Setup Report?

## Auto-key, setup otomatis, hasil render, ikon (U-05, U-07, U-08, U-09, 1 Des 2026)

- [ ] **Coba 1 (Auto-key):** tab **Face**, kotak Mouth: tombol **Auto-key** = tombol record merah di Timeline (satu saklar). Nyalakan, frame 10, klik `O` atau `Neutral` atau (Hands) **Relax Hands**; geser timeline lalu kembali: tetap. Matikan: klik hanya menampilkan, tidak ada key.
- [ ] **Coba 2 (setup otomatis):** **Set Up Character** Changli: slider wajah langsung ada; slider tangan dibuat beberapa detik sesudahnya (status bar "Fitting the fist to the hand", Esc membatalkan). Fix Textures hanya muncul bila ada tekstur rusak.
- [ ] **Coba 3 (file lama):** buka salinan file lama: satu tombol **Upgrade this file**, klik, tunggu job tangan; slider tetap dengan nilai dan key-nya.
- [ ] **Coba 4 (hasil render):** tab **Shot** > **Render**: file belum disimpan → tombol **Save .blend now** di atas Render Video. More > **Render Image**: gambar langsung ada di folder video (`still_<frame>.png`). **Open Folder** membuka Explorer dengan file terpilih; **Play** membuka pemutar Windows.
- [ ] **Coba 5 (ikon):** ubah gaya Walk setelah Make Walk: tombol jadi **Update Walk** dengan ikon panah melingkar dan tampak tertekan, tidak merah. Ikon tab Polish, Poses & library, Hands berganti (lihat `docs\kyoushvi\ui\U-09\`).
- [ ] **Putuskan (tidak menghalangi; bawaan sudah dipakai):** (1) tombol mulut dulu selalu key; sekarang hanya bila Auto-key nyala (Blender mulai dengan Auto-key mati). (2) Render Image di frame yang sama menimpa gambar lama, seperti Render Video menimpa video. (3) Ikon baru: Polish = MOD_SMOOTH, Poses & library = ASSET_MANAGER, Hands = HAND, Reference = IMAGE_REFERENCE.

## Nama yang dimengerti dan glosarium (U-04, E-03, 1 Des 2026)

- [ ] **Coba 1 (nama karakter):** Set Up Character Changli: pemilih dan kartu menulis **Changli** (bukan R2T1Changlimd10011). Klik nama di kartu, ketik nama lain, Enter: pemilih ikut berubah. Kosongkan lalu Enter: kembali "Changli".
- [ ] **Coba 2 (slider wajah):** tab **Face** > Expressions & eyes > More > Face Sliders: slider bernama Blink, Wink left, Look up, Smile L, Vowel A...; arahkan mouse untuk melihat nama shape key asli. Cari "blink" atau "e_close".
- [ ] **Coba 3 (nama baru):** tab **Polish** > Hair & cloth: Feel sekarang `Lively | Heavy | Floaty | Stiff | Calm` (hasilnya sama seperti Hair/Cloth/Soft/Stiff/Calm dulu). Di More: **Make Breeze** / **Clear Breeze**. Dance: gaya Sway sekarang **Lean**.
- [ ] **Coba 4 (tanpa perubahan di layar, E-03):** Make Spring lalu Make Walk: Activity menulis "Walk written ..." lalu "Hair & cloth updated for the new walk". Clear Walk: "Walk cleared ..." lalu "Hair & cloth updated now the walk is cleared". Sekali Make Magic: header Make it alive menulis Magic. Bila ada yang beda dari sebelumnya, kirim Copy Debug Info (About).
- [ ] **Putuskan (U-04, tidak menghalangi):** (1) nama Feel `Lively / Heavy / Floaty / Stiff / Calm` cocok? (Natural dan Bouncy terpotong di 280 px.) (2) Folder skin: aturan folder memberi "Mint swimsuit", nama model memberi "Mint". Kartu tampilkan yang mana? Bawaan sekarang: aturan folder. Istilah lain di `docs/kyoushvi/GLOSSARY.md` boleh diganti tanpa merusak file lama.

## Kartu Next, backup harian, tes tiap malam (U-03, P0-02, E-08, 1 Des 2026)

- [ ] **Coba 1 (kartu Next):** restart Blender, File > New. Di atas sidebar Animate muncul kotak "Next: set up a character". Klik **Set Up Character...**, pilih folder karakter.
- [ ] **Coba 2 (fps):** setelah setup, kotak itu bertanya fps `24 | 30 | 60` (30 menyala). Klik satu; tidak ditanya lagi.
- [ ] **Coba 3 (12 klik):** ikuti kotak itu: **Add Song...**, **Make Dance**, **Lipsync from Vocal...** (tombol X bila tanpa nyanyi), **Make Shot Ready**, **Save**, **Render Video**. Hitung kliknya (target 12 atau kurang, 5 menit atau kurang). Kotak hilang setelah video dirender.
- [ ] **Putuskan (U-03, tidak menghalangi; bawaan sudah dipakai):** (1) "rentang pas ke lagu" = scene tetap di dalam lagu, jadi potongan 15 dtk dari lagu panjang boleh; (2) fps ditanya di kotak, bukan pop-up; (3) hanya lipsync yang bisa dilewati dengan X; (4) "karakter di dalam frame" hanya dicek di frame sekarang.
- [ ] **Backup harian (P0-02) [pilih folder]:** pilih folder di luar drive E: (mis. `D:\AnimateBackup`, SSD lain, atau OneDrive). Buka PowerShell biasa dan jalankan (ganti foldernya bila lain):
  `schtasks /Create /TN "Animate\Backup" /SC DAILY /ST 21:00 /F /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File E:\Keshii\Dev\gacha-setup-kyoushvi\tools\kyoushvi\backup.ps1 -Dest D:\AnimateBackup"`
  Tiap 21:00 dibuat `animate-<tanggal>.bundle` (±243 MB, 3 dtk), 14 terakhir disimpan. Cek: `backup.ps1 -Dest D:\AnimateBackup -Check` harus `GREEN`. Aset game, .blend dan VMD tidak ikut.
- [ ] **Tes tiap malam (E-08):** jalankan `schtasks /Create /TN "Animate\Nightly" /SC DAILY /ST 02:00 /F /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File E:\Keshii\Dev\gacha-setup-kyoushvi\tools\kyoushvi\nightly.ps1"` (ganti jam bila laptop biasanya mati). Pagi hari buka `reports\nightly\laporan-<tanggal>.md`: HIJAU/MERAH di atas, baris merah dulu.
- [ ] **Repo (E-05, opsional):** perintah sparse checkout untuk membuang ±95 MB dokumen website upstream ada di `docs/kyoushvi/specs/L-tools-handoff.md`.

## Sidebar baru B3: 5 tab tugas (U-02, 1 Des 2026)

Pilihanmu D-7 = B3 kini terpasang di add-on asli. Restart Blender dulu.

- [ ] **Coba 1 (file lama):** buka file lama. Tab yang tersimpan terbuka di tab baru yang berisi section yang sama.
- [ ] **Coba 2 (Body, Polish):** pilih karakter → **Body** → **Make Walk**. Lalu **Polish** → **Make Magic**, lalu **Make Hair & Cloth**.
- [ ] **Coba 3 (Face, Shot):** **Face** → tombol folder **Lyrics** + **Make Lipsync**. **Shot** → **Make Shot Ready**, lalu **Render Video** / **Preview Video (50%)**.
- [ ] **Coba 4 (Reference):** ikon Reference di bar atas (sebelah gear) membuka video referensi dari tab mana pun.
- [ ] **Coba 5 (lebar 280 px):** sempitkan sidebar ke ±280 px: tidak ada tulisan yang terpotong "…".
- [ ] **Putuskan (tidak menghalangi):** (1) baris Feel memakai nama preset asli Hair/Cloth/Soft/Stiff/Calm, bukan Natural/Soft/Bouncy/Stiff seperti di mockup (mengganti nama = mengubah fitur rambut/baju). (2) Laptop Safe tetap tombol, bukan checkbox seperti di mockup. Default: keduanya dibiarkan.

## Rok PMX dan tabrakan dengan mobil/kursi (R8, 27 Nov 2026)
File 17 (Laevatain duduk di sayap mobil). Restart Blender dulu, lalu di Hair & cloth:
1. Klik **Skirt Follows Legs** dua kali (mati lalu nyala): sekarang rok `スカート_*` ikut ditemukan.
2. Pastikan **Collide with Body** dan **Collide with Objects** (baru) menyala, lalu **Make Spring** (±1 menit).
3. Cek di kamera: rok rebah di pangkuan dan di atas sayap, tidak lagi menembus paha; ekor mantel tidak tenggelam
   jauh ke mobil (sisa beberapa cm di ujung ekor yang lebar).
- Asumsi: Collide with Objects default nyala untuk semua karakter; objek yang bergerak/berubah bentuk dilewati.
- Bila kain mantel (`spring_base__*`) terlalu bergoyang, ganti Cloth feel ke Calm/Stiff.
- R8b: getar "riak air" saat Collide with Objects diperbaiki; Breeze di rok lebih kecil dan slider Strength/Speed langsung berlaku. Sway lama: klik Make Sway sekali lagi.

## Rok/kain saat duduk: Skirt Follows Legs (21 Nov 2026)
Restart Blender dulu. Spec: `specs/R7-skirt-follow.md`; bug: `BUGS.md` B-29.
- [ ] Buka file Elyms yang duduk, *Hair & cloth* → klik **Skirt Follows Legs** (tombol menyala). Rok dan ekor mantel di
  dekat paha langsung ikut naik sebagian bersama paha, juga tanpa spring. Lalu **Make Spring** (atau Update Spring)
  supaya ayunannya dihitung di sekitar posisi rok yang baru. Diukur di Elyms dengan pose duduk tiruan: rok yang tadinya
  menembus paha 5,5 cm kini paling dalam 2,2 cm (sisa di panel samping dekat pinggul), kain tidak lagi terlempar 28 cm.
- [ ] Kurang menutup atau terlalu ikut? Sebutkan bagian roknya (depan, samping, belakang): bagian ikut paha bisa disetel.
  Klik tombolnya lagi untuk mematikan: rok kembali tergantung dari pinggul persis seperti dulu.
- [ ] Catatan: spring di Blender-mu kini versi L-spring (Q-10/11/12) yang sudah di-merge; Make Spring di Elyms ±53 dtk.

## Dance: kaki duduk dan Side / Up-down (21 Nov 2026)
Restart Blender dulu (kode add-on berubah). Spec: `specs/R6-dance-xy.md`; bug: `BUGS.md` B-27.
- [ ] **Kaki duduk (B-27):** buka file Elyms (`NOVEMBER\13`), Motion → Dance → **Make Dance** (atau **Update
  Dance**). Kakinya tetap seperti pose dudukmu: kaki tetap FK, hanya menekuk sedikit di tiap pantulan supaya telapak
  tidak bergeser (diukur di file-mu: ≤ 0,5 mm, lutut tidak lagi berayun). Kaki FK yang kamu animasikan sekarang juga
  boleh (dulu Make Dance menolak).
- [ ] **Side (X) / Up-down (Y) (R6):** setelah Make Dance, kotak Dance punya dua slider. Side (X) = goyang kiri-kanan,
  Up-down (Y) = pantul atas-bawah (0 = tidak ada, 1 = normal, 2 = dua kali). Contoh "hanya memantul mulai frame 120":
  ke frame 119, klik ◆ di Side (X); ke frame 120, geser Side (X) ke 0, klik ◆; lalu **Update Dance**. Key-nya milikmu:
  Clear Dance tidak menghapusnya. Di file Elyms: X = 0 → geser samping 0,0 mm, Y = 0 → pantulan 0,0 mm.
- Catatan B-28 (kaki **IK** Elyms menekuk ke samping): diperbaiki untuk karakter yang di-setup mulai sekarang, lihat
  bagian berikutnya.

## Kaki IK NTE: lutut menekuk ke depan (B-28, 21 Nov 2026)
Restart Blender dulu (kode add-on berubah). Bug: `BUGS.md` B-28.
- Penyebab: kaki Elyms hampir lurus saat rest (lutut 0,3 mm di depan garis pinggul-pergelangan), jadi Rigify memakai
  sumbu tulang dari game yang menghadap depan-belakang. Akibatnya kaki IK menekuk ke samping dan memendek, dan Walk
  tidak menekuk lutut. Nanally dan Mint tidak kena.
- Sekarang Set Up Character NTE memberi kaki yang lurus tekukan kecil ke depan sebelum rig dibuat (lutut Elyms
  bergeser 4,1 mm). Elyms hasil setup baru: lutut IK maju 25,6 cm saat `foot_ik` diangkat 25 cm (dulu ke samping
  17-18 cm), dan Walk menekuk lutut seperti Changli (16,3 vs 16,4 cm).
- **Keputusan (asumsi, tidak menghalangi): rig yang sudah di-setup tidak diperbarui otomatis.** Engsel lutut tertanam
  di semua tulang kaki rig (ORG, DEF, MCH, FK, IK). Mengubah roll paha di rig lama mengubah arti setiap key FK kaki
  (misalnya pose duduk Elyms di file 13), jadi pekerjaanmu bisa berubah diam-diam. Kaki FK (pose duduk, Dance sejak
  B-27) tidak terkena B-28.
- [ ] Kalau mau memakai IK atau Walk dengan Elyms di file lama: *Set Up Character* Elyms lagi (rig baru). Animasi rig
  lama bisa dibawa lewat Poses & library → From → **Copy Motion** (belum diuji untuk kasus ini).
- [ ] Coba di rig Elyms baru: pilih `foot_ik.L`, geser ke atas (G, Z). Lutut harus maju, bukan ke samping. Lalu
  **Make Walk**: lututnya menekuk ke depan.

## Fase 1 (20 Nov 2026)
Hasil Fase 1 dari `ROADMAP-10.md`, per lane yang sudah di-merge ke `kyoushvi/main`. Semua tidak menghalangi.

### Setup: scene guard, undo, audit kedua, shader WuWa (S1-10, S1-11, S1-12)
Spec: `specs/S1-10.md`, `specs/S1-11.md`, `specs/S1-12.md`.
- [ ] **Restart Blender dulu** (kode add-on berubah). Semua tes otomatis hijau (61 tes gate + 7 tes S1-1x + 4 cek
  berjendela).
- [ ] **Coba 1 (S1-10):** buka scene baru, *Set Up Character* karakter WuWa (misal Changli). Cek *Shot options*/Render:
  harus **30 fps**, bukan 60. Kartu shader harus menulis **Gustling Waters** tanpa baris info.
- [ ] **Coba 2 (S1-10):** di scene itu atur Shot Background = **Alpha**, Look = **Night**, Light = **Left**, lalu
  nyalakan **Fast preview**. Lalu *Set Up Character* kedua (Yvonne atau Nanally). Yang harus terlihat: fps tetap 30;
  warna dan compositor scene tidak berubah; render PNG tetap transparan. Karakter baru ikut gelap Night, ikut Fast
  preview, dan untuk WuWa/Endfield cahayanya ikut dari kiri. Di Activity muncul baris *Kept this scene's look (...)*.
  Di bawah Setup Report ada kotak dengan tombol **Use <game> Look**. Tombol itu memberi scene warna/compositor game
  baru; fps 30 dan Alpha tetap.
- [ ] **Coba 3 (S1-11):** setelah karakter muncul, tekan **Ctrl+Z**: hanya karakter itu yang hilang.
  **Ctrl+Shift+Z**: karakter kembali.
- [ ] **Coba 4 (S1-11):** klik *Set Up Character*, lalu selama setup berjalan buka file lain (*File > Open*). Activity
  harus menulis *Opening a file stopped the setup of ...*. Lalu *Set Up Character* lagi di file baru: karakter harus
  muncul (dulu harus restart Blender).
- [ ] **Coba 5 (S1-12):** pasang Changli lalu Jinhsi di satu scene, Look = **Night**. Kedua wajah harus gelap kira-kira
  sama (tes otomatis: 48 % dan 44 %; sebelumnya wajah Jinhsi tidak berubah sama sekali). Eye Glow juga mengenai kedua
  mata.
- [ ] **Jonn** sekarang tertulis *Jonn (experimental)* dan tidak dipasang otomatis. Kalau mau mengecek: pilih Jonn >
  Apply, lalu lihat apakah karakter hitam di viewport (Material Preview/Rendered). Kabari hasilnya; itu syarat Jonn
  boleh jadi pilihan biasa.
- Yang diketahui belum bisa: preset Light (Left/Right/Back) tidak memutar cahaya karakter NTE, karena empty
  *Light Direction* NTE tidak ikut masuk scene saat setup. Setup Report kini mencatatnya sebagai note *Light direction
  missing*. Mode Direct (legacy) juga masih memberi 60 fps.

### Rambut & baju: Make Spring lebih cepat, rambut ikut motion (S1-20, S1-21)
Spec: `specs/S1-20.md`, `specs/S1-21.md`.
- [ ] **Restart Blender dulu** supaya kode baru termuat.
- [ ] **Coba 1 (S1-20):** buka file Changli atau karakter lain yang punya walk panjang. Di *Hair & cloth* pilih
  Bones = **Both**, **Collide** on, lalu klik **Make Spring**. Yang dilihat: Blender tetap bisa digambar, status bar
  menulis `Make Spring: frame … · % · Esc to stop`, mesh hilang sementara lalu kembali. Untuk 900 frame kira-kira
  15-20 detik (dulu ±1,5 menit). Hasil rambut harus sama persis dengan dulu.
- [ ] **Coba 2 (S1-20):** tekan **Esc** di tengah bake: tidak ada yang berubah dan Activity menulis
  `... stopped ... Nothing was changed`.
- [ ] **Coba 3 (S1-20):** nyalakan **preview range** di timeline (misal 300-450), lalu Make Spring: hanya frame itu
  yang di-bake, key di luar tidak berubah. Tulisan frame di bawah tombol Make Spring kini ikut menunjukkan preview range.
- [ ] **Coba 4 (S1-20):** key satu pose rambut sendiri, lalu Make Spring, lalu Clear (**Clear Spring** / Clear Hair &
  cloth). Key rambut buatanmu harus kembali utuh.
- [ ] **Coba 5 (S1-20):** matikan **Hair Moves**, lalu Make atau Update Walk: rambut tidak di-bake ulang (lebih
  cepat) dan tombol berubah jadi **Update Spring** yang menyala. Nyalakan lagi, lalu klik Update Spring.
- [ ] **Coba 6 (S1-21):** Make Spring di frame 1-100, lalu buat walk yang lebih panjang: rambut ikut di-bake sampai
  akhir walk.
- [ ] **Coba 7 (S1-21):** **Clear Walk**: rambut langsung diam lagi (spring di-bake ulang sendiri).
- [ ] **Coba 8 (S1-21):** **Make Sway** (di More) pada rambut yang sudah di-spring sekarang memunculkan dialog
  `Replace the spring with Sway?`. Pilih **Clear Spring and Sway**: spring dihapus lalu sway dipasang, rambut tidak
  lagi terpelintir.
- Yang diketahui belum: biaya awal (collider) masih ±0,6 dtk di Changli, target < 0,3 dtk. Make Chest masih memakai
  rentang scene, bukan preview range (dikerjakan bersama baris dada Q-13).

### Gerak: Walk, Idle, Dance (S1-30, S1-31)
Spec: `specs/S1-30.md`, `specs/S1-31.md`.
- [ ] **Restart Blender dulu** (add-on dimuat lewat junction, perubahan kode baru aktif setelah restart). Saat membuka
  file lama, Activity menulis satu baris *Upgraded this file ... in seconds*: Cycle Length, Breath Length dan Delay
  lama (frame) diubah ke detik.
- [ ] **Coba 1 (S1-30, B-21):** di scene 60 fps hasil setup WuWa/Endfield, *Motion > Walk > Make Walk*. Jalan Casual
  sekarang sekitar 111 langkah/menit di 24, 30 maupun 60 fps (dulu sekitar 277 di 60 fps). Di More, Cycle Length
  sekarang dalam detik (Casual 1,08 s); di bawahnya tertulis detik, frame dan langkah per menit di fps scene.
- [ ] **Coba 2 (S1-30):** buat lipsync atau pose jari dulu, lalu Make Walk, Update, dan Clear. Key wajah dan jari harus
  tetap utuh. Key badanmu sendiri di frame walk disembunyikan selama walk ada dan kembali saat Clear.
- [ ] **Coba 3 (S1-30):** putar root karakter (misalnya 19 derajat), lalu Make Walk *In Place*: root tidak bergeser.
  Mode *Forward*: karakter berjalan ke arah hadapnya. Clear: root kembali ke posisi semula.
- [ ] **Coba 4 (S1-30):** lihat tumit. Foot roll (tumit lalu ujung kaki) sekarang benar-benar bergerak di rig Rigify;
  dulu hampir diam. Kalau terasa aneh, beri tahu, karena perbaikan langkah kaki (double support, kaki meluncur) masih
  dijadwalkan di Q-01.
- [ ] **Coba 5 (S1-30):** *Motion > Idle > Make Idle*. Idle sekarang lapisan sendiri (*Animate Idle* di NLA). Coba Make
  Walk di awal, lalu Make Idle dan Clear Idle: walk dan key kepalamu tidak boleh hilang. Napas default 4 dtk (15 per
  menit); di bawah Breath Length tertulis frame dan napas per menit di fps scene.
- [ ] **Coba 6 (S1-31):** Dance dengan dua karakter (misalnya setelah Copy Motion): pilih karakter A, geser Strength (di
  More, kini di bawah tulisan *Changes this character right away*). Hanya dance A yang berubah, dan saat memilih B
  slider menunjukkan Strength milik B. Saat menggeser, ayunan dada baru diperbarui setelah slider dilepas sebentar;
  geseran harus tetap lancar.
- [ ] **Coba 7 (S1-31):** Dance setelah Apply pose dari library (kaki jadi FK): Make Dance sekarang mengubah kaki ke IK
  dengan pose yang sama, sehingga telapak tidak masuk lantai saat dip. Activity menyebutnya. Kalau kaki dianimasikan FK
  di frame dance, Make Dance berhenti dan meminta kaki diubah ke IK dulu. Perhatikan lutut: posisi telapak dijaga
  persis, tapi arah lutut bisa sedikit berbeda.
- [ ] **Coba 8 (S1-30):** Overlap (*Make it alive > More > Delay*): Delay sekarang dalam detik (default 0,067 s) dan
  dibulatkan ke frame utuh.
- Yang diketahui belum: walk belum punya double support, kaki masih meluncur ±6 cm dan meletup saat menapak di 24/30
  fps (Q-01). Dengan Chest Bounce menyala, Make Walk/Idle masih menimpa key dada buatanmu dan Clear tidak
  mengembalikannya (dikerjakan di baris dada). Ctrl+Z setelah menggeser Strength kembali ke sebelum geseran; Redo bisa
  menampilkan Strength baru dengan ayunan dada lama sampai perubahan berikutnya.

### Magic: Update dan Undo tidak merusak pekerjaanmu (S1-40)
Spec: `specs/S1-40.md`.
- [ ] **Restart Blender dulu** (add-on dimuat lewat junction, kode baru aktif setelah Blender ditutup dan dibuka lagi).
  Tombolnya kini bertuliskan **Make Magic**.
- [ ] **Coba 1:** buka file karakter yang sudah punya animasi. Di section *Make it alive* tekan **Make Magic**. Lalu buat
  Lipsync (*Face & mouth*) dan key satu pose tangan.
- [ ] **Coba 2:** ubah *Magic Strength* (di More). Tombol menyala **Update Magic**; tekan. Lipsync dan key tanganmu harus
  tetap ada. Baris Activity berbunyi *Magic updated ... made again overlap, breathing; kept as they were ...*. Kalau
  tidak ada yang berubah, Activity menulis *Magic is already up to date* dan tidak ada key yang berubah.
- [ ] **Coba 3:** tekan **Undo Magic** (panah melingkar di header section). Animasi kembali seperti sebelum Magic, dan
  lipsync serta key tangan tetap ada.
- [ ] **Coba 4 (tes pengaman):** di *Outliner > Blender File > Actions*, hapus *Animate Magic backup <nama>*. Tekan
  Make Magic atau Undo Magic: harus muncul baris merah dan tidak ada yang berubah. Di bawah tombol Magic kini muncul
  kotak merah dengan tombol **Forget Magic** (sudah dipasang di panel; F3 tidak perlu lagi). Tekan: key tetap, dan
  Magic bisa dibuat lagi.
- [ ] **Coba 5 (file lama):** buka file yang sudah kena Magic sebelum versi ini, lalu tekan Undo Magic. Activity
  menulis berapa kurva kembali dan berapa kurva yang kamu ubah setelah Magic dibiarkan. Salinan lamanya disimpan
  sebagai action biasa hanya bila ada kurva yang dibiarkan.
- [ ] **Coba 6 (NTE/Endfield):** Make Magic lalu Undo Magic di karakter yang rambut/bajunya bernama pinyin (misalnya
  `piaodai` di Yvonne). Dulu untaian itu tertinggal setelah Undo Magic. Sudah diperbaiki dan diukur di Yvonne; semua
  untaian harus kembali diam seperti sebelum Magic.
- Perlu diketahui: setelah Magic, tombol *Hair & cloth* bisa menyala **Update**. Sebabnya: baju di Magic memakai Feel
  *Cloth*, sedangkan *Cloth Feel* di panel default-nya *Hair*. Pilihannya ada di bagian *Perlu keputusan*.
- Yang diketahui belum: Magic masih berjalan langsung (8-12 detik di karakter asli, terutama bake rambut), tanpa
  progress bar dan tanpa Esc. Overlap masih menggeser waktu key; lapisan lag dari pose (Q-04) menyusul.

### Copy Motion dan library: lebih cepat, bisa Esc, IK/FK hanya di frame salinan (S1-50)
Spec: `specs/S1-50.md`.
- [ ] **Restart Blender dulu** (add-on dimuat dari kode baru).
- [ ] **Coba 1:** buka file dengan dua karakter, pilih karakter tujuan di pemilih *Character* (Pose Mode ikut pindah ke
  dia), lalu di *Poses & library*: From = karakter sumber, Hair off, klik **Copy Motion**. Status bar sekarang
  menunjukkan `Copy Motion: copying frame N · x % · about N s left · Esc to stop` dan Blender tetap bisa digambar. Di
  laptop ini 3600 frame Changli → Yvonne butuh sekitar 26 detik (dulu 170 detik).
- [ ] **Coba 2:** tekan **Esc** di tengah jalan: karakter tujuan harus kembali persis seperti sebelum klik (key, IK/FK,
  slider tangan, rotation mode). Activity menulis *Copy Motion stopped at .. %. Nothing was changed*. Satu
  pengecualian: kalau karakter itu belum punya face slider, slider itu dibuat dulu dan tetap ada.
- [ ] **Coba 3 (yang sengaja berubah, tolong dicek):** (1) setelah Copy Motion atau Apply motion, lengan/kaki hanya FK
  di frame salinan; di luar itu IK/FK tetap seperti sebelumnya. (2) Hand slider karakter tujuan jadi 0 hanya di frame
  salinan, key slider miliknya di luar tetap ada (dulu melandai ke 0). (3) Chest dan shoulder yang memakai Euler
  (Rigify: XYZ/YXZ) tetap Euler, jadi key lama di luar salinan tetap jalan. (4) Apply pose dengan Insert Keyframe: FK
  mulai dari frame pose saja; frame sebelumnya tidak berubah.
- [ ] **Coba 4:** Copy Motion yang kedua di rentang yang sama mengganti salinan pertama (tidak menumpuk). Satu
  **Ctrl+Z** membatalkan seluruh Copy Motion (langkah undo *Copy Motion*). Apply pose kini punya langkah undo
  *Apply Pose* sendiri.
- Yang diketahui belum: kalau hair & cloth ikut di-bake ulang (Hair on), tahap *hair & cloth* masih satu langkah
  panjang: Esc baru terasa setelah tahap itu selesai (menunggu pekerjaan lane spring). Key arah mata masih ditulis di
  luar lapisan *copy*: key kontrol mata buatanmu di frame salinan tertimpa dan hanya kembali lewat Ctrl+Z.

### Ragdoll: Clear mengembalikan animasi, fisika sama di semua fps (S1-60)
Spec: `specs/S1-60.md`.
- [ ] **Restart Blender dulu** (add-on dipasang lewat junction, kode baru baru terbaca setelah restart).
- [ ] **Coba 1 (Clear):** buka file karakter (WuWa/Endfield/NTE), tab Animate > *Motion* > **Make Walk** di frame 1.
  Pindah ke sekitar frame 40, section *Ragdoll* > **Limp** > **Make Ragdoll**, lalu putar: selama jatuh pinggul, leher,
  bahu dan spine diam. Tekan **Clear** (header section Ragdoll): walk harus kembali utuh di frame jatuh tadi, tidak ada
  lagi bagian yang beku. Activity menulis *N ragdoll keyframes removed, M of your keys and settings back*.
- [ ] **Coba 2 (key sendiri):** kalau punya key sendiri di frame itu (misalnya key kepala atau chest Euler), cek juga:
  setelah Clear key itu kembali dan chest tetap Euler. Saklar IK/FK kembali seperti sebelum Make.
- [ ] **Coba 3 (Powered di 60 fps):** di scene 60 fps (WuWa/Endfield) dengan benda penabrak (**Add Selected**):
  dorongannya kini sama dengan di 30 fps. Dulu di 60 fps otot jauh lebih kaku dan karakter uji bisa terlempar 6 m.
  Otot sekarang terasa lebih lunak di 60 fps; kalau terlalu lembek, naikkan *Muscle* dan beri tahu nilai yang terasa pas.
- [ ] **Coba 4 (file lama):** ragdoll di file lama (dibuat sebelum versi ini): Clear tetap menghapusnya dan kontrol yang
  beku bisa bergerak lagi, tetapi key walk yang dulu terhapus tidak bisa kembali (pesan Clear menyebutnya; Ctrl+Z bisa
  kalau masih di sesi yang sama).
- Yang diketahui belum: setelah Clear, dada (*Chest Bounce*) masih memantul seperti sedang jatuh, karena re-bake
  otomatis hanya jalan setelah Make, tidak setelah Clear (bukan di modul ragdoll). Sementara ini tekan Make/Update di
  *Hair & cloth* untuk bake ulang dada.
- Yang diketahui belum: *Length* ragdoll masih dalam frame (72 frame = 2,4 dtk di 30 fps, 1,2 dtk di 60 fps).
  Perubahan ke detik menunggu lane UI. Make Ragdoll juga masih berjalan langsung (2,4-2,9 dtk di karakter asli), tanpa
  progress bar dan tanpa Esc.

### Lipsync dan Face Sliders: Update di tempat asalnya, vokal per karakter, slider NTE yang aman (S1-70, S1-71)
Spec: `specs/S1-70.md`, `specs/S1-71.md`.
- [ ] **Restart Blender dulu** (add-on dipasang lewat junction, kode baru baru terbaca setelah restart).
- [ ] **Coba 1 (Update):** Make Lipsync di frame 1, geser playhead ke frame 90. Di bawah tombol tertulis
  *from frame 90 · replaces frames 1–...*. Ubah *Mouth Strength*: tombol jadi **Update Lipsync** merah dan tulisan di
  bawahnya *Update: frames 1–..., where it was made*. Klik. Yang harus terlihat: di timeline tetap SATU strip vokal dan
  masih di frame 1, mulut bergerak mulai frame 1 (bukan 90), dan Activity menulis *Lipsync updated at frames 1-...
  (where it was made)*.
- [ ] **Coba 2 (Make lagi):** Make Lipsync lagi di frame lain (misalnya 90): lipsync lama hilang seluruhnya, strip vokal
  pindah ke frame 90 (tidak bertambah), dan Activity menulis *(replaces the one at frames ...)*.
- [ ] **Coba 3 (key mulut buatanmu):** key slider mulut (atau klik tombol mulut A/I/U...) di dalam rentang lipsync,
  lalu Make Lipsync. Activity menyebut *N of your own keys ... set aside*. Setelah Clear Lipsync, key-mu kembali persis
  dan tidak ada key lipsync yang tersisa.
- [ ] **Coba 4 (duet):** dua karakter, masing-masing Make Lipsync dengan vokalnya sendiri. Muted dan Remove Vocal (ikon X)
  di satu karakter tidak menyentuh vokal karakter lain. Kalau keduanya memakai file vokal yang sama di frame yang sama,
  mereka berbagi satu strip, dan Remove Vocal di karakter pertama membiarkan strip itu untuk karakter kedua.
- [ ] **Coba 5 (dua salinan vokal):** kalau ada dua salinan file vokal yang sama saling menumpuk di timeline, Activity
  memberi peringatan dengan nama strip dan frame-nya, dan di panel muncul satu baris merah di bawah baris vokal (hanya
  di karakter pemilik vokal itu). Perbaikannya: Remove Vocal, lalu Make Lipsync.
- [ ] **Coba 6 (NTE, Nanally/Mint):** di file lama tombol berubah jadi **Update Face Sliders**. Klik: slider TD_Pout dan
  semua jawOpen_..._CLO hilang dari daftar. Kalau salah satunya pernah kamu key, slider itu tetap ada dengan ikon
  peringatan (key-mu tidak dihapus); sebaiknya jangan dipakai karena mesh mulut terlipat. Di karakter baru, Make Face
  Sliders langsung melewatinya, dan Activity menulis berapa key yang dilewati. Copy Motion dari karakter NTE juga tidak
  lagi menyalin key itu.
- [ ] **Coba 7 (Clear Face Sliders):** sekarang bertanya dulu, misalnya *This deletes 7 face keys ... Ctrl+Z brings them
  back*. Klik Clear untuk lanjut. Kalau tidak ada key dan semua slider di 0, Clear langsung jalan tanpa bertanya.
- Yang diketahui belum: key mata EL_*_CLO di NTE belum dinilai aman atau tidak (di luar SETUP-V4, dibiarkan seperti
  sebelumnya).

### Shot: MP4 bersuara, slot Song, kamera yang kamu geser tetap di tempatnya (S1-80, S1-81)
Spec: `specs/S1-80.md`, `specs/S1-81.md`.
- [ ] **Restart Blender dulu** (add-on dibaca dari repo utama lewat junction, kode baru baru terbaca setelah restart).
- [ ] **Coba 1 (kamera tetap):** tab Shot, tekan Make Shot Ready. Masuk ke tampilan kamera (Numpad 0), lalu geser dan
  putar kamera dengan tangan (G, R), misalnya ke sudut 3/4. Ganti Format 9:16, lalu 4:5, lalu 1:1. Yang dicek: posisi
  dan sudut kamera tidak berubah, hanya zoom/shift yang menyesuaikan supaya karakter tetap utuh di frame. Di bawah
  tombol muncul *Camera kept (you moved it)* dengan tombol **Reframe**. Tekan Render All Formats: semua video dirender
  dari sudutmu. Reframe mengembalikan framing otomatis Animate, dan Ctrl+Z membatalkannya.
- [ ] **Coba 2 (MP4 bersuara):** tekan Make Shot Ready lagi supaya pengaturan output baru terpasang (H.264 kualitas
  High, AAC 48 kHz stereo). Render Video, lalu putar MP4-nya di HP. Lagu atau vokal di timeline sekarang terdengar di
  video. Tab Render menulis satu baris tentang suara video, misalnya *Sound: lagu.mp3* atau *No sound on the timeline*.
- [ ] **Coba 3 (slot Song):** tab Shot, paling atas: **Add Song...**, pilih lagu. Scene langsung sepanjang lagu, dan di
  bawah nama lagu tertulis *Beat from: lagu.mp3*: Dance mengikuti ketukannya. Kalau scene dibuat lebih pendek, muncul
  baris merah dengan dua panjang (scene dan lagu) dan tombol **Fit to Song**. Ikon X = Remove Song (panjang scene tetap).
- [ ] **Coba 4 (render dengan lagu dan vokal):** dengan lagu dan vocal stem Lipsync di timeline, Render Video. Saat render,
  vocal stem Lipsync dan suara video referensi otomatis di-mute supaya lagu tidak dobel, lalu menyala lagi setelah
  render selesai atau setelah Esc. Yang dicek: di MP4 hanya lagu yang terdengar, vokal tidak dobel, dan setelah render
  vokal di timeline berbunyi lagi.
- Yang diketahui belum: bila vocal stem Lipsync ada di channel di bawah lagu, Dance masih bisa mengikuti vokal (panel
  memberi baris merah *Dance follows ... (the vocal stem), not the song*). Perbaikannya ada di Dance (Q-02, sudah di-merge 27 Nov 2026: slot Song menang). Untuk
  sementara, tambahkan lagu lebih dulu atau pindahkan vokal ke channel di atas lagu. Render PNG + alpha tetap tanpa
  suara (E-06).

### Fast preview: render tetap tajam, preferensi kembali, rename aman (S1-90)
Spec: `specs/S1-90.md`.
- [ ] **Restart Blender dulu** (kode add-on baru dibaca saat start).
- [ ] **Coba 1 (render tajam):** buka Changli. Di Animate, klik gear di sebelah **Full look | Fast preview**, centang
  **Limit Textures to 1K**, lalu klik Fast preview. Tekan F12: wajah harus setajam render Full look (sebelumnya buram
  karena tekstur 1K ikut ke render). Selama render, Blender menunggu sampai selesai (Lock Interface). Ini perilaku baru
  dan disengaja: viewport tidak berebut data dan VRAM dengan render. Setelah render selesai atau dibatalkan (Esc),
  viewport kembali ringan.
- [ ] **Coba 2 (preferensi kembali):** buka Edit > Preferences > Viewport > Textures > Limit Size. Selama Fast preview +
  limit nilainya 1024. Nilainya harus kembali ke milikmu sendiri (biasanya Off) setelah salah satu dari ini: klik Full
  look, Ctrl+Z sampai sebelum Fast preview, membuka file lain, atau keluar Blender lalu membukanya lagi. Di gear juga
  tertulis *Textures limited to 1K until Full look* selama limit terpasang.
- [ ] **Coba 3 (rename):** rename mesh karakter (misalnya Body jadi Body2) saat Fast preview menyala, lalu klik Full
  look: outline dan modifier lain harus muncul lagi. Sebelumnya outline tetap mati.
- [ ] **Coba 4 (ray tracing):** ray tracing EEVEE kini juga dimatikan di viewport Fast preview. Hasil ukur kecil: Changli
  kira-kira 42 jadi 44 fps, Nanally tidak berubah. Render tetap memakai ray tracing scene.
- Yang diketahui belum: Nanally di Fast preview hanya sekitar 16 fps di laptop ini (Full look 5 fps), masih di bawah
  24. Ini dikerjakan di X-02, bukan di baris ini. Nilai asli Limit Size disimpan di catatan
  `<config>/animate/fast_preview.json`, bukan di preferensi add-on (Blender 5.2 tidak mengizinkan properti baru di
  preferensi add-on dari file fork); crash sungguhan dengan preferensi tersimpan belum dites ujung ke ujung.

### Tombol X bertanya dulu, tab tidak mengotori Undo (S1-95)
Spec: `specs/S1-95.md`.
- [ ] **Restart Blender dulu** (kode add-on baru dibaca saat start).
- [ ] **Coba 1 (X yang menghapus):** buat Hand Sliders, lalu klik Key Hands di beberapa frame. Klik X kecil di header
  Hands. Harus muncul popup **Clear Hand Sliders?** dengan jumlah slider dan keyframe, misalnya *Removes 14 hand
  sliders and their 42 keyframes*. Tekan Esc atau klik di luar popup: tidak ada yang berubah. Arahkan mouse ke X tanpa
  klik: tooltip menulis angka yang sama.
- [ ] **Coba 2 (Hair & cloth dan Motion):** lakukan hal yang sama di Hair & cloth (setelah Make Spring) dan di Motion
  (setelah Make Walk). Popup menyebut keyframe spring/walk dan keyframe dada terpisah, dan bila Clear itu
  mengembalikan key yang tadinya tertutup (key buatanmu sendiri di frame walk, misalnya) popup juga menulis
  *The N keyframes it covered come back*. Tekan Clear, lalu Ctrl+Z sekali: semuanya kembali.
- [ ] **Coba 3 (undo tab):** Make Walk, lalu klik keempat tab, Walk / Dance / Idle, dan ganti karakter di pemilih. Buka
  Edit > Undo History: tidak boleh ada entri *Tab*, *Motion* atau *Character*. Ctrl+Z pertama harus langsung
  membatalkan walk.
- Yang masih terlihat lama: Undo History menulis *Make Walk Cycle* dan *Clear* (bukan *Make Walk* / *Clear Walk*). Label
  itu milik lane body, ragdoll dan spring dan diganti di lane masing-masing. Klik pilihan Face Part (All / Eyes / ...)
  masih membuat langkah undo (milik lane face).
- Perubahan kecil yang disengaja: pilihan tab dan Walk / Dance / Idle tidak lagi tersimpan per scene di file. Setelah
  Ctrl+Z, pilihan karakter bisa ikut kembali ke karakter pada langkah undo itu. *Diperbaiki setelah review (lihat
  bagian berikut): pilihan karakter kini tetap setelah Ctrl+Z.*

### Perbaikan setelah review Fase 0/1 (20 Nov 2026)
Spec: `specs/FIX.md`. Reviewer menemukan 25 hal; yang nyata sudah diperbaiki dengan tes. Restart Blender dulu.
- [ ] **Magic lalu Walk lalu Undo Magic:** Make Magic, Make Walk, Undo Magic, lalu Clear Walk. Lengan dan kepala harus
  persis seperti sebelum Magic (dulu key-nya tergeser 1 frame). Sama untuk rambut: Make Spring → Magic → Make Walk →
  Undo Magic → Clear Walk → Clear Hair & cloth mengembalikan rambut seperti sebelum Make Spring.
- [ ] **Popup Undo Magic** kini menyebut apa yang dikeluarkan (bagian dan jumlah keyframe) dan *Keys, lipsync and
  motions made after Magic stay* (dulu salah menulis "Changes made after Magic are lost").
- [ ] **Esc saat rambut di-bake ulang:** Make Walk di karakter yang sudah punya Spring, lalu tekan Esc saat status
  bar menulis *Walk: hair & cloth*. Rambut tetap seperti sebelumnya dan Hair & cloth menyala **Update Spring**.
  Activity menulis bahwa bake itu langkah undo sendiri: Ctrl+Z pertama membatalkan rambut, kedua walk.
- [ ] **Dada ikut job yang sama** (tidak lagi membekukan Blender setelah Make Walk/Idle/Ragdoll), dan karakter lain
  di scene disembunyikan selama frame di-step (lebih cepat di scene dua karakter).
- [ ] **Ganti fps di Shot options** setelah Make Walk: header Motion menyala Update dan Activity menyebut walk mana
  yang kini berjalan dengan kecepatan lain. File lama (walk/idle sebelum S1-30) tidak lagi menyala Update merah palsu.
- [ ] **Undo History** kini menulis *Make Walk*, *Clear Walk*, *Clear Idle*, *Clear Ragdoll*.
- [ ] **Pilihan karakter tetap setelah Ctrl+Z:** pilih karakter kedua, Make Walk, Ctrl+Z: karakter kedua masih
  terpilih, Make Walk berikutnya mengenai karakter itu.
- Yang belum: Magic dan Make Ragdoll masih memblokir Blender selama bekerja (belum job); Ragdoll Length dan Ease di
  library masih dalam frame. Ambang 30 dtk Copy Motion 3600 frame (MOTION-15) kini hanya dipaksa di tier full:
  reviewer mengukur 34–40 dtk di laptop yang sedang sibuk, bukan 26 dtk.
- Klaim lama "setiap X yang menghapus bertanya dulu" dipersempit: X Song dan X vokal tidak bertanya (bisa Ctrl+Z, tidak
  ada keyframe yang hilang).

## Fase 3: performa, batch 1 (27 Nov 2026)
Dikerjakan 2 agen Antigravity (lane L-rebake dan L-render). Progres per tahap: `E:\Keshii\Dev\progress-fase3\`. Restart Blender dulu, coba di salinan file.
- [ ] **Re-bake cepat (X-01):** Changli dengan Make Spring + Make Chest di frame 1-900, playhead ke 200, Make Walk. Re-bake hanya menghitung ±150 frame di sekitar walk (dulu 900). Esc di tengah harus batal bersih. Terukur: Changli 45,7 → 12,0 dtk.
- [ ] **Sidebar ringan (X-03b):** pilih shader Jonn atau XIYAG di tab Character, lalu geser timeline: tidak terasa tersendat lagi. Setelah menyalin file shader baru, klik Apply.
- [ ] **Setup Laevatain (X-07):** saat XIYAG mulai, status bar dan kartu Character langsung menulis `Applying XIYAG shader, about 20 s...`.
- [ ] **Batch render (X-05):** simpan file → tab Render → Render several formats → centang 9:16, 4:5, 1:1 → Render All Formats. Status bar menulis `Format 1 of 3`. Tekan Esc sekali saat Format 2: Format 3 tidak jalan, file Format 1 tetap ada.
- [ ] **Video referensi (X-06):** seret video 1080×1920 60 fps. Proxy 50 % dibuat otomatis (folder `BL_proxy` di sebelah video). Bandingkan Measure Playback FPS di Fast preview dengan dan tanpa video: harus hampir sama.
- [ ] **VRAM dan Laptop Safe (X-04):** Activity menulis perkiraan VRAM tekstur. Tab Render → Laptop Safe Render (klik lagi untuk mengembalikan). Di atas 2,5 GB muncul tombol Cap 1K & 256 MB Shadows.
- Belum diukur (butuh GPU berjendela): perkiraan VRAM vs `nvidia-smi` (target ±15 %) dan batch 15 dtk 9:16 + 4:5 di bawah 3,2 GB; perintah benchmark ada di `specs/L-render-handoff.md` bagian 7.

## Fase 3 batch 5 dan Fase 4 U-01 (29 Nov 2026)
Progres per tahap: `E:\Keshii\Dev\progress-fase3\L-fulllook.md` dan `L-ia.md`. Restart Blender dulu.
- [ ] **Full look ringan (X-02):** buka karakter dengan Walk/Dance di Material Preview atau Rendered. Ikon roda gigi di samping `Full look | Fast preview` → **Smooth (15+ fps)**: warna toon tetap, main halus ±17-20 fps (24 fps tidak mungkin di RTX 3050, shader toon saja sudah di batas itu). Tekan F12: render tetap punya outline, bayangan dan compositor penuh. **All On** mengembalikan semuanya di viewport.
- [ ] **Auto Fast on Play (X-02):** centang di menu roda gigi, tekan Space untuk play lalu Space lagi: saat jalan otomatis ringan, saat berhenti langsung kembali Full look.
- [ ] **Preview Video (X-02):** pasang lagu di slot Song (tab Shot), lalu tab Render → **Preview Video (50% MP4)**: ±40-46 dtk untuk 15 dtk shot, hasil `renders/preview_9x16_*.mp4` dengan lagu, setelan render final tidak berubah.
- Pertanyaan X-02 (default sudah dipakai): tombol Auto cukup di menu roda gigi (sekarang), atau mau langsung di samping saklar `Full look | Fast preview`?

### Perlu keputusan
- [x] **D-7 (Tata letak sidebar Animate, baris U-01): diputuskan B3** (29 Nov 2026): 5 tab tugas `Character | Body | Face | Polish | Shot` seperti B, dengan perbaikan kecil B3 (tombol ▶ Auto, Preview Video di Render, Lipsync lebih pendek, Motion dan Feel lebih ringkas, Chest Softness). Gambar: `docs/kyoushvi/ui/U-01/B3/b2_vs_b3.png`. Diterapkan di tab asli oleh `U-02`.

## Fase 3: performa, batch 4 (28 Nov 2026)
Tidak ada perubahan tampilan. P0-08 = benchmark otomatis (`python tools\kyoushvi\run_all.py --tier bench --jobs 1`, membuka Blender sendiri; jangan diklik) yang menulis satu baris per commit ke `E:\Keshii\Dev\test-runs\bench\bench.csv`. Angka awal di RTX 3050: Full look Changli 2,8-4,0 fps, Yvonne 3,6-4,8, Nanally 2,4-3,4; Fast preview Changli/Yvonne 24-30 fps, Nanally 7,5-15,6 fps. Angka Full look ini titik awal X-02 (batch berikutnya).

## Fase 3: performa, batch 3 (28 Nov 2026)
Progres per tahap: `E:\Keshii\Dev\progress-fase3\L-windowed.md` dan `L-drawcost.md`. Restart Blender dulu.
- [ ] **Sidebar dan Activity ringan (X-03, X-04):** Changli dengan Make Spring 1800 frame, buka semua section tab Animate dan panel Activity. Geser timeline dan pose tulang: tidak boleh tersendat. Angka VRAM di Activity tetap berubah setelah Fix Textures, Cap 1K atau Laptop Safe.
- P0-06 tidak mengubah tampilan: kini ada tes berjendela otomatis (`python tools\kyoushvi\run_all.py --tier windowed --jobs 1`) yang membuka Blender sendiri, mengklik tab dan tombol, dan menyimpan snapshot sidebar di `E:\Keshii\Dev\test-runs\windowed\<commit>\`. Saat dijalankan, jendela Blender baru muncul beberapa menit: jangan diklik.

## Fase 3: performa, batch 2 (28 Nov 2026)
Progres per tahap: `E:\Keshii\Dev\progress-fase3\L-sidebar.md` dan `L-harness.md`. Restart Blender dulu.
- [ ] **Sidebar ringan (X-03):** Changli dengan Make Spring 1800 frame, sidebar Animate terbuka. Geser timeline dan pose tulang: harus terasa sama cepat dengan sidebar ditutup. Panel Easing yang terlipat headernya kosong (sengaja, supaya tidak menghitung); dibuka = jumlah segmen tampil. Putar (Space): tidak ada sendatan tiap 2 detik.
- P0-04 tidak mengubah tampilan: skrip uji 8 karakter asli kini ikut versi di repo dan setiap hasil dicap commit + versi Blender (fondasi tes berjendela P0-06 dan benchmark P0-08).

## Fase 2 (21-27 Nov 2026)
### Fase 2: coba dulu (27 Nov 2026; restart Blender, coba di salinan file: File > Save As nama baru)
- [ ] **Walk (Q-01):** Animate > Motion > Walk > Female, Casual, Forward > Make Walk > Space: telapak tidak meluncur, kedua kaki sebentar menapak tiap langkah.
- [ ] **Dance (Q-02):** taruh lagu di slot Song (tab Shot) > Motion > Dance > Groove > Make Dance: lengan ikut, aksen di awal birama. Beri nilai 1-10 (target 7).
- [ ] **Idle + Magic (Q-03, Q-04):** Motion > Idle > Make Idle, lalu Make it alive > Make Magic; ulangi Make Magic dan tekan Esc saat bar progres jalan: tidak ada yang berubah.
- [ ] **Copy Motion (Q-05):** Poses & library > From karakter lain > Limbs IK > Copy Motion: kaki menempel; di frame tengah klik Back to IK, pose tidak berubah.
- [ ] **Rambut (Q-10, S1-20):** setelah Walk, Hair & cloth > Bones Both + Collide with Body > Make Spring: 900 frame ±17-25 dtk, poni tidak condong ke depan (Numpad 3).
- [ ] **Dada (Q-13):** Chest Bounce Strength 3, Softness 0 / 0,5 / 1, lalu Make Walk: dada bergerak 0,2-0,6 cm. Terlalu kaku? Bilang (batas regang kulit 12 %).
- [ ] **Tangan (Q-17):** Hands > Make Hand Sliders (13-25 dtk) > Relax Hands, lalu Fist kiri/kanan = 1: ujung jari menempel; lihat arah jempol Changli.
- [ ] **Setup NTE (Q-20, Q-21, Q-26):** Set Up Character > folder `Nanally/Nanally`: kotak outfit muncul > Set Up Anyway > Repair Look: tidak ada bagian hitam.
- [ ] **Shot + Alpha (Q-22-Q-25):** Make Dance > Shot > Make Shot Ready: karakter di dalam 9:16 di semua frame; Background Alpha > Render > After Effects 400 %: tepi bersih.
- [ ] **VMD (Q-27, Beta):** Motion > MMD dance (VMD) · Beta > Import VMD Motion (`NO BATIDÃO`), lalu Import VMD Camera; tombol X di sampingnya mengembalikan semuanya.
- [ ] **Video 3 detik per fitur:** `E:\Keshii\Dev\test-runs\review\fase2\`. Balas "Q-xx OK" untuk yang sudah bagus, atau nama karakter + nomor frame untuk yang aneh.

Hasil Fase 2 dari `ROADMAP-10.md`, per lane yang sudah di-merge ke `kyoushvi/main`. Semua tidak menghalangi, kecuali
yang ditandai **Keputusan**.

### Key lebih sedikit: Make Spring, Copy Motion dan Ragdoll (Q-06, lane L-thin)
Spec: `specs/Q-06.md`, serah terima `specs/L-thin-handoff.md`. Restart Blender dulu.
- [ ] **Yang berubah:** Make Spring, Copy Motion, Apply motion dari library dan Make Ragdoll kini hanya menyimpan key
  yang dibutuhkan gerak (paling jauh 0,3° atau 0,5 mm dari bake penuh, D-5). Opsi baru **Every-frame keys** ada di
  **More** pada Hair & cloth, Ragdoll, dan Poses & library (satu opsi untuk scene, mati secara default). Nyalakan bila
  kamu ingin key di setiap frame persis seperti dulu.
- [ ] **Coba 1, lihat dengan mata:** Make Spring di Changli dengan **Collide** on, lihat dari depan dan samping. Apakah
  rambut lebih sering menembus badan atau wajah dibanding dengan Every-frame keys on? Di rig uji ujung untaian
  bergeser sampai 18 mm, karena 0,3° per bone bertambah sepanjang rantai.
- [ ] **Coba 2, Graph Editor:** buka Graph Editor dengan semua bone rambut terlihat. Redraw terukur 2,7x lebih cepat
  (127 → 46 ms, Changli dengan Collide off). Terasa lebih ringan? Setelah Copy Motion sebuah dance, apakah key yang
  tersisa enak diedit seperti di After Effects?
- [ ] **Coba 3, Clear:** Clear Spring atau Clear Ragdoll setelah key dijarangkan harus mengembalikan persis yang ada
  sebelum Make, dan Ctrl+Z setelah Copy Motion juga (tes membuktikan Clear lewat buku kunci bit demi bit; Copy Motion
  belum punya tombol Clear sendiri).
- [ ] **Keputusan:** apakah pita 5–10x juga harus berlaku di 24 fps? Sekarang 24 fps memberi 4,0x pada 0,3°
  (30 fps 5,8x, 60 fps 14,5x). Toleransi tidak dilonggarkan.
- Yang diketahui belum: dengan **Collide with Body** on (default panel) bake spring Changli bergetar ±0,69° per frame,
  jadi key hanya berkurang 2,3x (dengan Collide off 5,7x); getaran itu mungkin juga terlihat sebagai rambut yang
  gemetar, dan diperbaiki di lane spring. Di akhir Make Spring (dan bake ulang rambut setelah Walk/Dance/Ragdoll)
  status bar diam ±7–10 dtk untuk 900 frame selama key dijarangkan (bake ulang rambut di dalam Copy Motion sudah per
  langkah dan bisa Esc). Ragdoll hampir tidak berkurang (jatuh 24 frame di rig uji: 2.300 → 2.224 key), karena gerak
  jatuhnya tidak mulus. Key dada belum dijarangkan.

### Kamera Shot v2 dan garis outline per karakter (Q-22, Q-23, lane L-shot)
Spec: `specs/Q-22.md`, `specs/Q-23.md`, serah terima `specs/L-shot-handoff.md`. Restart Blender dulu.
- [ ] **Yang berubah (putaran 1, Q-22):** Make Shot Ready membingkai semua karakter di render di semua frame (bukan satu
  frame), dengan safe zone 9:16 (kolom tombol kanan dan caption bawah). Baris baru **Angle** (Auto, Hero, Mid,
  Close-up, Low 3/4, Flat = tampak lama) dan **Move** (Auto, Still, Push In, Orbit, Follow) plus **Handheld** dan
  **Beat Zoom**. Changli Walk Forward, Dance, dan Changli + Jinhsi berdansa: 0/150 → 150/150 frame di dalam safe zone.
- [ ] **Yang berubah (putaran 2, Q-23):** garis pipi kini dihitung per karakter: Carlotta close-up dulu 4,9 px
  (tebal), sekarang 2,0 px. Jinhsi 2,1–2,3 px, Changli 1,7–2,0 px, semuanya di dalam 1,5–2,5 px pada 1080 × 1920.
- [ ] **Coba 1, kamera:** Changli: Make Walk (Forward) → Make Shot Ready. Kamera ikut (Follow), karakter tidak menabrak
  lensa, tidak tertutup tombol kanan/caption. Bandingkan dengan Move = Still. Lalu Dance: coba Angle Hero / Low 3/4 /
  Mid, Move Push In / Orbit, Handheld, dan Beat Zoom dengan lagu di slot Song.
- [ ] **Coba 2, karakter kedua:** Set Up Character untuk karakter kedua. Sekarang ia otomatis berdiri di samping
  karakter pertama (Activity menulis "placed beside the other character"); dulu muncul di dalam karakter pertama.
  Coba In render **This Character** / **All**. Karakter baru dibandingkan dengan kotak gabungan semua karakter lain:
  bila ia muncul di celah kosong di antara dua karakter, ia tetap dipindah ke kanan karakter paling kanan.
- [ ] **Coba 3, garis pipi:** Carlotta dan Jinhsi, Make Shot Ready di Full, Half dan Face lalu F12. Garis pipi harus
  setipis Changli. Toggle **Even Line Weight** (Shot options) off harus mengembalikan garis lama persis.
- [ ] **Coba 4, Outline Thickness:** ubah Outline Thickness di modifier WW - Outlines (misalnya 0,4), tekan Make Shot
  Ready lagi, lalu F12. Garis tetap ±2 px. Tanpa menekan Make Shot Ready lagi, garis ikut menebal.
- [ ] **Blind-rank (kriteria Q-22, butuh kamu):** render 3 detik default baru vs lama (Angle Flat + Move Still ≈ lama)
  tanpa tahu mana yang mana, lalu nilai mana yang lebih bagus.
- Yang diketahui belum: pengali garis (LINE_GAIN 1,02) disetel pada tiga karakter yang sama dengan yang dites (belum ada
  karakter WuWa keempat di harness). Carlotta Full Body (1,50 px, hanya 9 baris terukur) dan Half Body (2,44 px) dekat
  tepi rentang. Di framing kecil garis di samping pipi sebagian adalah outline rambut atau kerah, yang tidak diatur
  terpisah. Outline game lain (Endfield, NTE, PMX) hanya disambungkan ke kamera, tebalnya tidak diatur per framing.
  Framing tidak diperbarui otomatis setelah motion, rentang frame atau fps berubah: tekan Make Shot Ready lagi. Di run
  headless, Outline Thickness yang ditulis dari Python baru terlihat di render setelah Make Shot Ready menulis outline
  lagi; belum dicek di Blender berjendela (ubah Thickness di UI → Make Shot Ready → F12).

### Rambut & baju v2: pegas dalam detik, tabrakan, lapisan spring (Q-10, Q-11, Q-12, lane L-spring)
Spec: `specs/Q-10.md`, `specs/Q-11.md`, `specs/Q-12.md`, serah terima `specs/L-spring-handoff.md`. Restart Blender dulu.
- [ ] **Yang berubah, key rambutmu aman:** Make Spring tidak lagi menghapus key rambut yang kamu buat sendiri. Spring
  kini lapisan **Animate Spring** (NLA) di atas key itu, dan Clear Spring hanya membuang lapisan itu. Key yang
  dijarangkan (Q-06, *Every-frame keys* mati) juga berlaku untuk lapisan ini.
- [ ] **Yang berubah, Breeze:** Make Sway pada rambut yang sudah punya spring kini menambahkan ayunan di atas spring,
  tidak lagi meminta spring dihapus dulu (script masih bisa memakai `clear_spring=True`). Tulisan di More sudah menyebut
  "Breeze"; nama tombolnya (Make Sway / Clear Sway) diganti di lane UI (D-4).
- [ ] **Yang berubah, gerak:** rambut kini bergerak sama di 24/30/60 fps dan tidak lagi mengalir ke belakang seperti
  ditiup angin saat berjalan. Kepala menoleh: rambut tertinggal ±0,1–0,2 dtk dengan satu overshoot. Frame pertama tidak
  lagi "jatuh".
- [ ] **Coba 1 (3 dtk, frame 1-90, Changli):** key sendiri satu kibasan rambut di akar untaian belakang di frame 20-30,
  lalu Make Spring, lalu Make Walk. Kibasan harus tetap terlihat di 20-30 dengan follow-through spring di atasnya, dan
  rambut tidak mengalir ke belakang saat berjalan maju.
- [ ] **Coba 2 (3 dtk, karakter yang sama):** Make Sway (Breeze) pada rambut yang sudah di-spring: ayunan lembut di atas
  spring, tanpa terpelintir atau menyentak.
- [ ] **Coba 3 (3 dtk, dance Elyms):** Hair & cloth, Make Spring dengan Collide on, Chest Strength 3. Poni menempel di
  wajah tanpa berkedip, rambut samping di atas dada tidak tenggelam di puncak pantulan, panel rok menjaga jaraknya dan
  tidak masuk ke paha.
- [ ] **Coba 4 (3 dtk):** lompatan yang di-key pada objek rig di Object Mode: rambut dan rok ikut naik dan tertinggal
  ±2 cm saat mendarat.
- [ ] **Coba 5, render berjendela:** rok di Changli, Yvonne, Nanally (cangkang paha luar dan tes segmen belum dibuat).
- [ ] **Keputusan:** Make Spring di Changli lebih lambat: 42 ms/frame, dulu 27 (900 frame: ±38 dtk, dulu ±25 dtk).
  Terima dulu, atau tahan Q-10 sampai solver dioptimalkan? Sementara ini sudah di-merge; tes S1-20 C1 (batas 30 ms/frame)
  merah di tier harness dan tidak dilonggarkan.
- Yang diketahui belum: biaya simulasi Changli 30,8 ms/frame (target 8); gerak awal walk 4,6/8,0 mm/frame di frame 1-10
  (baris audit 2 mm, tapi tetap lebih tenang dari walk yang sedang berjalan 6,2/18,0); tes kapsul per segmen dan
  cangkang paha luar belum; peta kedalaman vs ray cast maks 5,1 mm di tepi dalam dada (target 2 mm). Feel/Class per
  rantai (`ky_spring_feel` / `ky_spring_class` di bone pertama rantai) belum punya tombol (lane UI). Kasus jarang: bone
  rambut Euler sebelum Magic, lalu Make Spring, lalu Undo Magic: bone itu kehilangan spring sampai Update Spring. Bone
  rambut axis-angle yang di-key tidak masuk lapisan (ringkasan Make Spring menyebutnya).

### Wajah: ekspresi satu klik, Make Eyes, Copy Motion wajah antar game (Q-16, lane L-face)
Spec: `specs/Q-16.md`, serah terima `specs/L-face-handoff.md`. Restart Blender dulu.
- [ ] **Yang berubah:** di **Face & mouth**, di bawah kotak Mouth, kini ada kotak **Face** (8 tombol: Happy, Laugh,
  Sad, Angry, Surprised, Smug, Wink, Sleepy, plus Amount dan Key), kotak **Eyes** (Auto blink + Per minute / Eye darts /
  Look at Free | Camera | Object → **Make Eyes**, X = Clear Eyes), dan lipatan **Face controls (*n*)** (semua kontrol
  wajah dengan nama biasa: Blink, Brows up, Look left, ...). Kotak ini muncul setelah **Make Face Sliders** diklik.
- [ ] **Keputusan (kriteria pertama Q-16):** buka contact sheet di `docs/kyoushvi/specs/q16-review/` (Changli WuWa,
  Yvonne Endfield, Nanally NTE, Laevatain PMX). Cek apakah setiap kontrol dan ekspresi terlihat sesuai namanya. Tanda
  tanganmu adalah kriteria pertama Q-16.
- [ ] **Yang perlu dicek khusus:** Happy brows Endfield (`brow_happy_m_L`/`_R`) menurunkan alis 7,7 mm; Half-closed eyes
  Endfield memakai `eye_disdain_a_L`/`_R`; **Happy eyes ^ ^** PMX memakai `Eye_WinkB`; mulut Laevatain tertutup masker.
- [ ] **Coba 1 (3 dtk, Nanally NTE, close-up wajah):** kotak Eyes: Auto blink + Eye darts on, Look at = Camera, Make
  Eyes. Frame 1-90 di 30 fps sambil kamera digeser kiri ke kanan: mata tetap ke kamera, minimal 1 kedip, 2-3 lirikan
  kecil.
- [ ] **Coba 2 (3 dtk, Changli WuWa):** kotak Face dengan Key on: klik Happy di frame 1, Surprised di frame 45, Angry di
  frame 90. Putar frame 1-90: seluruh wajah (mata, alis, mulut) berubah di setiap key. Klik tombol yang menyala lagi =
  ekspresi mati.
- [ ] **Coba 3 (3 dtk, Yvonne Endfield):** Look at = Object (Empty yang di-key bergerak kiri ke kanan), Make Eyes. Frame
  1-90: bola mata mengikuti Empty sementara badan diam. Clear Eyes bertanya dulu dan mengembalikan key matamu sendiri.
- [ ] **Coba 4, Copy Motion WuWa → NTE:** kini membawa alis, bentuk mata, wink dan mulut terkejut (Changli → Nanally:
  kontrol tidak cocok 11 → 0). Tombol mulut W Q / CH SH di NTE memakai `mouthPucker` / `mouthFunnel` asli; F V, CH SH,
  L TH, S T K diberi label approximation di tooltip.
- Yang diketahui belum: Look at hanya memutar mata, bukan kepala; target di luar 25° ditahan di batas itu. Kontrol per
  sisi (misalnya alis kiri saja) dan varian per mata WuWa (`E_Anger.L`, `Pupil_*.L`) hanya disalin Copy Motion bila
  namanya sama persis. Kedip Magic di PMX masih memakai `Eye_WinkB` (diukur: mata tersenyum, bukan kedip `Eye_Ha`).
  Playblast review 3 dtk belum dirender. Copy Motion 3600 frame (hair off) tetap ±42 dtk di laptop yang sedang sibuk,
  batas MOTION-15 30 dtk (sama merahnya seperti sebelum lane ini, ±46 dtk).

### Viewport sama dengan render, Tint, arah cahaya & rim NTE (Q-24, lane L-look)
Spec: `specs/Q-24.md`, serah terima `specs/L-look-handoff.md`. Restart Blender dulu.
- [ ] **Coba 1 (viewport = F12, Changli WuWa):** buka Changli di **Full look**, tekan **Numpad 0** (camera view),
  pilih shading **Rendered**. Warna dan bloom di viewport harus sama dengan hasil **F12**. Klik **Fast preview**:
  efek compositor hilang dari viewport (lebih ringan di RTX 3050); klik **Full look** lagi: efek kembali. Cek juga
  apakah fps di Full look camera view masih nyaman.
- [ ] **Coba 2 (arah cahaya & rim NTE, Nanally):** buka Nanally, buka **Character → Look → Light**, klik **Use Light
  Direction** (tekan **Ctrl+Z** lalu **Ctrl+Shift+Z** untuk mengecek tombol itu bisa dibatalkan). Lalu klik **Left**,
  **Right**, dan **Back**: sisi bayangan wajah harus berpindah, dan **Back** memberi garis terang (rim) di tepi rambut.
  Geser slider **Rim** (0 = mati, 2 = kuat; turunkan bila default 1 terlalu terang di rambut hitam).
- [ ] **Coba 3 (batas Tint file lama):** bila ada file lama dengan Brightness > 1,3, buka file itu → di **Character →
  Look → Light**, slider kini bernama **Tint** dan otomatis turun ke **1,3** dengan satu baris catatan di **Activity**
  (sekali saja).
- Yang diketahui belum: rim **Back** di Endfield (Yvonne) masih sangat tipis (0,96 % siluet) karena rim AKE belum
  disetir; warna cahaya Night/Warm di Endfield tetap tint rata.

### Walk tanpa kaki meluncur, gaya beda postur, key jarang (Q-01, lane L-walk)
Spec: `specs/Q-01.md`, serah terima `specs/L-walk-handoff.md`. Restart Blender dulu.
- [ ] **Yang berubah:** tidak ada tombol baru di **Animate → Motion → Walk**; hasilnya yang berubah. Telapak kaki
  berguling tumit-ke-jari tanpa meluncur, ada double support (kedua telapak di lantai sebentar di tiap langkah), lutut
  tetap lentur (langkah yang terlalu panjang otomatis dipendekkan dengan catatan di Activity), Forward mulai dari diam
  dan berhenti di pose contact, semua key berada di frame utuh dan jarang, dan gaya mengubah postur tubuh (bukan hanya
  slider).
- [ ] **Coba 1 (A/B walk Forward, Changli WuWa, 30 fps):** buka **Animate → Motion → Walk**, pilih **Female**,
  **Casual**, **Forward**, buka **More** pastikan **Cycles = 4**, klik **Make Walk**. Putar dan cek: langkah pertama
  berangkat dari berdiri diam, telapak tidak meluncur saat mendarat atau mendorong, langkah terakhir berhenti di pose
  contact. Bandingkan dengan walk sebelumnya (A/B).
- [ ] **Coba 2 (ID gaya buta ≥ 80 %):** ganti **Style** antara **Casual**, **Happy**, **Tired**, dan **Cute** lalu
  klik **Update Walk** untuk masing-masing. Tanpa melihat nama stylenya, apakah tiap gaya langsung terbaca dari siluet
  (Tired membungkuk dan kepala turun, Happy tegak memantul, Cute kaki sedikit ke dalam)?
- [ ] **Coba 3 (Arm Swing 0):** di **More**, geser **Arm Swing** ke **0**, klik **Update Walk**. Pinggul tetap
  berputar mengikuti langkah (sebelumnya pinggul ikut diam).
- [ ] **Coba 4 (Graph Editor):** buka Graph Editor pada kontrol kaki/pinggul. Semua key walk ada di frame utuh dan
  jarang; coba geser satu key, kurva tetap halus (untuk mengedit sepasang handle bersama, pilih key lalu **V → Aligned**).
- [ ] **Coba 5 (Body Male):** pilih **Male** + **Casual** lalu **Make Walk** / **Update Walk**. Di beberapa rig
  langkah Male otomatis dipendekkan agar lutut tidak lurus/tertarik — apakah masih terasa lebih "berat" dibanding
  Female?
- Yang diketahui belum: walk masih di action karakter (bukan lapisan NLA + "Bake into my animation" di fase ini);
  jalur melengkung di mode **Forward** bukan bagian Q-01; di rig pendek/Hero langkah **Male** Casual dipendekkan ke
  ±0,68 tinggi pinggul (hampir sama panjang dengan Female, walau stance tetap lebih lebar dan dada lebih berputar);
  bila kamu punya key sendiri tepat di frame mulai atau frame akhir walk lalu memakai Magic, Undo Magic masih bisa
  mengira key walk di ujung itu milikmu (perbaikan ada di lane Magic).
- Catatan angka: Yvonne lolos 1,85 mm (batas 2 mm); angka itu dari sendi ball yang 3,85 cm di atas lantai, bukan
  telapak yang meluncur, jadi seharusnya tidak terlihat di layar. Make Walk kini 0,4–0,6 dtk (dulu 0,16 dtk).
- Rambut di atas walk baru lebih hidup: simpangan rata-rata spring 7,1° / 9,0° → 10,2° / 10,1° (Casual / Happy,
  batas 10°), dan karena walk kini mulai dari diam, rambut belakang yang panjang terayun saat langkah pertama. Dua cek
  spring itu dicatat sebagai "expected red" sampai lane L-spring2 memperbaiki solver-nya. Saat Coba 1, lihat juga
  rambut: bila terlalu berkibar saat Walk Forward atau tersentak di langkah pertama, catat karakternya.

### Setup: pilih game, laporan menurut dampak, Repair Look NTE (Q-20, Q-21, Q-26, lane L-setup)
Spec: `specs/Q-20.md`, `specs/Q-21.md`, `specs/Q-26.md`, serah terima `specs/L-setup-handoff.md`. Restart Blender dulu.
- [ ] **Coba 1 (Q-26, pilih game):** buka tab **Animate → Character**, klik **Set Up Character...**, pilih folder model
  yang namanya tidak menyebut game (atau file `.pmx`). Setup tidak boleh langsung jalan: harus muncul jendela **Which
  game is this from?** dan kotak pilihan di bawah tombol. Pesan "setting up as Genshin Impact" tidak boleh muncul lagi.
  Pilih game yang benar, klik **Set Up**. Setelah selesai, klik **Again**: setup langsung jalan tanpa bertanya. Kalau
  tadi salah pilih: ganti game di daftar **Game**, lalu klik **Again**.
- [ ] **Coba 2 (Q-21, laporan bersih):** setup **Changli** atau **Carlotta**. Hasilnya harus **Setup completed
  successfully.**, 0 warning, dan tidak ada tombol merah **Fix 1 Broken Texture**.
- [ ] **Coba 3 (Q-21, tombol Show):** setup **Nanally**. Di bagian **Looks broken**, klik **Show** di samping baris
  rambut/baju: mesh harus terpilih dan slot material-nya tersorot. Tekan **Ctrl+Z**: seleksi kembali seperti sebelumnya.
  Coba juga: sembunyikan mesh dulu (**H**), lalu klik **Show**: harus muncul pesan "unhide it (Alt+H)" dan mesh tetap
  tersembunyi.
- [ ] **Coba 4 (Q-20, pre-flight dan Repair):** pilih folder `Nanally/Nanally`. Jendela pre-flight harus muncul sebelum
  setup dan menyebut bagian yang tidak punya tekstur; klik **Set Up Anyway** (di kotak bawah Set Up Character; di jendela: pilihan *Set up <outfit> anyway*, lalu **Set Up**). Setelah karakter masuk, klik
  **Repair 5 Broken Parts**: tidak boleh ada bagian hitam lagi, dan pengganti `MISSING TEX - ...` tercatat di **May look
  different**. Tekan **Ctrl+Z**: semua kembali seperti sebelum Repair.
- [ ] **Coba 5 (Q-20, Borrow dan Mint):** klik **Borrow Texture...**: gambar preview harus tampil sebelum kamu klik
  **Apply**. Ulangi Repair di `Mint/Mint swimsuit`: tekstur wajah yang dulu terpasang di rambut dan baju harus terganti
  warna yang bersih.
- Yang diketahui belum: pre-flight memilih satu model per folder; di beberapa folder NTE (misalnya `Nanally swimsuit`,
  `Lacrimosa fashion 4`) model itu aksesori (pita, anting), jadi pre-flight bisa menilai aksesori, bukan badan (Nanally
  dan Mint tidak terkena). Daftar tekstur "render sama" (boleh hilang tanpa warning) dicocokkan lewat nama saja untuk
  semua game, padahal buktinya baru highlight mata di 3 karakter WuWa (Changli, Carlotta, Jinhsi).

### Idle yang hidup, Magic yang benar-benar memoles, progres dan Esc (Q-03, Q-04, lane L-idle-magic)
Spec: `specs/Q-03.md`, `specs/Q-04.md`, serah terima `specs/L-idle-magic-handoff.md`. Restart Blender dulu.
- [ ] **Coba 1 (Q-03, Idle hidup, Changli):** buka tab **Animate** → bagian **Motion** → pilih **Idle** → klik
  **Make Idle**. Tekan **Space** dan putar minimal 10 detik. Lihat: karakter bertumpu di satu kaki, tiap 4-8 detik
  pindah berat ke kaki sebelah, napas masuk lebih cepat daripada keluar, kepala menoleh pelan saat berkedip, jari
  bergerak tipis.
- [ ] **Coba 2 (Q-03b, satu napas):** selagi Idle masih ada, buka bagian **Make it alive** → klik **Make Magic**. Di
  **Activity** tertulis napas Magic dilewati karena Idle sudah bernapas. Coba juga urutan lain: klik X (**Clear Idle**)
  di header Motion → **Make Magic** → **Make Idle** → X (**Undo Magic**) di header Make it alive. Idle harus tetap jalan.
- [ ] **Coba 3 (Q-04, Magic di lengan IK):** pilih bone `hand_ik.L`. Di frame 1 tekan **I**, di frame 30 geser
  tangannya lalu tekan **I** lagi, biarkan diam sampai frame 90. Klik **Make Magic**. Tangan menyusul bahu kira-kira 3
  frame dan melambat halus sebelum berhenti. Buka **Dope Sheet**: key aslimu tidak bergeser sama sekali.
- [ ] **Coba 4 (Q-04, progres dan Esc):** atur timeline ke 450-900 frame, klik **Make Magic**. Di status bar bawah
  terlihat persen dan nama tahap. Tekan **Esc** di tengah jalan: Magic berhenti dan animasi kembali persis seperti
  sebelum klik. Klik **Make Magic** lagi sampai selesai, lalu tekan **Ctrl+Z** sekali: Magic hilang seluruhnya.
- [ ] **Coba 5 (popup Undo Magic yang jujur):** di **Make it alive**, matikan semua centang kecuali **Overlap**. Klik
  **Make Magic**, lalu klik X (**Undo Magic**) di header. Popup sekarang menulis "overlap: N keyframes" (dulu 0). Klik
  **Undo Magic** di popup: semua key kembali seperti sebelum Magic.
- [ ] **Coba 6 (rambut ber-spring dan kedip):** di **Hair & cloth** klik **Make Spring** dulu, lalu di **Make it alive**
  klik **Make Magic**. Activity menulis bahwa rambut dilewati karena sudah punya spring sendiri. Di Laevatain (PMX),
  kedip Magic memakai `Eye_Ha`, bukan mata tertutup tersenyum (`Eye_WinkB`).
- Yang diketahui belum: di karakter asli jendela bisa tersendat sekitar 0,6-1 detik di awal tahap rambut (langkah
  "getting the colliders ready" milik modul spring, bukan Magic); kalau itu mengganggu, sampaikan: perbaikannya ada di
  lane spring. Saat Idle memindahkan berat badan, tangan IK diam di dunia (jarak tangan-bahu berubah 3-4 cm). Changli
  lolos target pindah berat 2 cm dengan selisih tipis (2,4 cm): kalau terasa terlalu kaku, catat.

### Copy Motion antar ukuran badan: kaki menempel, tangan di pinggul, Back to IK (Q-05, lane L-retarget)
Spec: `specs/Q-05.md`, serah terima `specs/L-retarget-handoff.md`. Restart Blender dulu.
- [ ] **Coba 1 (kaki menempel):** buka file dengan dua karakter (mis. Changli dan Yvonne). Pilih **Yvonne** di header
  Animate. Tab **Animate** → **Poses & library**: **From** = Changli, **Limbs** = **IK Limbs**, klik **Copy Motion**.
  Putar timeline: kaki Yvonne menempel di lantai saat menapak (tidak meluncur) dan jari kaki tidak masuk lantai.
- [ ] **Coba 2 (Esc):** klik **Copy Motion** lagi, lalu tekan **Esc** di tengah progress. Semua harus kembali persis
  seperti sebelum klik.
- [ ] **Coba 3 (Back to IK):** nyalakan **Edit > Preferences > Save & Load > Auto Run Python Scripts**. Apply sebuah
  **Pose** dari library (lengan dan kaki jadi FK), lalu klik **Back to IK**. Pose tidak boleh berubah, dan menggeser
  `foot_ik.L` harus menggerakkan kaki.
- Yang diketahui belum: Copy Motion 3600 frame masih 65-71 detik dengan IK Limbs dan 33,8 detik dengan FK (target 30
  detik). Lane kecepatan dipotong (keputusanmu 26 Nov), jadi ini tercatat sebagai expected red MOTION-15. Teks driver
  dari file .blend sekarang hanya dibaca sebagai hitungan + - * /, tidak dijalankan sebagai Python.

### Perbaikan setelah review: compositor viewport, Look at per karakter, Skirt Follows Legs (lane L-fix82)
Serah terima `specs/L-fix82-handoff.md`. Restart Blender dulu.
- [ ] **Coba 1 (compositor kembali):** buka file karakter WuWa atau NTE. Di 3D view klik panah kecil **Shading** di
  kanan atas viewport, set **Viewport Compositor = Always**. Klik **Fast preview** di header Animate, lalu **Full
  look**: view itu harus kembali **Always** (dulu jadi Camera).
- [ ] **Coba 2 (Disabled tetap):** di view yang sama set **Viewport Compositor = Disabled** → **File > Save** → buka
  file itu lagi: view tetap **Disabled** (dulu otomatis jadi Camera).
- [ ] **Coba 3 (Look at per karakter):** dua karakter di satu scene. Tab **Animate → Face & mouth → Eyes**: pilih
  karakter A di pemilih karakter, **Look at = Object**, pilih objek X di kolom di bawahnya, klik **Make Eyes**. Pilih
  karakter B, **Look at = Object**, pilih objek Y. Kembali ke A: tombol tetap **Make Eyes** (tidak merah **Update
  Eyes**) dan mata A tetap melihat X.
- [ ] **Coba 4 (Skirt Follows Legs, Elyms):** **Hair & cloth → Skirt Follows Legs** nyala lalu mati seperti biasa.
  Perilaku normal tidak berubah; yang diperbaiki hanya kasus error: bila gagal, rig kembali seperti semula dan
  Activity menulis satu baris merah.
- Tidak perlu dicoba: Copy Motion rambut Yvonne (kodenya tidak berubah, hanya tes yang salah membaca tempat key
  spring). Spring Changli 900 frame masih ±50-60 ms/frame (batas 30); itu tercatat sebagai expected red PERF-01 untuk
  lane L-spring2.

### PNG Alpha bersih untuk After Effects (Q-25, lane L-alpha)
Spec: `specs/Q-25.md`, serah terima `specs/L-alpha-handoff.md`. Restart Blender dulu. Tidak ada tombol baru.
- [ ] **Coba 1 (WuWa):** buka file berisi karakter WuWa (mis. Changli). Tab **Shot** → baris **Background** → **Alpha**.
  Tab **Render** → **Video** (atau **Image** untuk satu frame); PNG masuk ke `renders/shot_9x16_alpha` di samping file
  .blend. Di After Effects: **File > Import**, pilih PNG pertama, centang **PNG Sequence**, taruh di atas Solid putih
  lalu Solid hitam, zoom 400 % di rambut dan garis badan: tidak ada garis gelap tipis, tepi tidak tembus, tidak ada
  kabut di luar badan.
- [ ] **Coba 2 (Endfield dan NTE):** ulangi Coba 1 dengan Yvonne/Fluorite dan Nanally/Elyms.
- [ ] **Coba 3 (Keep):** tab **Shot** → **Background** → **Keep**: compositor kembali persis (node `Animate Alpha` hilang).
- Bandingkan langsung: `E:\Keshii\Dev\test-runs\review\fase2\q25_alpha\` (`*_before.png` vs `*_after.png`, mis.
  `nte_head_before.png` kabur, `nte_head_after.png` tajam).
- Keputusan yang diambil agent: tepi lunak 6 px bawaan shader NTE dibuang khusus untuk render Alpha, karena itu yang
  membuat tepi tembus. Mau tepi lunak? Pakai feather/Matte Choker di After Effects, atau bilang kalau ingin tetap ada.
  Film Transparent yang dinyalakan manual dengan Background **Keep** tidak diubah. Kalau bagus, balas "Q-25 OK".

### Dance dengan lengan, aksen birama, Phrasing dan Blend (Q-02, lane L-dance)
Spec: `specs/Q-02.md`, serah terima `specs/L-dance-handoff.md`. Restart Blender dulu.
- [ ] **Coba 1 (lengan ikut badan):** buka karakter yang sudah di-setup (misalnya **Changli**, **Yvonne**, atau
  **Nanally**) dengan lengan masih A-pose. Tab **Animate → Shot**: klik **Add Song...**, pilih lagu. Tab **Animate →
  Motion**: klik **Dance**, pilih **Groove**, klik **Make Dance**, lalu tekan **Space**. Lengan turun dari A-pose ke
  samping badan; tangan ikut bahu saat badan memantul, dengan ayunan kecil yang sedikit tertinggal; ketukan pertama
  tiap birama terasa lebih mantap dan tiap birama sedikit berbeda; awal dan akhir tarian masuk dan mereda halus
  (0,5 detik).
- [ ] **Coba 2 (More):** buka **More** di bawah tombol Dance. Geser **Strength**: besar goyangan langsung berubah.
  Ubah **Phrasing**, **Blend In**, atau **Blend Out**: tombol berubah jadi **Update Dance** (merah). Klik untuk membuat
  ulang.
- [ ] **Coba 3 (kaki FK duduk):** di karakter yang duduk dengan kaki FK, di **More** set **Strength** ke 0, klik
  **Make Dance**, lalu geser **Strength** ke 1. Telapak kaki harus tetap di tempat (dulu ikut turun).
- [ ] **Coba 4 (Clear):** pose badan atau dada karakter dulu tanpa key (geser `torso` sedikit, putar `chest`),
  lalu **Make Dance**. Klik **X** di header Motion (**Clear Dance**): dialognya menyebut "... pose-holding
  keyframes"; klik **Clear**. Karakter kembali persis seperti pose tadi, dan di Dope Sheet tidak ada key baru
  (rig yang tadinya tanpa animasi juga tidak dapat action baru).
- [ ] **Coba 5 (nilai):** beri nilai tarian (target 7/10 atau lebih) dan catat yang terasa aneh. Bandingkan dengan
  dance lama (A/B, 3 detik).
- Yang diketahui belum: Dance yang dibuat sebelum 27 Nov 2026 masih meninggalkan key penahan pose setelah Clear
  di frame awal (pose tidak berubah); key itu sudah tercatat sebagai key milikmu, jadi hapus sendiri di Dope Sheet
  bila tidak dipakai. Blend In / Out ditulis sebagai amplop di
  key, bukan blend strip NLA. Deteksi downbeat di lagu aslimu (MP3/WAV) belum dicoba; tes memakai lagu sintetis
  beraksen. Rig game lain dengan driver Python atau objek beranimasi membaca semua key (aman, sedikit lebih lambat).
- Disengaja: kalau setelah Make Dance kamu memberi key sendiri di `torso` (misalnya di frame 60), Clear Dance tidak
  menyentuh key itu; key itu dianggap milikmu.
- Keputusan yang diambil tanpa menunggu kamu (27 Nov 2026): tes kamera q22 kini membuat Dance tanpa Blend In/Out,
  karena tes itu mengukur kamera, bukan tarian. Dance di add-on tetap memakai Blend In/Out 0,5 detik bawaan. Ada di
  commit `test(shot)` `1cf3221`, mudah dibatalkan: cukup bilang "batalkan q22".

### Dance MMD (VMD) dan kamera VMD, Beta (Q-27, lane L-vmd)
Spec: `specs/Q-27.md`, serah terima `specs/L-vmd-handoff.md`. Restart Blender dulu. MMD Tools tidak dibutuhkan.
- [ ] **Coba 1 (dance):** buka file karakter hasil setup Animate (WuWa, NTE, Endfield, atau PMX). Tekan **N**, tab
  **Animate**, pilih karakter di pemilih karakter. Di section **Motion** cari kotak **MMD dance (VMD) · Beta**, klik
  **Import VMD Motion...**, pilih `Motion.vmd` (misalnya folder NO BATIDÃO di Pose Pack). Di kanan file browser ada
  **Start Frame** (bawaan frame awal scene), **Face** (wajah ikut) dan **Hair & cloth again** (rambut/baju/dada di-bake
  ulang). Klik **Import VMD Motion**: progres tampil di bawah, **Esc** membatalkan tanpa mengubah apa pun. Tekan
  **Space**: badan ikut dance, kaki menapak dan berakhir IK, lengan FK, wajah lewat face slider. Baris status menulis
  nama file, frame, dan jumlah morph wajah yang ketemu. fps scene tidak diubah.
- [ ] **Coba 2 (Clear):** klik **X** di samping **Import VMD Motion...**. Popup menyebut berapa key VMD hilang dan
  berapa key lama kembali. Klik **Clear VMD Motion**: animasi sebelumnya kembali persis.
- [ ] **Coba 3 (kamera):** di kotak yang sama klik **Import VMD Camera...**, pilih `Camera.vmd` dari folder dance yang
  sama, klik **Import VMD Camera**. Kamera baru **Animate VMD Camera** dibuat sesuai skala dan posisi karakter; scene
  merekam lewat kamera itu, kamera milikmu tidak disentuh. Tab **Shot** → **Make Shot Ready**: kamera VMD tidak
  dipindah, hanya ukuran video/MP4 yang diatur, dan catatannya menulis berapa frame wajah keluar safe zone 9:16 (hanya
  informasi, tidak dipaksa). Tab **Render** → render MP4: videonya lewat kamera VMD. Untuk kembali ke kamera lama, klik
  **X** di samping **Import VMD Camera...**.
- [ ] **Coba 4 (nilai):** apakah dance NO BATIDÃO terasa benar di Changli, Yvonne dan Elyms; apakah kaki Laevatain
  (PMX) yang masih bergeser 2,67 cm terlihat mengganggu; apakah jumlah frame wajah keluar safe zone 9:16 dari kamera
  VMD bisa diterima (Changli 93/400, Yvonne 379/400, Elyms 308/353, Laevatain 159/400), karena kamera dance memang
  dibuat untuk layar lebar. Kalau bagus, balas "Q-27 OK".
- Yang diketahui belum: arah lirik mata dari VMD (bone `両目`/`左目`/`右目`) belum ikut; morph tanpa padanan disebut di
  Activity. Clear VMD Motion menghapus semua impor VMD di karakter itu sekaligus. Kamera ortho MMD tetap perspektif.
- Keputusan yang diambil agent (kamu tidur): skeleton MMD acuan = rata-rata 5 model MMD resmi di folder asetmu, dicatat
  sebagai angka (bukan aset); lengan tetap FK seperti di MMD (IK lengan meleset 5,6-5,9°, FK 0,2-0,3°); dance yang
  lebih panjang dari scene memperpanjang `frame_end` dan Clear mengembalikannya.

### Sisa review: Repair Look per karakter, Back to IK, Fast preview, Magic, game tidak dikenal (lane L-review-rest)
Serah terima `specs/L-review-rest-handoff.md`. Restart Blender dulu. Tidak ada tombol baru. Buka Blender biasa dan jangan
simpan file karakter.
- [ ] **Coba 1 (Repair Look):** **Set Up Character** dengan karakter A, lalu karakter B di scene yang sama. Pilih
  karakter A di pemilih karakter (tab **Character**), klik **Repair Look**. Tekstur A diambil dari folder A, bukan dari
  folder B (setup terakhir).
- [ ] **Coba 2 (Back to IK):** di **Copy Motion** pilih **Limbs = FK**, klik **Copy Motion**. Pindah ke frame di tengah,
  klik **Back to IK**. Pose di frame itu tidak berubah, gerak FK sesudahnya tetap. Baris Activity menulis "IK on this
  frame only: the FK motion after it stays FK from frame N".
- [ ] **Coba 3 (Fast preview dan compositor):** di 3D view atur **Viewport Compositor = Always** (menu **Shading**).
  Klik **Fast preview** di header Animate. Ubah area 3D view itu ke **Image Editor**, lalu klik **Full look**.
  Kembalikan area ke **3D View**: compositor-nya **Always** lagi. Split/join area sungguhan belum dicek di jendela:
  mohon coba sekali (Fast preview, belah atau gabung area, Full look).
- [ ] **Coba 4 (Magic):** **Make Magic**, lalu ubah **Magic Strength**. Klik **Update Magic** dan tekan **Esc** saat bar
  progres jalan. Napas dan semua lapisan Magic kembali seperti sebelum klik.
- [ ] **Coba 5 (game tidak dikenal):** pilih folder yang game-nya tidak terbaca. Petunjuk berbunyi "choose it when Set
  Up Character asks". Klik **Set Up Character**: kotak pilihan game muncul. Arahkan mouse ke tombol **X**: tooltip-nya
  "Stop waiting ...".
- Yang diketahui belum: Changli masih dilewati (SKIP) di cek double support walk, karena telapaknya tidak punya titik
  tumit. Cek waktu `s1_20` C3 (rambut Changli, milik lane L-spring2) dan cek 30 detik Copy Motion 3600 frame di tier
  full kadang lulus kadang gagal; keduanya belum diubah.
- Keputusan yang diambil agent (kamu tidur): folder sumber disimpan di rig (`ky_source_path`), untuk zip/7z yang
  disimpan path arsipnya. Rig dari file lama di scene berisi beberapa karakter mendapat tekstur pengganti, bukan
  tekstur karakter lain, kecuali teksturnya sendiri ada di folder pilihan terakhir.

### Tangan rileks dan kepalan nyata (Q-17, lane L-hands)
Spec: `specs/Q-17.md`, serah terima `specs/L-hands-handoff.md`. Restart Blender dulu. Buka file karakter, jangan simpan.
- [ ] **Coba 1 (Make):** tab **Animate** → section **Hands** → **Make Hand Sliders**. Status bar menunjukkan progres
  (±13-25 dtk, dulu 2-9 dtk). Klik lagi dan tekan **Esc** di tengah: tidak ada yang berubah. Klik sekali lagi sampai selesai.
- [ ] **Coba 2 (Relax):** klik **Relax Hands**: tangan rileks, kelingking paling menekuk, telunjuk paling lurus.
- [ ] **Coba 3 (Fist):** slider **Fist** kiri dan kanan = 1: ujung jari menempel di telapak (tidak masuk), jari tidak
  saling tembus, jempol di luar jari. Fist 1 + **Index** −1 = menunjuk. **Spread** 1: jari merenggang; saat Fist naik,
  jari merapat.
- [ ] **Coba 4 (file lama):** buka file yang slider tangannya dibuat sebelum 27 Nov 2026. Section **Hands** menampilkan
  tombol biasa **Fit Fist to This Hand**; klik: kepalan dicocokkan ke tangan karakter itu, nilai dan key slider tetap.
- [ ] **Coba 5 (mata):** jempol Changli saat Fist 1 menghadap ke jari tengah/manis (160°), bukan ke telunjuk. Bandingkan
  contact sheet `E:/Keshii/Dev/test-runs/review/q17-hands/q17_Changli.jpg` dan `q17_Mint.jpg` (kolom ketiga = Fist 1).
  Balas "Q-17 OK", atau minta batas sudut (mis. ≤ 60°; Make jadi lebih lama).
- Yang diketahui belum: Walk dan Idle belum membuat tangan rileks (Walk perlu izin menulis key slider tangan di action
  rig, yang sekarang dilarang tes keamanan data); Relax Hands Elyms kiri masih 14 pasangan telunjuk × tengah bersilang.
- Keputusan yang diambil agent (kamu tidur, boleh dibalik): Make tidak langsung membuat tangan rileks; file lama dapat
  tombol biasa (bukan merah); jempol punya target sendiri (≤ 1 cm dari telunjuk + tengah); "menempel" = 2 mm dari
  telapak, boleh sampai 0,8 cm; jari tebal: 0 tabrakan didahulukan.

### Make Spring lebih cepat, poni tidak condong saat walk, bake ulang dari tengah (Q-10, S1-20, lane L-spring2)
Spec: `specs/Q-10.md` bagian 4, serah terima `specs/L-spring2-handoff.md`. Restart Blender dulu. Tidak ada tombol baru.
Coba di salinan file: buka file Changli, lalu **File > Save As** dengan nama baru, supaya file kerjamu tidak berubah.
- [ ] **Coba 1 (lebih cepat):** sidebar (N) → tab **Animate** → pilih Changli. Section **Motion**: **Walk**, Mode
  **Forward**, **Make Walk**. Section **Hair & cloth**: Bones **Both**, **Collide with Body** nyala, **Make Spring**.
  900 frame selesai ±17-25 dtk (dulu ±40-50 dtk); Esc tetap membatalkan.
- [ ] **Coba 2 (poni):** Space untuk play, lihat dari samping (Numpad 3). Poni dan rambut pendek ikut kepala dan tidak
  condong ke depan selama berjalan; rambut panjang dan rok tetap berayun.
- [ ] **Coba 3 (bake ulang dari tengah):** Timeline: ikon jam (**Use Preview Range**), Start 60, End 200. **Make Spring**
  (atau **Update Spring** bila merah). Play dari frame 55: di frame 60 rambut meneruskan ayunannya, tidak mulai lagi dan
  tidak tersentak. Matikan ikon jam, **Make Spring** lagi untuk bake penuh.
- [ ] **Coba 4 (awal bake):** frame 1-10 bake penuh: rambut tidak tersentak di frame pertama, mulai seperti sebelumnya.
  Kalau ada yang aneh (sentakan di frame pertama, ujung rok zig-zag tiap melangkah), catat nama karakter dan frame-nya.
- [ ] **Coba 5 (rok):** lihat rok Changli atau Laevatain saat walk. Di skenario uji ujung rok menyentuh batas 50° sekali
  per langkah (2-3 frame). Kalau terlihat nyentak, bilang saja; itu jadi lane kecil berikutnya.
- Keputusan untukmu (tidak menghalangi): key spring kini ±3x lebih sedikit, target 5x (PERF-12). Saran: biarkan toleransi
  0,3° supaya gerak rambut tetap persis; pilihan lain 0,5-1,0° (3,5-4,5x lebih sedikit).
- Yang diketahui belum: 8 ms/frame dengan Collide (sintetis 9,96); dua jalan pintas yang terukur (-8 % masing-masing)
  mengubah fisika, jadi tidak dipasang.
- Keputusan yang diambil agent (kamu tidur, boleh dibalik): awal bake ditahan seperti dulu bila badan melompat lebih cepat
  dari 5 m/dtk ke frame pertama; cek awal walk kini dibandingkan dengan walk yang sama setelah berdiri; C1 memakai yang
  lebih cepat dari 2 bake.

### Dada tidak lagi menarik kulit, Softness, kiri-kanan tidak kembar (Q-13, lane L-chest)
Spec: `specs/Q-13.md`, serah terima `specs/L-chest-handoff.md`. Restart Blender dulu. Buka file karakter (mis. Changli),
jangan simpan (atau **File > Save As** dengan nama baru). Sidebar (N) → tab **Animate** → pilih karakternya di picker.
- [ ] **Coba 1 (Softness):** section **Motion**, baris **Chest Bounce**: ada slider baru **Softness** di sebelah Strength.
  0 = dada kencang (4 pantulan per detik), 1 = lembut (2 per detik), 0,5 = seperti dulu.
- [ ] **Coba 2 (kiri-kanan):** Strength 3, **Make Walk** (Female, Happy), putar timeline. Dada kiri dan kanan tidak lagi
  bergerak persis sama: sisi kanan sedikit lebih lambat (0,75 frame).
- [ ] **Coba 3 (kulit):** dada kini bergerak jauh lebih kecil, 0,2-0,6 cm (dulu sampai 4,4 cm), karena baris ROADMAP:
  kulit di sekitar dada tidak boleh meregang lebih dari 12 %. Dulu kulitnya meregang 136-569 %; bandingkan
  `E:/Keshii/Dev/test-runs/review/q13/before_sheet.png` dan `after_sheet.png`.
- [ ] **Coba 4 (key dada milikmu aman):** beri key pada `breast.L` di frame 20, lalu **Make Walk**, lalu **Clear Walk**
  (klik X di header Motion). Popup menyebut jumlah key yang kembali, dan key frame 20 milikmu kembali persis.
- [ ] **Coba 5 (rambut ikut):** section **Hair & cloth** → **Make Chest**: kalau rambut sudah di-spring, rambut otomatis
  di-bake ulang sesudahnya (ada progres, Esc bisa), supaya rambut mengikuti dada baru.
- [ ] **Coba 6 (Update):** ubah Softness setelah dada dibuat: tombol **Make Chest** di Hair & cloth berubah jadi
  **Update Chest**. Tombol Update Walk/Idle tidak ikut menyala.
- Keputusan untukmu (tidak menghalangi): kalau dada terasa terlalu kaku (Strength 1 dan 3 hampir sama di karakter asli),
  batas 12 % bisa dinaikkan, mis. 25 % kira-kira menggandakan gerak. Itu keputusanmu karena ROADMAP menulis 12 %.
  Balas "Q-13 OK" atau sebut batas barunya.
- Yang diketahui belum: Clear Chest tidak mem-bake ulang rambut (hanya Make Chest); dada Dance dibatasi pada pose rest
  (terukur 10,4-10,7 % di rig sintetis, belum di karakter asli); Make Chest Changli 3,8 dtk pertama kali (dulu 0,85),
  1,7 dtk sesudahnya; Nanally tampil hitam di render karena tekstur badan tidak ada di rip (B-04).
- Keputusan yang diambil agent (kamu tidur, boleh dibalik): beda kiri-kanan = selisih waktu 0,75 frame, bukan frekuensi
  ±3-5 % (simulasi: selisih frekuensi membuat puncak berjarak 0-3,5 frame tergantung fps dan Softness); Q-14 tidak
  dikerjakan (`cut`).

## Perlu dicoba (tidak menghalangi)
### Rambut NTE: liar dan tembus dada (B-24, 19 Nov 2026)
- [ ] *Hair & cloth* kini punya **Hair feel** (default **Calm**, baru) dan **Cloth feel** (rok tetap pilihanmu, Soft).
  Restart Blender, lalu **Update Spring**. Rambut Elyms kini ikut bergerak tapi tenang (rata-rata ±3,6°, dulu ±9°) dan
  tidak lagi masuk ke dada. Masih terlalu liar atau malah terlalu kaku? Coba Stiff (lebih kaku) atau Hair (lebih hidup).
- [ ] Getaran kecil (B-25) juga diperbaiki: **Update Spring** lagi setelah restart. Masih ada yang bergetar? Sebutkan
  bagian rambutnya (poni, samping, belakang) dan frame-nya.

### Mata ikut Copy Motion (20 Nov 2026, B-26)
- [ ] Restart Blender. Item library "no money" yang lama **belum membawa data mata**: buka file Fluorite
  (`NOVEMBER\10`), **Save Motion** lagi (pakai nama sama atau baru), lalu di file Elyms (`NOVEMBER\12`) **Apply**.
  Activity kini menulis "... eyes" bila mata ikut. Elyms melirik ke arah yang sama dengan Fluorite (diukur: selisih
  ≤ 1 % lirik penuh). Arah sebaliknya (NTE → Endfield) juga bisa.

### Copy Motion diperbaiki (19 Nov 2026, laporanmu Endfield → NTE)
- [ ] Restart Blender, lalu di file NTE (`NOVEMBER\12`) **Apply** "no money" lagi (item library lama tetap bisa
  dipakai, tidak perlu Save Motion ulang). Jari sekarang sama dengan Fluorite, dan Elyms tidak lagi ikut berputar
  19°. Hasil Apply yang lama masih ada di timeline: Apply lagi akan menimpanya di frame itu. 6 frame pertama dan
  terakhir sengaja dicampur dengan gerak sebelumnya (**Ease** 6); set Ease 0 bila ingin langsung.

### Copy Motion R5 (19 Nov 2026) — lihat `docs/kyoushvi/ui/r5_copy_motion.png` dan `specs/R5-copy-motion.md`
- [ ] **Satu scene**: set up karakter kedua di file yang sama. Pilih karakter **tujuan** di pemilih karakter, buka
  *Poses & library*, kotak **Copy motion**: **From** = karakter yang sudah dianimasikan → **Copy Motion**. Frame range
  scene yang disalin, ke frame yang sama. Body / Face / Move / Hair memilih apa yang ikut; Part dan Flip juga berlaku.
  Activity menyebut apa yang tersalin dan shape key wajah yang tidak punya padanan. Coba antar game (WuWa → NTE/Endfield):
  bentuk mulut, senyum, kedip cocok?
- [ ] **Beda file**: di file pertama **Save Motion** (sekarang membawa wajah + gerak), di file lain pilih item →
  **Apply** di frame mana pun. **Save Pose** sekarang juga menyimpan ekspresi wajah.
- [ ] Key dibuat **setiap frame** (pilihanmu): hasil persis, tapi bila ingin mengubah gerakan, ubah di karakter sumber
  lalu Copy Motion lagi. Rambut/baju/dada di-bake ulang di karakter tujuan (bukan disalin). Lapisan Dance milik karakter
  tujuan tetap jalan di atasnya (Activity mengingatkan).
- [ ] Alis dan arah lirik mata antar game belum dicocokkan (hanya bila namanya sama). Perlu?

### Tombol mulut R4 (19 Nov 2026) — lihat `docs/kyoushvi/ui/r4_mouth.png` dan `specs/R4-mouth.md`
- [ ] **Bentuk mulut sekali klik**: *Face & mouth* > Make Face Sliders (kalau belum), lalu kotak **Mouth**. Geser ke
  frame, klik **A**, geser beberapa frame, klik **M B P**, dst. Setiap klik mengatur semua slider mulut dan langsung
  di-key (tombol **Key** menyala). **Amount** = seberapa besar. Tombol yang menyala = bentuk di frame itu. Bisa juga
  untuk membetulkan satu frame hasil lipsync yang meleset. Bentuk konsonan (F V, CH SH, L TH, S T K) adalah campuran
  key vokal: cukup mirip contoh mouth chart-mu?
- [ ] **Ekspresi mulut**: Smile, Grin, Sad, Angry, Pout, Cat ω, Smirk, Tongue (hanya yang ada key-nya di karakter itu;
  WuWa 5, NTE 7, Endfield 6, PMX 5). Klik Smile lalu A/I/U → tersenyum sambil bicara; klik Smile lagi = mati. Dua
  yang perlu kamu lihat dengan shader asli (saya hanya bisa merender abu-abu): **Grin** di Endfield (`mouth_laugh_a`,
  tampak hanya sedikit terbuka) dan **Tongue** di NTE (`TD_LickMouth_R`, lidah di sudut mulut, bukan menjulur ke
  depan). Ada ekspresi lain di contoh gambarmu yang ingin ditambah?
- [ ] Ganti ekspresi saat ini halus (Bezier). Mau pilihan **langsung ganti** (stepped, gaya anime)?

### Revisi R2 (17 Nov 2026) — lihat dulu `docs/kyoushvi/ui/r2_animate.png` dan `specs/R2.md`
Semua item di bawah sudah memakai nama R2: Walk/Bounce/Idle kini satu section **Motion** (Bounce = **Dance**), Magic di
**Make it alive** (Overlap di *More*-nya), Library = **Poses & library**. Satu bahasa tombol: **Make** (membuat),
**Update** (membuat ulang dengan pengaturan baru), **Clear** / **X** (menghapus), *Undo* hanya untuk Magic. Jadi *Bake
Spring* = **Make Spring**, *Bake Chest* = **Make Chest**, *Add/Remove Sway* = **Make Sway / Clear Sway**, *Overlap Selected*
= **Make Overlap**. Baris di **Activity** kini menulis cara membatalkan (mis. `... · Ctrl+Z`).
- [ ] **Header baru**: klik **Full look | Fast preview** (dulu tombol biru lebar). Gear di sebelahnya = batas tekstur dan
  ukur fps. Info jumlah material ringan sekarang muncul di **Activity**, bukan di header. Ikon tab cukup jelas?
- [ ] **Panel seperti MMD Tools**: tiap section (Reference, Motion, Make it alive, Face & mouth, Hair & cloth, Ragdoll,
  Poses & library, Easing) kini panel sendiri di sidebar. Coba buka beberapa sekaligus, **Ctrl+klik** header (menutup yang
  lain), dan seret grip `::::` untuk mengubah urutan. Header menulis apa yang sudah diterapkan (mis.
  `Walk · Casual · 1–53`) dan punya **X** untuk menghapusnya. Masih terasa "seperti pasar"?
- [ ] **Activity** (panel paling bawah di setiap tab): buat walk, lalu lihat apa yang ditulis (apa yang terjadi, frame
  berapa). X di headernya mengosongkan daftar.
- [ ] **Make / Update + bake ulang otomatis**: *Motion > Make Walk*, lalu ganti gaya ke *Happy*: tombol berubah jadi
  **Update Walk** dan menyala. Buat juga *Hair & cloth > Make Spring*, lalu Update Walk: rambut/baju/dada di-bake ulang
  sendiri (Activity menyebutnya; Changli ±3 detik).
- [ ] **Editor kurva (Easing)**: pilih beberapa keyframe (Graph Editor atau 3D View dalam Pose Mode), **Easing > Edit
  Curve**. Seret dua handle bulat, slider di kanan, atau klik preset; keyframe langsung berubah. **Enter** = simpan,
  **Esc**/klik kanan = kembali seperti semula. Bandingkan rasanya dengan KyoushviCurve di After Effects.
- [ ] **Lipsync: gigi ikut + vokal O**: *Face & mouth* > **Make Lipsync...** dengan file vokal (acapella). Di karakter
  Endfield (Yvonne) rahang dan gigi bawah kini turun bersama bibir; atur dengan **Jaw Follow** (0 = bibir saja). WuWa dan
  NTE: shape key-nya sudah menggerakkan gigi bawah, jadi tidak ditambah. Apakah "O" sekarang cukup sering dan pas?
  Kalau gigi WuWa masih terasa diam, itu gigi atas (menempel di kepala): beri tahu, itu keputusan gaya.
- [ ] **Lipsync dengan lirik (baru)**: simpan lirik lagu sebagai file `.txt` (romaji, bahasa Indonesia, pinyin, atau hiragana/katakana; Kanji/Hanzi tulis bacaannya). *Face & mouth* > kotak Lipsync > isi **Lyrics** dengan file itu, lalu **Make Lipsync...** seperti biasa. Vokal kini mengikuti kata-kata, bibir menutup pada m/b/p. Di nyanyian sintetis yang sulit, frame benar naik dari 71-93 % (audio saja) ke 95-100 %. Coba dengan lagu yang tadi masih meleset: bagian mana yang masih salah?
- [ ] **Vokal lipsync bisa dibisukan**: *Face & mouth* > kotak Lipsync, toggle **Sound / Muted** di samping nama file vokal. Muted = vokal diam di timeline (key mulut tetap), jadi suara video Reference yang terdengar (nyalakan Sound di Reference). Tombol **X** di sebelahnya mengeluarkan vokal dari timeline (key mulut tetap).
- [ ] **Key wajah dan tangan tidak lagi muncul di setiap bone**: restart Blender, buka file lama, lalu tekan **Update Face Sliders** (Face & mouth) dan **Update Hand Sliders** (Hands) yang menyala. Slider wajah pindah ke bone kepala (`head`), slider tangan ke `hand_fk.L` / `hand_fk.R`; nilai dan key-nya ikut pindah. Key-nya kini hanya tampil saat bone itu dipilih. Pilih bone lain: Dope Sheet bersih? Kembali dengan satu klik: *Face & mouth* > **Select Head (show keys)**, *Hands* > judul kolom **Left** / **Right** (Shift+klik menambah ke bone yang sudah dipilih).
- [ ] **Panel karakter dan rig dirapikan (R3)**: restart Blender. (1) Tab **Animate > Character** > panel baru **Shader**: pengaturan shader Endfield (Smoothness/Normal badan dan rambut, kecerahan mata, Rain) atau WuWa (Blush, Resonator Star, Fresnel, Alpha, Outline). Panel Character Settings di tab Item tidak tampil lagi. Kalau panel minta "Select ... in the viewport", klik karakternya dulu. (2) Tab **Item > Rig Layers**: bintang jadi pin, dan **Rig Properties** (FK/IK) kini lipatan di atas Rig Layers (di Pose Mode).
- [ ] **Hand sliders: kelingking dan jempol diperbaiki (B-22)**: kalau slider tangan sudah ada di filemu, simpan file, restart Blender, lalu klik **Update Hand Sliders** (tombol menyala di section Hands; nilai slider dan keyframe-mu tetap). Kalau belum ada, cukup **Make Hand Sliders**. Make kini butuh 1-8 detik: posisi kepal jempol dicocokkan ke tangan karakter.
- [ ] **Hand sliders (baru, F2.10)**: restart Blender, tab **Animate** > section **Hands** > **Make Hand Sliders**. Tabel Left/Right: **Fist** (-1 terbuka, 1 mengepal), **Thumb/Index/Middle/Ring/Pinky** ditambahkan ke Fist (mis. Fist 1 + Index -1 = menunjuk), **Spread**. **Key Hands** memasang keyframe semua slider di frame sekarang (atau klik kanan slider > Insert Keyframe). **Left to Right** menyalin tangan kiri ke kanan. Nilai: bentuk kepalan dan jempol pas? Kurang/terlalu menekuk?
- [ ] **Make Chest pada lompatanmu**: restart Blender, buka file lompatan, *Hair & cloth >* **Make Chest** lagi. Dada kini ikut walau lompatan di-key pada objek (Object Mode), dan memantul sampai diam setelah mendarat. Pantulan itu terjadi **setelah** frame terakhir (laporan Make Chest menyebut sampai frame berapa): perpanjang *End* scene (mis. 15 → 50) untuk melihatnya, lalu Make Chest lagi bila End diubah sebelum Make Chest.
- [ ] **Chest Bounce memantul (R3, laporanmu: Strength 3 tidak terasa, pantulan aneh)**: *Motion*, *Chest Bounce* menyala, **Make Dance** atau **Make Walk** lagi (bounce/walk lama tetap memakai cara lama sampai dibuat ulang). Dada kini seperti massa di pegas: tertinggal, memantul balik dua-tiga kali makin kecil, lalu diam; bergeser naik-turun (bukan hanya berputar di pangkalnya), jadi terlihat sama di semua rig. *Chest Strength* 3 kini 2–3x Strength 1 (sebelumnya 1,2x). GIF perbandingan lama/baru dikirim di chat saja (render karakter game tidak masuk repo). Nilai: cepat/lambatnya pantulan, banyaknya pantulan, dan besar Strength 1.
- [ ] **Dada sinkron dengan Dance**: *Motion > Dance*, *Chest Bounce* menyala, **Make Dance**, putar dengan lagu. Dada
  kini memantul tepat setelah tiap ketukan (bukan berayun sendiri). Strength dan X dance ikut berlaku untuk dada.
- [ ] **Shot tanpa kamera sebelum Make**: buka tab **Shot**, ganti rasio/framing beberapa kali: belum ada kamera dibuat dan
  ukuran render belum berubah sampai **Make Shot Ready** ditekan. Tab **Render** tanpa kamera menyuruh ke tab Shot dulu.
- [ ] **fps hanya di Shot options**: atur fps di *Shot > Shot options*; tab Render hanya menampilkannya. *Make Shot Ready*
  tidak lagi mengubah fps (lihat **Perlu keputusan**).
- [ ] **Chest Bounce dirapikan (R2)**: *Motion > Dance* > **Make Dance** lagi (dance lama ikut dibersihkan otomatis). Dada kini berayun sekitar 12° pada Strength 1 (sebelumnya hanya ~6°), *Chest Strength* di atas 1 benar-benar menambah, dan tidak pernah lewat 15°. Walk Female **Happy/Cute**: dada tidak lagi melompat; bila kini terasa terlalu tenang, beri tahu saya. *Hair & cloth >* **Make Chest** hanya mengikuti animasimu sendiri (dance selalu diabaikan), dan *X* hanya menghapus frame yang di-bake: kunci dada buatanmu di frame lain tetap.
- [ ] **Rambut tembus kepala (B-18) sudah diperbaiki untuk semua karakter**: buka karakter (Fluorite atau lainnya), section **Hair & cloth**, pastikan *Collide with Body* menyala, klik **Make Spring** lagi (keyframe lama dibuat dengan cara lama). Poni kini tertahan di luar wajah, dan akar poni/hood tidak berayun terlalu jauh sehingga tidak mencuat menembus hood. Kalau rambut terasa terlalu kaku, beri tahu saya.
- [ ] **Dance: variasi baru** (dari video keduamu): *Motion > Dance*, pilih **Bop** (kepala mengangguk dan miring ke satu sisi tiap ketukan, seperti videomu), **Sway**, atau **Nod**; **Flip** untuk sisi sebaliknya. Bandingkan Bop dengan videonya: perlu lebih kuat/lemah?
- [ ] **Reference (baru)**: seret video referensi ke 3D viewport (pilih *Animate Reference* bila ditanya) atau section **Reference** > *Add Reference...*. Video muncul **di kiri 3D view** (layar terbelah dua, bukan pop-up); *Hide Reference* menutupnya, *Show Reference* membukanya lagi. Pilih *Window* di section itu bila ingin jendela terpisah untuk monitor lain. Coba *Start Frame*, *Show in Camera View*, dan *Use Video FPS* bila fps-nya beda. Suara video ikut diputar dari timeline; tombol **Sound / Muted** di baris frame/fps mematikannya (mis. saat lipsync atau lagu diputar). **X** di header section menghapus referensinya.
- [ ] **Magic (baru)**: selesaikan animasi seperti biasa, lalu section **Make it alive** > **Make Magic**. Putar dan bandingkan. Tidak cocok? Tombol panah melingkar di header section = **Undo Magic**. Bagian-bagiannya (toggle di atas tombol) bisa dimatikan; kekuatannya di *More*. Untuk animasi 10 detik butuh sekitar 5–10 detik.
- [ ] **Chest Bounce (baru)**: buat walk Female atau Dance seperti biasa: dada ikut memantul otomatis. Toggle *Chest Bounce* dan *Strength*-nya ada di satu tempat, section **Motion** (berlaku untuk Walk, Dance, dan Idle; Strength dipakai saat Make/Update, tombolnya berubah jadi Update bila diganti). Untuk animasi lain pakai *Hair & cloth >* **Make Chest**. Nilai: terlalu kuat atau kurang? (Dance lebih kuat dari walk.)
- [ ] **Walk Female (direvisi)**: versi pertama terasa lucu karena seluruh badan atas ikut bergoyang. Versi baru: panggul yang bergoyang dan miring, bahu dan kepala tenang, tempo langkah normal. *Motion > Walk > Female*, **Make Walk**. Nilai lagi dari depan dan samping.
- [ ] **F2.7 Dance (baru, dari videomu)**: taruh lagu di timeline (atau pakai Lipsync), lalu *Motion > Dance*, pilih *Groove* / *Hype* / *Chill*, klik **Make Dance**, putar. Geser *Strength* di *More* (bagian *Changes right away*: langsung berubah, sampai 2×). Tanpa lagu: matikan *Follow the Song* dan isi BPM. Dance ditambahkan di atas animasimu; **X** di header menghapusnya. Nilai: apakah goyangannya kurang/terlalu besar dibanding video?
- [ ] **R1 Revisi (16 Nov 2026), coba semuanya:**
  - **Set Up Character...** langsung membuka file browser; pilih folder, `.zip`, `.fbx`, `.pmx`, atau `.uemodel`.
    (Pertanyaanmu: ya, keempat format didukung; harness menguji folder FBX WuWa/Endfield/NTE, zip NTE, dan PMX.)
  - **Fix Textures** di kartu karakter bila ada tekstur rusak; ikon folder untuk mencari di folder lain.
  - **Walk** (*Motion > Walk*): **X** di header = hapus walk; slider *Looseness* dan *Foot Roll* di *More*. Nilai
    luwesnya bahu, siku, pergelangan tangan dan kaki.
  - **Look** (tab Character): toggle *Outline*, preset cahaya + *Brightness* + warna, slider *Eye Glow*, tombol reset.
  - **Face & mouth** (tab Animate): *Make Face Sliders*, lalu geser slider; *Key Face* untuk menyimpan ekspresi di
    frame itu.
  - **Hair & cloth**: toggle *Hair Moves* / *Clothes Move*; centang *Collide with Body* lalu **Make Spring** setelah
    membuat walk. Lihat apakah rambut/rok tidak menembus badan.
  - **Lipsync**: di section *Face & mouth*, **Make Lipsync...**, pilih file vokal saja (hasil pisah vokal MDX juga
    bisa). Mulai dari frame sekarang. Nilai apakah bentuk mulut A I U E O cocok dengan lagu.
  - **Shader**: Endfield PMX (mis. Laevatain) otomatis XIYAG setelah setup bila add-on Character Material Bridge
    aktif. Isi *Preferences > Animate > Shaders and presets folder* dengan folder `3D Asset` bila karakter tidak
    di-setup dari dalam folder itu.
- [ ] **[PENTING] Shader Jonn**: setup karakter WuWa, pilih *Shader = Jonn* di kartu karakter, klik centang, lalu
  lihat di viewport *Material Preview* / *Rendered*. Di tes tanpa jendela hasilnya hitam, termasuk file demo Jonn
  (`Gathering Wives v1.4.blend`). Tolong buka juga file demo itu di Blender 5.2: kalau di sana juga hitam, shader
  Jonn 1.4 kemungkinan belum cocok dengan Blender 5.2. Kalau tampil benar, kabari saya: Jonn akan saya jadikan
  otomatis setelah setup.
- [ ] **F1.2 Performance Mode**: buka karakter hasil setup, nyalakan Performance Mode, putar animasi, lalu matikan. Apakah lancar dan tampilan kembali normal?
- [ ] **F0.5 / B-07**: lihat highlight mata Changli (WuWa) dari dekat. Apakah efek highlight-nya muncul?
- [ ] **F0.6 Rebrand**: restart Blender. Di *Preferences > Add-ons* add-on harus bernama **Animate** (oleh Kyoushvi, 0.1.0); tab sidebar bernama **Animate**; panel teratas **About** memuat baris kredit.
- [ ] **F0.3/F0.4 NTE**: setup Nanally dari folder asli rip (`...\Character\Nanally\Nanally`, bukan folder yang sudah diratakan). Wajah harus benar; Setup Report mencantumkan file pinjaman.
- [ ] **F1.4 UI baru**: sidebar **Animate** punya 4 tab (**Character**, **Animate**, **Shot**, **Render**); tiap section adalah panel sendiri seperti MMD Tools (tampilan terbaru: `docs/kyoushvi/ui/r2_character.png`). Coba: tab Character, **Set Up Character...**, pilih folder karakter, cek *Game* terisi sendiri, lalu tab Animate > *Poses & library* > **Pose Character**. Panel lama bisa dimunculkan lewat *Preferences > Add-ons > Animate > Show legacy panels*.
- [ ] **F1.3 Shorts Ready**: tab **Shot** > pilih *Format* dan *Framing* > **Make Shot Ready**. Ganti format beberapa kali, lalu tab **Render** > *Render Animation*. File MP4 masuk folder `renders` di samping file .blend (simpan file .blend dulu).
- [ ] **F2.1 Easing**: beri 2 keyframe pada satu kontrol rig, pilih keduanya di Dope Sheet, buka section **Easing** di tab Animate (atau sidebar Graph Editor > tab Animate), klik **Easy Ease**. Di 3D View dalam Pose Mode hanya bone yang dipilih yang ikut. Bandingkan rasanya dengan AE.
- [ ] **F2.4 Walk**: *Motion > Walk*, pilih *Style*, klik **Make Walk**, putar. Coba mode *Forward* dan slider di *More*. Nilai rasa gerakannya: ini yang paling butuh mata manusia.
- [ ] **F2.3 Rambut & baju**: section **Hair & cloth**. Di *More*: **Make Sway** lalu putar (pose diam; **Clear Sway** menghapusnya). Lalu buat walk, pilih *Feel*, **Make Spring**, putar. Nilai apakah gerakannya wajar; angka redaman/kekakuan mudah saya setel.
- [ ] **F2.2 Idle & Overlap**: *Motion > Idle* > **Make Idle**, putar: karakter bernapas dan bergeser pelan. Coba *Intensity* 2 bila terlalu halus. Untuk overlap: beri keyframe pada lengan atas + bawah + tangan, pilih ketiganya di Pose Mode, lalu *Make it alive > More >* **Make Overlap**.
- [ ] **F2.5 Ragdoll bertenaga (baru, sesuai videomu)**: buat palu dari 2 kubus (atau benda apa pun), animasikan ayunannya ke arah karakter, pilih palunya, section **Ragdoll > Powered > +** (Add Selected). Beri karakter idle/walk, pindah ke frame sebelum palu datang, klik **Make Ragdoll**, putar. Coba *Root Support* 1 (terhuyung lalu pulih) vs 0 (tumbang), dan *Muscle* 0,2 vs 1,5. Rambut yang sudah punya spring di-bake ulang sendiri; belum punya? *Hair & cloth >* **Make Spring**. Bedanya dengan video: tidak real-time (palu harus di-keyframe) dan karakter tidak melangkah/bangun sendiri.
- [ ] **F2.5 Ragdoll (Limp)**: section **Ragdoll**. Buat walk (*Forward*), pindah ke frame di tengahnya, klik **Make Ragdoll**, putar. Coba *Push* 2 (tumbang ke depan) dan −2 (ke belakang), serta *Stiffness* 0 vs 0,8. Nilai apakah jatuhnya enak dilihat.
- [ ] **F2.6 Library**: section **Poses & library**. Pose satu karakter, isi *Name*, *Save Pose*. Buka karakter dari game lain, pilih item, *Apply*. Coba *Flip* dan *Part = Arms*. Untuk motion: atur rentang frame scene pada gerakan pendek, *Save Motion*, lalu *Apply* di tengah animasi karakter lain.
- [ ] **Shot: cahaya & background** (tab Shot): coba *Light* Left/Right/Back pada karakter WuWa atau Endfield (NTE tidak bisa), *Background* Gradient, lalu *Transparent* dan render: hasilnya PNG ber-alpha untuk After Effects.
- [ ] **Render All Formats** (tab Render): simpan .blend dulu, centang 9:16 dan 4:5, klik; videonya ada di folder `renders` di samping file .blend.
- [ ] **Setup Report mode Direct** (opsional): Preferences add-on > Setup Mode = *Direct In-Scene*, tampilkan panel lama, jalankan setup; laporan harus muncul di bawah baris status.
- [ ] Endfield: apakah ekspresi wajah (face rig berbasis bone) benar-benar bergerak?

## Perlu keputusan
- **Feel baju di Magic (S1-40)**: Magic selalu memakai Feel *Cloth* untuk baju. Karena hasil rambut/baju Magic kini
  dicatat sebagai hasil *Hair & cloth*, tombol Hair & cloth menyala **Update** bila *Cloth Feel* di panel bukan *Cloth*
  (default panel: *Hair*). Pilihan: (a) **Magic memakai Cloth Feel dan Collide dari panel Hair & cloth** (rekomendasi,
  sesuai saran audit UX-05: satu pengaturan, tombol tidak menyala tanpa sebab), atau (b) tetap seperti sekarang (Feel
  *Cloth* tetap, Update di Hair & cloth berarti baju di-bake dengan Feel panel). Sampai kamu jawab, saya pakai (b),
  karena itu perilaku Magic yang sudah ada. Tidak menghalangi.
- **fps saat Make Shot Ready (R2)**: sekarang fps hanya diubah di *Shot > Shot options*; *Make Shot Ready* dan ganti
  format **tidak** mengubah fps scene (scene 60 fps tetap 60, NTSC 23,976 tetap). Sebelumnya Make Shot Ready memaksa
  fps pilihan Shot (default 30). Pilihan: (a) **tetap seperti sekarang** (rekomendasi: animasi yang sudah dibuat tidak
  berubah kecepatannya), atau (b) Make Shot Ready ikut memasang fps pilihan (mis. 30 untuk TikTok/Reels). Sampai kamu
  jawab, saya pakai (a). Tidak menghalangi.
- ~~**Preset KyoushviCurve**~~: tidak perlu dikirim lagi. Easing kontinu dan impor preset asli (Q-08) dipotong 26 Nov 2026 ("ya, pangkas ketiganya, ragdoll tidak usah dilanjut"); easing yang ada tetap seperti sekarang.
- **Urutan P2** (lihat `COMPETITOR.md` bagian 4): saya usulkan F2.1 → F2.4 → F2.3 → F2.2 → F2.5 → F2.6, supaya fitur yang tidak dimiliki Gacha Animation Kit keluar lebih dulu dan walk cycle (kriteria sukses terakhir) cepat tercapai. Sampai kamu jawab, saya mulai dari F2.1, yang posisinya sama di kedua urutan.
- **Nanally badan/rambut hitam**: `T_player_010_nanally_01_d`, `hair_01_d`, `hair_02_d` tidak ada di zip NTE 1.4 yang kamu punya. Kode tidak bisa memperbaikinya. Kalau ada rip yang lebih lengkap, taruh di folder aset dan beri tahu. Tidak menghalangi.

## Asumsi yang diambil Claude Code
- **F2.10**: slider tangan masuk section sendiri **Hands** (setelah Face & mouth), jadi tab Animate kini 9 section (R2 memutuskan 8). Alternatifnya digabung ke *Poses & library*; beri tahu kalau lebih suka begitu.
- **F2.5 v2**: knockout terjadi bila panggul terdorong lebih jauh dari 0,15 m + 0,35 m × Root Support. Setelah knockout karakter tetap di lantai sampai akhir ragdoll; sesudahnya animasimu berjalan lagi (karakter "berdiri" mendadak), jadi set *Length* sampai akhir shot. Saya tidak menghapus keyframe animasimu setelah ragdoll.
- **B-16**: untuk material NTE yang file datanya tidak ada di rip, saya membuat data pengganti dari nama tekstur (mis. `MI_x` → `T_x_d`). Hasilnya disimpan di folder temp Windows, bukan di folder rip. Material yang tetap tanpa tekstur kini muncul sebagai *warning* di Setup Report; sebelumnya ia diam-diam memakai tekstur wajah.
- **F3.2 dilewati**: jawaban "Lanjut" saya ambil sebagai setuju dengan rekomendasi (tidak menyatukan script rig HSR/HNA/PGR/HI3 selama fork masih mengikuti upstream).
- **Preset cahaya**: PRD menyebut "preset lighting per game". Yang saya buat satu set (Front/Left/Right/Back) yang berlaku untuk semua game, karena semua shader target membaca arah cahaya dari satu empty. NTE tidak bisa karena setup upstream membuang empty cahayanya.
- **F3.3**: saya tidak menulis ulang pemakaian `bpy.ops` di script rig. Hasil ukur: itu hanya 13–15% waktu setup. Sebagai gantinya dua fungsi lambat dipercepat (dua perubahan kecil di file inti upstream), setup WuWa 49 → 37 detik dengan hasil yang sama persis.
- **B-11**: pesan `ID user decrement error` ternyata dari hitungan Blender sendiri untuk scene sementara; tidak merusak hasil. Di Setup Report sekarang jadi catatan, sehingga Endfield berstatus `SUCCESS`.
- **F2.6**: library saya simpan sebagai **file JSON sendiri** di folder config Blender (`animate/library`), bukan sebagai aset Pose Library bawaan Blender. Alasannya: aset Blender menyimpan nilai kontrol apa adanya, jadi arah tulang salah saat dipakai di rig game lain. Dua-duanya tetap bisa dipakai berdampingan.
- **F2.6**: lengan/kaki yang dikenai pose atau motion **pindah ke FK** (untuk motion: memudar ke FK lalu kembali). Belum ada tombol untuk mengembalikan ke IK dengan pose yang sama.
- **F2.6**: ekspresi wajah belum ikut tersimpan (shape key dan face rig tiap game berbeda). Gerak maju kontrol `root` juga tidak ikut: motion bersifat di tempat.
- **F2.5**: ragdoll saya buat **satu klik lalu jadi keyframe** (seperti Bake Spring), bukan simulasi yang terus hidup. Tidak ada objek fisika yang tertinggal. Konsekuensinya: keyframe lama pada kontrol badan di rentang ragdoll tertimpa (Ctrl+Z mengembalikan), dan lengan/kaki pindah ke FK mulai frame itu.
- **F2.5**: karakter hanya bertabrakan dengan lantai datar setinggi telapak kaki, belum dengan objek lain di scene. Kaki kiri dan kanan bisa saling tembus.
- **Temuan saat F2.5 (tentang F2.4 Walk)**: pada pose walk, IK memendekkan kaki sampai 3,6% (bukan menekuk lutut lebih dalam). Tidak terlihat mengganggu, tapi itu sebabnya kaki bergeser 1–3 cm tepat saat ragdoll mulai. Belum saya ubah.
- **F2.2**: besar gerakan idle (dada 1,6°, pinggul ±8 mm pada Intensity 1) saya pilih supaya halus dan tidak mengganggu; satu angka *Intensity* membesarkan semuanya. Idle menulis ke kontrol `chest`, `head`, `torso`, bahu, jadi **menimpa keyframe pada kontrol itu di rentang frame scene**; pakai untuk shot diam, bukan di atas walk.
- **F2.2**: kedipan mata dan ekspresi tidak termasuk (face rig tiap game berbeda).
- **F2.3**: spring saya buat sebagai **bake ke keyframe**, bukan simulasi live. Alasannya: tanpa biaya saat playback, render pasti sama dengan viewport, dan tidak butuh handler Python tiap frame. Konsekuensinya: setelah mengubah animasi badan, klik *Bake Spring* lagi. Tidak ada tabrakan rambut/baju dengan badan.
- **F2.3**: sway dan spring tidak dipakai bersamaan pada bone yang sama; *Bake Spring* menghapus sway di sasaran yang sama.
- **F2.4**: slider *speed* di PRD saya gabung ke *Cycle Length* (frame per dua langkah), karena keduanya mengatur hal yang sama. Lengan diayun di FK dan diturunkan 32° dari A-pose. Kepala, jari, rambut, dan baju belum ikut bergerak (wilayah F2.2/F2.3).
- **F1.3**: v1 belum punya preset lighting per game, background polos/gradient, dan batch multi-format (PRD menandai batch sebagai opsional). Safe area memakai overlay *Safe Areas* bawaan Blender, dengan margin bawah lebih besar untuk 9:16. Bilang kalau salah satu perlu didahulukan.
- **F1.3**: *Fast Render* = setengah ukuran + 16 sampel. Ukurannya dibulatkan ke genap karena H.264 menolak ukuran ganjil.
- **F1.4**: saya pilih desain satu panel + empat sub-panel bernomor (Character, Animate, Shot, Render), bukan wizard satu layar per langkah. Langkah *Shot* masih kosong sampai F1.3. Langkah *Render* hanya berisi ukuran, fps, dan dua tombol render bawaan Blender.
- **F1.4**: panel *Utilities* upstream (Jideeh's Camera, Hair Shadows, Apply VMD Motion) ikut tersembunyi bersama panel lama. Bilang kalau ada yang mau dimunculkan di panel baru.
- **About**: kredit Gacha Setup dan catatan auto-update sudah dihapus dari sidebar sesuai permintaanmu. Kredit tetap ada di Preferences add-on dan README, karena lisensi GPL mewajibkan kredit penulis asli tetap ada.
- **F0.4**: `YH Shader.blend` tidak saya edit (file biner upstream, rawan konflik merge). Kriteria PRD saya ukur pada hasil setup: 0 image terpakai yang hilang.
- **F0.3**: pencarian di folder outfit lain hanya aktif untuk NTE, supaya hasil WuWa/Endfield tidak berubah.
- **Harness**: rip NTE diekstrak ke `E:\Keshii\Dev\test-runs\assets\NTE_rip` (±1,7 GB). Folder lama `assets\NTE_Nanally` tidak dipakai lagi dan boleh dihapus.
- **F0.6**: kategori add-on di daftar Blender diganti dari `Anime` ke `Animation` (kategori standar, lebih mudah dicari). Deskripsi add-on saya tulis sendiri: *"Set up and animate gacha game characters: one-click setup, an honest setup report and a light preview mode"*. Ganti kalau tidak cocok.
- **F0.6**: ikon bintang milik Gacha Setup tidak lagi dipakai di panel About (diganti ikon bawaan Blender). Ikon khas Animate belum ada; itu bagian F1.4.
- **F0.6**: folder add-on tetap `setup_wizard` dan junction lama tetap dipakai, sesuai PRD (rebrand total nanti).
- **R1.5 Look**: shader Endfield dan NTE hampir tidak bereaksi pada input warna cahayanya (diukur dengan render),
  jadi slider cahaya mengalikan warna tekstur dasar sebelum masuk shader. Efeknya seperti cahaya berwarna, bukan
  arah cahaya. Arah cahaya tetap lewat Left/Front/Right/Back.
- **R1.6 Wajah**: slider ditambahkan **di atas** rig wajah lama (keduanya dijumlahkan), jadi kontrol lama tetap
  jalan. Korektif napas NTE (`Breathe_*`) tidak diberi slider.
- **R1.7 Tabrakan**: hanya saat *Bake Spring* (bukan sway live), dan badan disederhanakan jadi kapsul (kepala memakai kulit wajah asli sejak B-18). Bukan
  simulasi kain penuh (sesuai pilihanmu).
- **R1.8 Lipsync**: kunci vokal dicari dari nama shape key. Model yang hanya punya kunci "mulut terbuka" (mis.
  Laevatain PMX: `Mouth_A01`) hanya buka-tutup. Ketepatan vokal pada lagu sungguhan belum bisa saya ukur.
- **R1.9 XIYAG**: Animate menjalankan add-on Character Material Bridge milikmu (tidak menyalin kodenya). Add-on itu
  membuat salinan karakter berbahan XIYAG dan menyembunyikan yang asli; itu cara kerja add-on tersebut.
- **B-17**: framing *Face* di Shorts Ready kini diletakkan di tulang mata (sebelumnya tanduk Yvonne membuat wajah
  terpotong).

## B-45: bayangan NoTables lebih tajam, pita di perut hilang (5 Des 2026)
- Yang berubah: outline tidak lagi membayangi badan (pita bergaris di perut Kay, pola di rambut). Sun bayangan sekarang
  tajam seperti Sun di file NoTables. Di 6 karakter, selisih dengan Goo turun dari 9,0 ke 5,1.
- Coba: buka file NoTables lama, klik Apply NoTables lagi (agar Sun dan material diperbarui), lihat perut dan rambut.
- Tidak menghalangi: kalau viewport terasa lebih berat atau bayangan terasa terlalu keras, kabari.

## X-18: rim putih NoTables hilang, seperti di Goo (5 Des 2026)
- Yang berubah: garis rim putih di tepi karakter NoTables (X-12) tidak muncul lagi di bawah Sun. Diukur di Goo Engine
  5.2.1: rim NoTables di sana juga tidak menyala oleh Sun, baik di file Tangtang asli maupun di file hasil Animate.
  Di 6 karakter, selisih dengan Goo turun dari 5,1 ke 1,0.
- Coba: buka file NoTables, klik Apply NoTables lagi, bandingkan dengan Goo.
- Keputusanmu (6 Des 2026): tanpa rim, seperti Goo dengan setup Animate. Lampu `RIMLIGHT` biru dari file Tangtang
  asli tidak dipasang saat Apply, dan rim putih X-12 tidak kembali. Gambar perbandingan 4 versi:
  `test-runs\goo-match\s3\rimlight\rim_options_tangtang.png`.


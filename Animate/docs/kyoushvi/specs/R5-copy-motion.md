# R5 — Copy Motion: gerakan satu karakter ke karakter lain (19 Nov 2026)

Permintaan Kyoushvi: "apakah bisa buatkan aku copy motion (bone maupun mesh)? karena aku sudah bikin di suatu karakter,
jika aku ingin buat lagi dikarakter lain sangat melelahkan jika mengulang dari awal".

Keputusan Kyoushvi (19 Nov 2026, semua pilihan yang ditawarkan):
- Sumber: **satu scene** (langsung) **dan beda file** (lewat library).
- Ikut disalin: **wajah & mulut**, **gerak objek rig**, **rambut/baju/dada dibuat ulang**.
- Keyframe: **setiap frame** (paling persis, termasuk lapisan Dance dan hasil physics).

Sebelumnya *Poses & library > Save Motion / Apply* (F2.6) sudah menyalin gerak **badan** antar karakter, tapi tanpa
wajah, tanpa gerak objek, maks 600 frame, dan harus lewat library.

## Alur pakai
Satu scene:
1. Dua karakter di satu file (karakter kedua di-setup seperti biasa).
2. Pilih karakter **tujuan** di pemilih karakter (header Animate).
3. *Animate > Poses & library*: pilih **Body / Face / Move / Hair** (semua menyala), **Part** (Whole Body, Upper
   Body, ...), **Flip** bila perlu.
4. Kotak **Copy motion**: **From** = karakter sumber (default: karakter lain) → **Copy Motion**.
   Rentang = frame range scene (atau preview range bila aktif); hasil di frame yang sama.

Beda file:
1. Di file karakter A: pilih A, isi Name → **Save Motion** (sekarang menyimpan badan + wajah + gerak + info rambut/dada).
2. Di file karakter B: pilih item → **Apply** di frame sekarang. Body/Face/Move/Hair dan Ease berlaku.
   **Save Pose** sekarang juga menyimpan wajah; Apply pose memasangnya (dengan key bila Insert Keyframe).

## Cara kerja (`kyoushvi/copy_motion.py`)
- **Badan**: lewat solver Pose & Motion Library (`pose_library.apply_motion`, Ease 0 untuk Copy Motion): rotasi
  tulang dalam ruang rig, dicocokkan arah rest-nya, jadi beda game, ukuran, roll, dan sudut A-pose tetap benar;
  lengan/kaki berakhir FK. Satu key per frame. Perbaikan kecil: goal solver dipasang setelah frame di-set (objek
  atau root yang bergerak tidak lagi tertinggal satu frame).
- **Wajah & mulut**: nilai shape key **seperti tampil di layar** tiap frame (dari Key yang dievaluasi: slider,
  face rig, key langsung, semuanya). Ke slider wajah karakter tujuan (`kyf_*`), dicocokkan:
  1. nama sama (game sama, atau A/I/U/E/O WuWa↔Endfield);
  2. vokal mulut menurut artinya (`lipsync.mouth_keys_for`: jawOpen_a ↔ A ↔ Mouth_A01; tanpa key vokal →
     key buka, lebih kecil);
  3. ekspresi mulut (`mouth_shapes.expressions_for`: Smile, Grin, Sad, ...; dua belahan senyum WuWa → satu
     senyum Endfield, masing-masing separuh);
  4. kedip: `E_Close` (WuWa) ↔ `Blink` (Endfield) ↔ `biyan` (NTE) ↔ `まばたき` (MMD), juga kiri/kanan.
  Key yang bergerak tapi tak punya padanan disebut di Activity. Rahang/gigi bawah ikut mulut seperti lipsync.
- **Mata** (sejak 20 Nov 2026, B-26): arah lirik per frame (samping, atas) dalam sumbu rig, bukan nama key:
  Endfield memutar bola mata ke bone `Eye-Track-Master`, NTE menggeser `CTRL-Eye-Aim` yang men-drive `look_*`,
  WuWa `EyeTracker`. Dibaca dari bola mata (`ORG-eye.L/R`, 25° = lirik penuh) atau dari key look searah sumbu;
  ditulis lewat kontrol mata tujuan yang diuji dulu (digeser ±sedikit dari 0, mata dibaca, matriks 2x2 dibalik,
  dibatasi Limit Location-nya); tanpa kontrol → slider wajah key look. Ikut di Pose (Apply) dan Flip.
- **Gerak objek**: gerak objek rig dari frame pertama (lompat/pindah di Object Mode), diputar ke arah hadap
  karakter tujuan dan diskala dengan tinggi pinggul; tulang **root** juga (berjalan maju).
- **Rambut/baju/dada**: tidak disalin (bone rambut tiap karakter beda). Spring dan Chest yang dimiliki sumber,
  atau yang sudah ada di tujuan, di-bake ulang di tujuan pada frame yang disalin.
- **Mengganti**: di frame itu gerak badan tujuan, slider wajah yang mendapat padanan, dan hand slider tujuan
  (jari hasil copy sudah memuatnya) diganti. Lapisan Dance milik tujuan tetap di atas (disebut di Activity).
- **Cepat**: saat melangkah frame semua mesh karakter disembunyikan. Nilai wajah dibaca dari mesh pengganti
  1 vertex yang membawa salinan driver shape key wajah (`_FaceReader`), jadi Blender sendiri yang menghitung
  slider, driver face rig WuWa/Endfield, dsb., tanpa mengevaluasi mesh 69 ribu vertex. Driver yang tak bisa
  disalin (F-curve modifier) → kembali membaca mesh asli. Pengganti dihapus sesudahnya.
  Terukur Changli → Yvonne, 240 frame: rekam 1,6 dtk (sebelumnya 14,5 dtk lewat mesh), tempel 5–7 dtk.
- Library: item boleh memuat `face`, `move`, `secondary` (opsional, versi tetap 1; item lama tetap terbaca).
  Flip juga menukar sisi key wajah (`M_Smile_L` ↔ `M_Smile_R`) dan gerak. Batas motion library 600 → 3600 frame.

## Kriteria berhasil (terukur)
- Dua rig sintetis beda ukuran (1,25x), roll, A-pose, posisi dan arah hadap: setiap tulang menunjuk arah yang sama
  di ruang rig masing-masing pada semua frame (< 2°); key setiap frame; key lama tujuan diganti.
- Wajah: A sama per frame (< 0,01), senyum dua belahan → senyum utuh, kedip ikut; key setiap frame; key tanpa
  padanan dilaporkan, key yang diam tidak.
- Gerak: tujuan tetap di tempat dan arah hadapnya di frame pertama; lompat 0,3 m → 0,375 m; root 0,5 → 0,625.
- Face saja: wajah disalin ulang, badan tidak disentuh.
- Library: Save Motion memuat wajah + gerak; Apply di frame 40 membawa wajah dan lompatan; Save Pose memuat wajah.
- Pembaca 1 vertex = wajah asli: di rig sintetis (driver ala face rig) dan di Changli (108 key, 58 driver
  bawaan WuWa) selisih < 0,0001.
- Karakter asli: Changli (WuWa) → Yvonne (Endfield), 24 frame: mulut A dan senyum cocok, spring rambut Yvonne
  di-bake, < 60 dtk (terukur 4–6 dtk).

## Tes
- `tests\kyoushvi\r5_copy_motion_blender.py` (38 cek; `R5_SKIP_HARNESS=1` = tanpa Changli/Yvonne).
- Screenshot panel: `docs/kyoushvi/ui/r5_copy_motion.png`.
- Tetap lulus: `f2_6_pose_library` 27, `r4_mouth` 49, `r2_ux` 162, `r2_lipsync` 25, `r3_lyrics` 23,
  `r1_revision` 77, `f2_9_magic` 11, `f0_6_branding` 17.

## Perbaikan 19 Nov 2026 (laporan Kyoushvi: "untuk copy motion masih ada kesalahan")
Kasus Kyoushvi: motion "no money" dari Fluorite (Endfield, file `NOVEMBER\10`) ditempel ke Elyms (NTE, file
`NOVEMBER\12`). Diukur di file aslinya (dibuka read-only): badan dan anggota badan sudah 0°, tapi **jari meleset
45–170°** dan Elyms **ikut berputar 19°**. Tiga penyebab, masing-masing dengan tes gagal dulu di
`r5_copy_motion_blender.py` (rig sintetis kini punya switch IK/FK di ORG-hand dan rantai palm → drv → jari):
1. **Switch IK/FK di-key setelah solve.** Jari Rigify tergantung di bawah ORG-hand, yang mengikuti tangan IK atau FK
   menurut switch. Elyms dalam IK: jari dihitung di bawah tangan IK yang diam, lalu switch pindah ke FK dan jari ikut
   pindah. Kini switch di-key ke FK dulu (`pose_library._key_switches`), baru tulang dihitung.
2. **Hand slider tujuan dinolkan setelah solve.** Slider menekuk tulang `MCH-*_drv` tempat jari tergantung; kini
   dinolkan sebelum solve. (Ini yang membuat jari kanan Fluorite salah saat motion ditempel ke dirinya sendiri: tangan
   kanannya dianimasikan dengan hand slider.)
3. **Root disalin sebagai posisi absolut.** Root Fluorite memang diputar 19° (tempat berdiri, bukan gerak); kini gerak
   root dihitung dari frame pertama dan ditempel di atas root tujuan sendiri. Item library lama ikut benar (baris
   pertama dikeluarkan saat Apply).
Hasil di file asli: Elyms 0,0° di semua tulang termasuk setiap ruas jari, root 0°; Fluorite ke dirinya sendiri 0,0°.
Tes: `r5_copy_motion` 41 cek; `f2_6_pose_library` 27, `r4_mouth` 49, `r2_ux` 162, `r1_revision` 77, `f2_9_magic` 11.

## Belum / batas
- Rentang tujuan = rentang sumber (frame yang sama). Menempel di frame lain: lewat library (Apply di frame mana pun).
- Dua key sumber yang bertemu di satu key tujuan dijumlahkan (dibatasi rentang slider).
- Alis belum dicocokkan antar game (hanya nama sama). Arah lirik mata sudah (20 Nov 2026); ukuran pupil belum. Key vokal kedua Endfield
  (`mouth_a_normal` dst.) belum dipetakan: dilaporkan tanpa padanan.
- Key setiap frame: hasil persis, tapi lebih berat diedit; untuk mengedit, ubah sumber lalu Copy Motion lagi.

## Perbaikan 20 Nov 2026: mata (laporan Kyoushvi: "motion mata tidak tercopy sama sekali")
Detail dan bukti: `BUGS.md` B-26. Kode `kyoushvi/eye_gaze.py`; item library boleh memuat `gaze` (daftar
[samping, atas] per frame) dan `face.look` (key look sumber yang tidak disalin ulang).
- Kriteria: rig sintetis Endfield-style (bola mata) → NTE-style (`CTRL-Eye-Aim`, X lokal = -X rig, key look +
  diagonal): lirik 25° ke +X → `look_L` penuh, lirik atas setengah → `look_U` 0,5; NTE-style sebagai sumber terbaca
  dari key look tanpa diagonal terhitung dua kali; Pose dan Flip ikut. Yvonne → Nanally: arah sama.
- File asli Fluorite ↔ Elyms: selisih ≤ 0,01 lirik penuh di kedua arah.
- Tes: `r5_eyes` 17 cek; tetap lulus `r5_copy_motion` 41, `f2_6_pose_library` 27, `r2_ux` 162, `r1_revision` 77,
  `r4_mouth` 49, `f2_9_magic` 11, `b24_hair_calm` 9, `f1_4_animate_ui` 28, `f0_6_branding` 17.
- Item library lama tidak punya data mata: **Save Motion ulang** dari karakter sumber.

# Handoff lane L-walk (Q-01)

Branch `ky/L-walk` (di atas `kyoushvi/main` 0a87d46; commit WIP lane sebelumnya dibongkar dan dipecah), worktree
`E:/Keshii/Dev/wt/L-walk`. Tidak di-push. Spec: `specs/Q-01.md` (detail gait, angka lengkap).

Lane ini sempat berhenti (jeda kuota, 21 Nov 2026). Commit `wip(L-walk)` terakhir hanya berisi catatan dokumen ini
dan spec; sudah dicek ulang, dibongkar (`git reset --soft`) dan diganti satu commit `docs(walk)`. Kode tidak berubah
di sesi lanjutan: angka di bawah diukur ulang pada kode yang sama (lihat "Verifikasi ulang").

## Selesai
- **Gait dari key pose** (`walk_generator.py`, `_Gait`): contact / down (0,1 siklus) / passing / up; stance 0,6 dengan
  double support 0,1 siklus per langkah (toe-off dihitung per walk); swing yang mulai dan mengerem halus (kecepatan
  dan percepatan menyambung di toe-off dan heel strike); kaki berguling di atas tumit lalu di atas jari; langkah
  0,7 × tinggi pinggul, bob 0,04; pinggul turun supaya lutut lentur di langkah terpanjang (seluruh walk diperiksa,
  langkah dipendekkan bila perlu dan laporan menyebutnya).
- **Key jarang di frame utuh** (MOTION-08): dicuplik tiap 0,25 frame, key di pose kunci + frame utuh tempat key
  meleset dari gerak; handle searah kemiringan gerak (tipe Free, satu garis). Tidak ada key walk di frame tempat
  user punya key sendiri (key user disingkirkan, tidak terkubur).
- **Gaya** (MOTION-09): postur (lean, angguk kepala, bahu turun, tekuk lutut, toe-in Cute) + timing (heel-off, dorong,
  heel drag Tired, spring Happy/Cute) + variasi ber-seed per siklus (pengaturan sama = key sama).
- **Rotasi pinggul dari langkah** (≥ 3° per sisi dengan Arm Swing 0), **mulai dan berhenti** di mode Forward
  (mulai dari diam, berhenti di pose contact).
- **Rig tanpa jari di lantai** (WuWa): titik ujung jari virtual 0,4 panjang kaki di depan ball.
- **Penyimpanan**: tetap key ledger fitur `walk` di action karakter (keputusan tetap Kyoushvi), record schema 3;
  walk schema 2 dan walk lama tetap bisa di-Update/Clear persis.
- **File lama**: langkah migrasi `walk sliders of Animate 0.9` (default slider lama 0,42 / 0,025 / 20 kembali di
  panel bila walk dibuat dengan itu): tidak ada Update Walk merah palsu.

## Sebagian / sisa
- **Lapisan NLA COMBINE + "Bake into my animation"**: tidak dibuat (keputusan: tidak ada lapisan NLA fase ini).
  Wiring yang dibutuhkan nanti: `invariants.walk_policy` mendapat `layers=("Animate",), anim=True`, dan
  `_walk_removal` (`animate_sections.py`) menghitung key lapisan.
- **ID gaya buta ≥ 80 % dan A/B Kyoushvi**: cek Kyoushvi sendiri (lihat "Yang perlu dicoba"). Yang terukur di sini:
  beda postur antar-gaya dengan slider sama ≥ 6,6° (sebelumnya 0°).
- Jalur melengkung Forward (MOTION-09) bukan bagian baris Q-01.

## Metrik (sebelum = `kyoushvi/main` feb505a; `walk_generator.py`, `qa/metrics.py` dan `qa/invariants.py` sama persis
dengan 0a87d46, dicek dengan `git diff`; tes yang sama dengan `Q01_ROOT=<salinan main> Q01_BASELINE=1`)
| Ukuran (Casual Female Forward) | Sebelum | Sesudah | Target |
|---|---|---|---|
| Telapak meluncur 24 / 30 / 60 fps | 9,0 / 14,8 / 14,9 mm | 0,83 / 0,63 / 0,65 mm | < 2 mm |
| Lompatan kecepatan kaki di kontak 24 / 30 / 60 | 3,58 / 2,83 / 0,11 cm/frame | 0,32 / 0,23 / 0,08 | ≤ 0,5 |
| Double support per periode | 3,1-3,2 % | 9,4-9,8 % | 8-12 % |
| Key di luar frame utuh | 1368-1710 dari 1895 | 0 | 0 |
| Kaki terpanjang / panjang kaki | 1,009 | 0,996 | ≤ 1 |
| Putaran pinggul, Arm Swing 0 (Female / Male) | 0 / 0° | 4,8 / 3,5° | ≥ 3° |
| Langkah per menit 24 / 30 / 60 | 110,8 | 110,8 | 105-115, ±2 % |
| Semua gaya × body × fps: lompatan terburuk / telapak terburuk | 5,69 cm/frame / 16,5 mm | 0,41 / 1,75 mm | ≤ 0,5 / < 2 |
| Changli 60 / 24 fps: telapak, lompatan | 12,5 mm, 0,09 / 7,6 mm, 3,06 | 0,36 mm, 0,07 / 0,28 mm, 0,46 | |
| Yvonne 60 / 24 fps: telapak, lompatan | 13,8 mm, 0,09 / 8,4 mm, 3,26 | 1,85 mm, 0,09 / 1,42 mm, 0,41 | |

Harness invariant (`p0_invariants -- --features walk --no-scenarios`, 24/30/60 fps, varian reload dan re-enable di
30 fps): 114 lulus, 0 gagal, 17 expected red, 0 XPASS. Hijau baru: `outcome@24/30 walk: no foot jump ...` (0,32 /
0,23 cm/frame; 60 fps 0,08). Tetap expected red: skate dan double support versi pergelangan kaki (25,4 / 24,5 /
25,6 mm; 0 %), dan `walk@* clear: control keys *` (RELIABILITY-08, kunci dada milik L-chest).

## Verifikasi ulang (21 Nov 2026, sesi lanjutan, kode sama)
- `q_01_walk_key_poses_blender.py` dengan Changli dan Yvonne: **144 cek, 0 gagal**. Yvonne 60 fps telapak 1,85 mm
  (ball.L; tumit 0,74, ujung jari 0,71), 24 fps 1,42 mm; Changli 0,36 / 0,28 mm.
- `run_all.py --jobs 1 --skip-harness` atas 20 tes yang menyentuh walk (f2_4 ×2, f2_8, f2_9, fix_jobs,
  fix_magic_ledger, fix_ui, q22_shot_camera, q_06_wiring, r1, r2_ux, s1_04, s1_05, s1_20, s1_21, s1_30, s1_31,
  s1_40, s1_60, s1_95_guards): 19 hijau, `s1_60` merah sekali di bagian C (jatuh limp 30 fps vs 24 fps, fisika
  Bullet, tanpa walk). Bagian C dijalankan ulang sendirian di branch ini dan di salinan `kyoushvi/main` 0a87d46:
  keduanya hijau dengan angka sama (1,8 cm; 139,9 vs 136,7 cm); `s1_60` penuh sendirian: 86 cek, 0 gagal. Jadi itu
  flake fisika di mesin yang dipakai bersama, bukan dari lane ini.
- Harness invariant walk (perintah di atas): 114 lulus, 0 gagal, 17 expected red, 0 XPASS (sama dengan sebelumnya).
- Catatan "2,1 mm Yvonne 60 fps" dari jeda lalu berasal dari percobaan kemiringan satu sisi yang **tidak** dipakai
  (kode memakai selisih tengah ±0,001 frame). Penyebab margin 1,85 mm dicari ulang, lihat Open issues.

## Tes yang diubah (D-run-1; commit `test(...)` sendiri)
- `tests/kyoushvi/f2_4_walk_generator_blender.py` K2: lengan kembali ke posenya setelah satu siklus "dalam 3°"
  (dulu 0,1°). Alasan: MOTION-09 meminta variasi ber-seed per siklus, jadi siklus tidak lagi identik.
- `f2_4_walk_generator_blender.py` K3: root menempuh jarak yang dilaporkan walk, antara 2 stride × (siklus - 1) dan
  2 stride × siklus, dan mulai/berhenti dari diam (dulu tepat 2 stride per siklus). Alasan: Q-01 meminta langkah
  mulai dan berhenti (langkah pertama dan terakhir lebih pendek).
- `tests/kyoushvi/s1_30_walk_idle_blender.py` E3: kontrol kaki yang tertanam diam (< 1 mm) dari heel strike sampai
  seperempat siklus (dulu setengah siklus). Alasan: Q-01 mengangkat tumit di ±0,3 siklus lalu kaki berguling di
  atas jari (kontrol bergerak); maksud tes (root yang diputar tidak membuat kaki meluncur) tetap, E5 tetap sama.
- Tes data-safety tidak dilonggarkan: `fix_magic_ledger` P2/P2e, `s1_04` T3/T7 dan `s1_60` D merah di WIP lane ini dan
  hijau lagi lewat perbaikan kode (handle Free, tidak menumpuk key di frame key user), bukan lewat tes.

## expected_red.json
- **Dihapus**: `outcome@[23][04] walk: no foot jump over 0.5 cm/frame at toe-off or heel strike` (MOTION-04). Kini
  hijau di 24 dan 30 fps (0,32 / 0,23 cm/frame).
- **Tetap, hanya teks `why` diperbarui** (cek dan cakupan sama): `outcome@* walk: a planted foot skates under 2 mm`
  dan `outcome@* walk: both feet down 8-12 % of the time`. Keduanya membaca pergelangan kaki (kepala `DEF-foot`,
  8-9 cm di atas lantai) dengan pita 1 cm: telapak kini tidak meluncur (< 1 mm) dan double support telapak 9-10 %,
  tapi pergelangan kaki bergerak ±2,5 cm saat kaki berguling dari tumit, dan dua pergelangan kaki tidak pernah di
  pita bersamaan pada walk tumit-ke-jari. Usul untuk integrator/pemilik harness: ukur di telapak (tumit, ball, ujung
  jari, pita 2 mm) seperti `qa/q_01_walk_quality.py`; maka kedua entri bisa dihapus.

## Wiring UI
Tidak ada. Tombol, slider dan `draw_cycle` sama; laporan Make Walk bisa menambah "Steps shortened to ... of the hip
height so the legs keep a soft knee." Tidak ada baris baru untuk `__init__.py`.

## Yang perlu dicoba Kyoushvi
1. Changli, 30 fps, Walk Casual Female **Forward**, 4 siklus: lihat langkah pertama dari diam, kaki tidak meluncur
   saat mendarat, langkah terakhir berhenti di pose contact. Bandingkan dengan walk dari `kyoushvi/main` (A/B).
2. Ganti Style (Casual / Happy / Tired / Cute) tanpa melihat nama: bisakah ditebak dari siluet? (target ≥ 80 %).
3. Arm Swing 0: pinggul tetap berputar.
4. Graph Editor: key walk di frame utuh, jarang; geser satu key, kurva tetap halus (V > Aligned untuk mengedit
   handle berpasangan).
5. Body Male di Hero: langkah dipendekkan sampai sama dengan Female (lihat Open issues) — apakah terasa kurang
   "berat"?

## Open issues
- Male Casual dipendekkan ke ±0,68 tinggi pinggul (sama dengan Female) di Hero supaya lutut lentur; deskripsi body
  Male ("longer steps") tidak lagi terlihat dari panjang langkah di rig itu.
- Margin 24 fps tipis di beberapa kasus: Changli 0,461 cm/frame (batas 0,5), Yvonne kaki 0,9999 dan telapak 1,85 mm
  di 60 fps.
- Yvonne 1,85 mm (batas 2) bukan kaki yang meluncur, tapi geometri titik ukur: "ball" = ekor `DEF-foot`, di Yvonne
  sendi 3,85 cm **di atas** lantai (ujung jari di lantai). Saat jari turun memutar tumit (mendarat), titik itu bergerak
  maju 0,327 mm per mm turun (3,85 / 11,77 cm); saat kaki mengelupas di ujung jari (toe-off) maju 0,564 mm per mm
  naik (3,85 / 6,83 cm). Di pita "menyentuh" 2 mm: 0,65 + 1,13 = 1,78 mm, searah. Terukur 1,85. Titik di lantai
  (tumit 0,74, ujung jari 0,71 mm) jauh di bawah batas. Dicoba (diag, tidak di-commit): toleransi key setengahnya
  → 1,96 mm (bukan masalah fitting key); margin jangkau 0,99 (bukan 0,997) → 1,70 mm (kecil, mengubah postur semua
  rig, tidak dipakai). Di 24 fps angkanya lebih kecil (1,42), kemungkinan karena cuplikan 0,25 frame lebih jarang
  (10 ms, 60 fps 4 ms) sehingga cuplikan terakhir di pita lebih jauh dari tepinya (belum diukur terpisah).
- Merge: `kyoushvi/main` akan membawa `"ky_spring_layer"` di `walk_generator._LAYER_RECORDS` (merge L-spring). Lane
  ini tidak mengubah baris itu; bila konflik, pertahankan entri spring.
- Undo Magic menganggap key yang terlihat di sebuah frame sebagai key user (tidak membaca ledger): walk kini
  menghindari frame key user, tapi bila Kyoushvi punya key tepat di frame mulai atau akhir walk, key itu tetap
  tertumpuk. Perbaikan yang benar ada di Magic (lane Magic, yang memindah overlap/easing ke lapisan sendiri).
- Make Walk lebih lambat dari main: 0,39 / 0,39 / 0,62 dtk di 24 / 30 / 60 fps pada Hero (main 0,16 dtk; gait Q-01
  pertama 0,54 / 0,59 / 0,89 dtk, dipercepat di commit `perf(walk)` dengan key sama persis), karena gerak dicuplik
  tiap 0,25 frame dan key dipilih adaptif. `s1_04` T3 (batas 0,5 dtk untuk seluruh klik) 0,32 dtk saat laptop
  dipakai 4 agent. Klik pertama di satu sesi Blender menambah ±0,1 dtk: `keyops` memuat `numpy.ma` saat pertama
  dipakai (bukan modul lane ini).
- Kriteria lompatan "cm/frame per 0,25 frame" bergantung fps; gaya ekstrem (Cycle Length sangat pendek + langkah
  panjang) bisa melewatinya di 24 fps. Skor pop (tidak bergantung fps) < 0,65 di semua kasus terukur.

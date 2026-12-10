# Handoff lane L-spring2 (Q-10 sisa, S1-20 C1, PERF-11, PERF-12) — 27 Nov 2026

Branch `ky/L-spring2` (worktree `E:/Keshii/Dev/wt/L-spring2`). Di atas `kyoushvi/main` @ `b855e1a` (main di-merge ke
lane di `3d329d7` dan `796a315`, keduanya tanpa konflik; kode spring main sama dengan `5e088bf`). Spec: `Q-10.md`
bagian 4, `Q-11.md` bagian 4. Tidak ada push.

## Selesai (dibuktikan tes)
1. **SECONDARY-01 W1 hijau**: walk maju rata-rata deviasi untaian 10,16 / 10,05° → **4,69 / 6,54°** (Casual / Happy,
   batas 10°), 0 bone di batas sudut. Penyebab: target tiap langkah ada di akhir langkah, ujung di awal langkah, jadi
   badan yang bergerak tetap menarik ujung maju sebesar kecepatan × dt; kini gerak titik gantung rantai selama langkah
   dikurangkan dari target (Galilean). Kelas STRAND: redaman 0,85, follow 0,25.
2. **SECONDARY-12 A hijau, A2 dan A3 baru**: pre-roll kini membaca detik sebelum bake (`Spring.begin_steps`). Walk
   dari frame 1 bergerak sama dengan walk yang sama setelah 1 dtk berdiri: **0,00 / 0,05 mm/frame** (batas audit 2).
   A2: bake preview range dari frame 31 meneruskan gerak rambut bake utuh: **0,73 mm/frame** (dulu 5,1; 27,3 sebelum
   Q-10). A3: badan yang dipotong 0,5 m ke frame 1 (seperti dari tembakan lain) tidak menendang rambut:
   **0,00 mm/frame** dari badan yang sama tanpa potongan (pre-roll tanpa aturan potongan: 41,7).
3. **q_11 J tetap hijau**: jitter < 0,85 di 100 % bone kontak (dance terbesar 0,746, walk 0,621). Patch galilean di
   `_paused` (rumus targetnya sama dengan lane ini) membuat J merah 69,6 % pada kode saat itu; di lane ini J hijau
   bersama cek lompatan baru (run sebelumnya: tidak lagi membaca sub-frame di tulang kering walk pada sepertiga frame)
   dan start "gerak sudah berjalan". Mana dari keduanya yang menyembuhkan patch itu tidak saya isolasi; yang terukur:
   start "rambut diam" membuat J merah lagi (78,3 % / 71,4 %).
4. **PERF-01 / S1-20 C1 hijau**: Make Spring Changli 900 frame, Both, Collide: **43-57 → 18,7 ms/frame** (yang lebih
   cepat dari 2 bake: 16,8 dan 17,3 dtk; batas 30; 21,1 dan 26,4 di dua run lane terakhir dengan 1 Blender lane lain
   jalan).
   Solver: bone per tingkat (slice), data per putaran dihitung sekali, rencana shell, sudut peta kedalaman per sel,
   `swing` dua perkalian, menulis lapisan 1 kali per kurva. **Angka solver identik sampai bit terakhir** dengan sebelum
   optimasi (replay 1864 panggilan solver Changli). Di 24/30/60 fps (walk 30 dtk, Both + Collide, `Q-10.md` bagian 4):
   Changli 84,1/40,2/20,2 → 32,8/20,6/14,0 ms/frame (main 24 fps di beban CPU 60 %; pagi tadi 52,2), Yvonne
   37,8/32,2/23,1 → 27,2/24,2/15,7; solver saja (replay
   panggilan yang sama, ms CPU) Changli 25,5/19,8/11,7 → 19,8-21,7/13,1-14,4/8,6-9,1, Yvonne 18,7-21,2/17,8-18,3/
   10,2-10,3 → 15,9-16,0/15,6-18,0/8,6-8,7.
5. **PERF-11 / S1-20 C3 tidak lagi flaky**: collider siap **0,83 dtk vs 1,73** bake per part (48 %, batas 60 %; dulu
   45-70 %; run lane terakhir 0,86 vs 1,96 = 44 %). Peta kedalaman satu ray per arah (0,21 → 0,09 dtk per shell,
   jari-jari beda ≤ 0,017 mm), bobot mesh dibaca lewat daftar datar.
6. **q_10 P**: 163 bone tanpa Collide **6,66 → 4,22 ms/frame** (batas 8; di bawah beban kemarin 8,4-10,1 = merah);
   dengan Collide 15,94 → 9,96 (INFO, target jangka panjang 8). Run lane terakhir (1 Blender lain jalan): 5,67 / 14,87.
7. Entri expected red dihapus: SECONDARY-01 W1, SECONDARY-12 A Casual, PERF-01 C1. Tidak ada entri baru.

## Belum
1. **PERF-12 (5x key lebih sedikit) tetap expected red**, alasan diperbarui dengan angka lane: sintetis 30 fps **2,94x**
   pada 0,3° (3,47x pada 0,5°, 4,00x pada 0,75°, **4,46x bahkan pada 1,0°**; 60 fps 5,73x), Changli 60 fps 3,84x.
   Bone median menyimpan 282 dari 900 key, ujung rok 630: penipis butuh key di setiap belokan ayunan yang digerakkan
   walk 2,5×/dtk. Solver lane ini tidak mengubah gerak itu (angka sama sampai bit). 5x pada 0,3° butuh pegas yang lebih
   tenang atau toleransi lebih longgar: **keputusan selera untuk Kyoushvi** (lihat "Pertanyaan").
2. **Target jangka panjang Q-10 8 ms/frame dengan Collide**: sintetis 9,96, Changli solver ±15 ms/frame (beban
   rendah). Yang tersisa adalah jumlah panggilan numpy per langkah 120 Hz (±600); dua jalan yang diukur: cincin rok 1
   putaran di langkah antara (−8 %) dan collider setiap langkah kedua di antara frame (−8 %), keduanya mengubah fisika,
   tidak dipasang.
3. **Ujung rok kena batas 50° sekali per langkah walk** (skenario Q-06 sintetis, rantai `hem*.005`): 2-3 frame,
   zig-zag ±1 cm di ujung. Bukan dari cincin atau soft limit (keduanya dimatikan: tetap). Kandidat lane berikut (L-chest
   menyentuh urutan bake, bukan ini); cek berjendela di rok Changli/Laevatain.

## Keputusan yang saya ambil (Kyoushvi tidur, opsi yang disarankan)
1. **Awal bake = "gerak sudah berjalan"** (seperti main) bila animasi diam sebelum frame pertama, atau bila badan
   dipotong ke frame pertama: satu akar rantai atau bone untaian bergerak lebih cepat dari `CARRY_SPEED` (5 m/dtk,
   batas yang sama tempat solver membawa rambut melewati frame di tengah bake). Make Walk menaruh pose awalnya di frame
   sebelum walk; di Changli lengan berpindah 0,52 m dalam satu frame, jadi itu potongan. **Disimulasikan** bila animasi
   sudah bergerak sebelum frame pertama (preview range, bake ulang dari tengah gerak) atau bergerak pelan ke frame
   pertama, mulai dari potongan terakhir di detik itu. Satu batas untuk dua tempat, jadi bake dari frame 1 dan bake
   yang sama dengan berdiri di depannya memperlakukan gerak yang sama dengan cara yang sama (A). Ditolak: "rambut mulai
   diam" (q_11 J merah, potongan ke tengah dance jadi cambukan) dan "diam sampai frame sebelumnya = potongan" (A Happy
   3,11 mm/frame).
2. **f2_3 K3/K4**: kepala kini mulai bergerak di frame 5 (bukan 1). Di main K3 hanya lulus karena pembulatan langkah
   pertama di 24 fps (kecepatan 1,11 alih-alih 1,33 m/s); sejak Q-10 perjalanan stabil tidak menyeret rambut dan bake
   mulai dengan kecepatan badan. Cek tetap "ujung tertinggal > 2 cm" (kini 0,20 m), K4 tetap (0,084 vs 0,222).
3. **r1 B-18 "kepala diam"** dibaca dari bake key setiap frame: kurva yang dijarangkan (Q-06) di frame 5 bergeser
   2,5e-05 karena key ditempatkan untuk anggukan di frame 10; bake rapatnya identik (tidak ada dorongan sebelum frame 10).
4. **S1-20 C1 = yang lebih cepat dari 2 bake** (batas tetap 30): kode yang sama terukur 25,1 sendirian dan 30,0 di
   samping 2 Blender lain. **S1-20 K2**: batas frame change +3 untuk pre-roll (frame sebelum + satu detik sebelum +
   kembali).
5. **q_10 A** membandingkan dengan walk yang sama setelah berdiri (keputusan run sebelumnya, saya pertahankan): cek lama
   ("awal ≤ dua detik kemudian") membandingkan awal walk Q-01 (dari diam, berakselerasi) dengan langkah stabilnya.
6. Optimasi yang mengubah pembulatan bit terakhir **tidak dipasang**: sistem kontak ini chaotic (rok Changli mengambil
   jalur lain 29 cm di frame 257 dari perbedaan 1e-16), dan untungnya < 3 %. Peta kedalaman (beda 0,017 mm) dipasang
   karena memotong 0,25 dtk per bake dan membuat C3 stabil.

## Perubahan kode
- `setup_wizard/kyoushvi/spring_solver.py`: target Galilean, `PREROLL_HZ`, `start(pose, frame, until=None)`, urutan
  tingkat di dalam solver (`_in_order`, `_colliders_in_order`, `_link_plan`, `_subtree_plan`), `_Pair`/`_Lerp`,
  `DepthMap` sudut per sel, `swing` baru, `q_continuous` numpy.
- `setup_wizard/kyoushvi/sway_spring.py`: `Spring.begin_steps` + `step`, `_Roots`/`_remember` (cek lompatan),
  `_same_pose`, `_cut` (potongan lebih cepat dari `CARRY_SPEED`), `HeadShell.outermost`, `_ScannedMesh.read`,
  `sample_arrays`/`samples`, `_Channels.values` numpy, `_write_rows` satu tulis per kurva, `spring_steps` menjalankan
  pre-roll sebagai langkah job.
- `secondary.py` tidak diubah (re-bake lewat `spring_steps` ikut lebih cepat).

## Tes yang diubah dan alasannya
- `tests/kyoushvi/f2_3_sway_spring_blender.py` K3/K4: kepala mulai bergerak di frame 5 (Keputusan 2).
- `tests/kyoushvi/r1_revision_blender.py` B-18 "kepala diam": bake key setiap frame, frame 5 dan 9 (Keputusan 3).
- `tests/kyoushvi/s1_20_spring_one_pass_blender.py`: C1 yang lebih cepat dari 2 bake, K2 +3 frame change (Keputusan 4).
- `tests/kyoushvi/q_10_spring_solver_blender.py`: A dibanding walk setelah berdiri (run sebelumnya), A2 dan A3 baru
  (A3 gagal di kode sebelum aturannya: 41,7 mm/frame; kini 0,00).
- `tools/kyoushvi/qa/q_10_spring_measure.py`: `_walk_bake` (`cut=` dan `stand=` untuk A3: badan berdiri di pose
  pertama walk, jadi satu-satunya gerak ke frame 1 adalah potongannya; W dan A memakai key Make Walk apa adanya),
  `forward_walk(lead)`, `cut_start` (A3), `walk_start` dengan key setiap frame.
- `tools/kyoushvi/qa/expected_red.json`: 3 entri dihapus, alasan 2 entri PERF-12 diperbarui. Tidak ada entri baru.
- Tes data-safety (Clear persis, ledger, Esc) tidak diubah.

## Tes lane
Run terakhir di commit `9837e4c` (kode sama dengan HEAD; sesudahnya hanya docs):
`python tools/kyoushvi/run_all.py --tier fast --jobs 1` dengan 29 item (`--only` tiap nama di tabel), karakter
harness ikut (read-only, tidak disimpan), 1 Blender lane lain jalan di laptop. **28 lulus, 1 merah (ruff), 0 timeout,
0 error**: 1907 cek Blender + 51 unittest lulus; expected red 55 cek dalam 5 temuan (ENG-01 ×20, MOTION-04 ×6, PERF-12
×2, RELIABILITY-08 ×24, SECONDARY-04 ×3), tidak ada XPASS. Ruff merah karena satu temuan yang sudah ada di
`kyoushvi/main` (`setup_wizard/kyoushvi/rig_settings.py:195` E501, dari commit R8 `365a0bb`; bukan file lane, tidak saya
sentuh). Lama run 6393 dtk, termasuk ±79 menit laptop tidur (Windows: sleep 08:36, bangun 09:55) di tengah
`q_06_wiring`; tes itu sendiri ±80 dtk seperti run sebelumnya.

| Item | Hasil |
|---|---|
| ruff | merah: 1 temuan lama di `rig_settings.py:195` |
| `p0_09_expected_red_test.py` | 7 lulus |
| `q_06_thin_test.py` | 9 lulus, 16 dilewati |
| `test_p0_metrics.py` | 35 lulus, 20 cek expected red |
| `b24_hair_calm_blender.py` | 9 |
| `b29_skirt_leg_radius_blender.py` | 3 |
| `f2_3_sway_spring_blender.py` | 25 |
| `f2_9_magic_blender.py` | 11 |
| `fix_jobs_blender.py` | 15 |
| `fix_magic_ledger_blender.py` | 13 |
| `nte_hair_bones_blender.py` | 5 |
| `p0_invariants_blender.py` | 1112, 33 expected red (MOTION-04, RELIABILITY-08, SECONDARY-04) |
| `q_04_magic_blender.py` | 17 |
| `q_04_secondary_blender.py` | 10 |
| `q_06_thin_blender.py` | 131, 2 expected red (PERF-12: 2,937x) |
| `q_06_wiring_blender.py` | 24 |
| `q_10_spring_solver_blender.py` | 24 (W1 4,69/6,54°, A 0,00/0,05, A2 0,73, A3 0,00 mm/frame, P 5,67 ms/frame) |
| `q_11_collision_blender.py` | 13 (J dance 100 % ≤ 0,746, walk 100 % ≤ 0,621) |
| `q_12_spring_layer_blender.py` | 9 |
| `r1_revision_blender.py` | 77 |
| `r2_ux_blender.py` | 162 |
| `r5_copy_motion_blender.py` | 43 |
| `r7_skirt_follow_blender.py` | 18 |
| `r8_sitting_cloth_blender.py` | 13 |
| `s1_20_spring_one_pass_blender.py` | 27 (C1 21,1 ms/frame, C3 0,86 vs 1,96 dtk, K2 125 vs 242 frame change) |
| `s1_21_stale_rebake_blender.py` | 20 |
| `s1_30_walk_idle_blender.py` | 48 |
| `s1_40_magic_safe_blender.py` | 47 |
| `s1_50_copy_bulk_blender.py` | 31 |

Run sebelumnya: 9 tes spring di `c281a94` (aturan potongan CARRY_SPEED) semua hijau, C1 26,4 ms/frame; 29 item di
`3d329d7` (sebelum `db11595`): 26 lulus, merah ruff (sama), `fix_jobs` J3 (tick 0,596 dtk, kini pre-roll sebagai
langkah job: 0,098 dtk) dan `s1_20` C1.

## Teks baris STATUS.md (untuk integrator, di commit merge)
Status semua baris tetap `built`; kolom 1-3 tidak berubah. Tidak ada baris baru.

- **Q-10**, kolom catatan: bagian "Baru 21 Nov 2026 (`specs/Q-10.md`, ...) ... poni dance p99 15,9 → 7,8°." tetap;
  ganti sisanya (mulai "**Belum:** biaya simulasi Changli" sampai akhir kolom) dengan: "Sejak walk Q-01 (merge L-walk
  26 Nov 2026) W1 dan A merah (expected red). **27 Nov 2026 (L-spring2, `specs/Q-10.md` bagian 4, 24 cek):** target
  tanpa dorongan maju (Galilean) dan pre-roll yang membaca detik sebelum bake: walk maju 10,16/10,05 → 4,69/6,54° (W1,
  SECONDARY-01), 0 bone di batas, sama di 24/30/60 fps; walk dari frame 1 = walk yang sama setelah 1 dtk berdiri
  0,00/0,05 mm/frame (A, SECONDARY-12); bake preview range dari tengah walk meneruskan gerak rambut 0,73 mm/frame (A2
  baru); potongan 0,5 m ke frame 1 tidak menendang rambut 0,00 mm/frame (A3 baru); poni dance p99 7,8 → 2,1°; simulasi
  163 bone 6,66 → 4,22 ms/frame; solver saja Changli 30 fps 19,8 → 13,1-14,4 ms/frame (replay panggilan yang sama;
  optimasinya tidak mengubah satu bit pun hasil solver lane). **Belum:** 8 ms/frame dengan Collide (sintetis 15,94 →
  9,96); PERF-12 5x key lebih sedikit (2,94x pada 0,3°: keputusan Kyoushvi); Feel/Class per rantai belum punya tombol
  (lane UI)"
- **S1-20**, ganti kalimat terakhir ("26 Nov 2026 (L-fix82): C1 Changli expected red [PERF-01] ... batas 30 tetap")
  dengan: "27 Nov 2026 (L-spring2): C1 Changli 900 frame Both + Collide 43-57 → 18,7 ms/frame (yang lebih cepat dari 2
  bake, batas 30; 21,1-26,4 dengan 1 Blender lain jalan), entri PERF-01 dihapus; Make Spring walk 30 dtk Changli
  24/30/60 fps 32,8/20,6/14,0 ms/frame (main 84,1 di beban CPU 60 %/40,2/20,2), Yvonne 27,2/24,2/15,7 (main
  37,8/32,2/23,1); C3 collider siap 0,86 vs 1,96 dtk (44 %, dulu flaky 45-70 %, PERF-11)"
- **Q-11**, tambahkan di akhir catatan: "27 Nov 2026 (L-spring2): peta kedalaman satu ray per arah (0,21 → 0,09 dtk per
  shell Changli, jari-jari beda ≤ 0,017 mm); collider di solver dihitung sekali per langkah tanpa mengubah angka;
  `q_11_collision_blender.py` 13 cek tetap hijau (J: jitter < 0,85 di 100 % bone kontak)"
- **Riwayat**: "- 27 Nov 2026: merge lane L-spring2 (Fase 2: Q-10 sisa, S1-20 C1, PERF-11). Tidak ada baris baru;
  catatan Q-10, Q-11 dan S1-20 diperbarui (tetap `built`). expected_red: SECONDARY-01 W1, SECONDARY-12 A Casual,
  PERF-01 C1 dihapus; PERF-12 tetap (alasan diperbarui). Tes diubah: f2_3 K3/K4 (kepala mulai bergerak di frame 5),
  r1 B-18 kepala diam (bake key setiap frame), S1-20 C1 (yang lebih cepat dari 2 bake) dan K2 (+3 frame change
  pre-roll), q_10 A (dibanding walk setelah berdiri), A2 dan A3 baru. Tidak ada wiring UI baru."

## Catatan tes CLAUDE.md (untuk integrator)
Di baris Q-10/Q-11/Q-12 tambahkan: "Pre-roll membaca detik sebelum bake (`Spring.begin_steps`, langkah job 8 frame;
`spring_steps` menjalankannya sebelum frame pertama): animasi diam sebelumnya, atau badan dipotong ke frame pertama
(lebih cepat dari `CARRY_SPEED`, `sway_spring._cut`) → solver diam di pose frame pertama, lalu kecepatan badan; bergerak
sebelumnya → detik itu disimulasikan dari potongan terakhir (q_10 A2, A3). Di dalam solver bone diurutkan per tingkat
(`Solver._order`; Pose.rigid masuk dan Output keluar dalam urutan layout); optimasi solver harus identik sampai bit
(rok Changli chaotic): cek dengan replay panggilan solver, bukan dengan tes kualitas saja. S1-20 C1 = yang lebih cepat
dari 2 bake."

## Yang perlu dicoba Kyoushvi
Sama dengan `notes_for_kyoushvi` di hasil lane. Coba di salinan file (File > Save As dulu), jangan di file kerja.
1. **Make Spring lebih cepat.** Buka file Changli. Sidebar (N) > tab **Animate**, pilih Changli. Section **Motion**:
   **Walk**, Mode **Forward**, klik **Make Walk**. Section **Hair & cloth**: Bones **Both**, **Collide with Body**
   nyala, klik **Make Spring**. Harapan: 900 frame selesai ±17-25 dtk (dulu ±40-50 dtk); Esc tetap membatalkan.
2. **Poni tidak condong ke depan saat walk maju.** Play (Space), lihat dari samping (Numpad 3). Harapan: poni dan
   rambut pendek ikut kepala; rambut panjang dan rok tetap berayun.
3. **Bake ulang dari tengah walk.** Timeline: klik ikon jam (*Use Preview Range*), Start 60, End 200. Klik **Make
   Spring** (atau **Update Spring** bila tombolnya merah). Play dari frame 55: di frame 60 rambut meneruskan ayunannya,
   tidak mulai lagi atau tersentak. Matikan ikon jam, Make Spring lagi untuk bake penuh.
4. **Awal bake.** Lihat frame 1-10 bake penuh: rambut tidak tersentak di frame pertama (mulai seperti sebelumnya).
5. Kalau ada yang aneh (sentakan di frame pertama, ujung rok zig-zag saat melangkah), catat nama karakter dan
   frame-nya.

## Pertanyaan untuk Kyoushvi
1. PERF-12: terima ±3x lebih sedikit key pada 0,3° (sekarang), atau naikkan toleransi default *fewer keys* ke 0,5-1,0°
   (3,5-4,5x)? Saran: biarkan 0,3° (gerak rambut tetap persis), PERF-12 tetap expected red.
2. Ujung rok menyentuh batas 50° sekali per langkah (Belum 3): perlu diperbaiki sebelum rilis? Saran: cek berjendela
   dulu di Changli/Laevatain; bila terlihat "nyentak", jadikan lane kecil.

## Gate merge integrator (27 Nov 2026)
- Merge `kyoushvi/main` `85c7d79` (L-review-rest, L-hands Q-17) ke lane: `89622a9`, tanpa konflik. `expected_red.json`
  = gabungan: entri main (teks MOTION-04 dari main) tanpa tiga yang dihijaukan lane (SECONDARY-01 W1, SECONDARY-12 A
  Casual, PERF-01 C1); teks PERF-12 dari lane.
- Wiring UI: tidak perlu (lane tidak menambah tombol, properti atau panel).
- Dokumen: `ae44d1f` (catatan STATUS.md Q-10, S1-20, Q-11 dengan teks di atas, baris Riwayat; CLAUDE.md: baris S1-20
  tidak lagi menyebut C1 expected red, baris Q-10/Q-11/Q-12 mendapat catatan pre-roll, urutan per tingkat dan aturan
  replay bit-identik; bagian L-spring2 di UNTUK-KYOUSHVI.md Fase 2, Coba 1-5).
- Gate di HEAD `ae44d1f` (fast tier dengan harness, `--jobs 1`, `--require-lint`, opsi sama di kedua panggilan):
  - render, di bawah GPU lock (diambil 11:14, dilepas 11:22): **11/11 lulus** dalam 497 dtk (`q23_line_weight` 19,
    `f1_2` 40, `f1_3_shorts_ready` 42, `f1_3_shot_extras` 22, `f3_4` 25, `p0_journey` 19, `q27_vmd_import` 58 dengan
    harness, `q_20_look` 35, `q_25_alpha` 30, `s1_80_song_sound` 50, `s1_90` 48).
  - 112 item lain termasuk ruff (11:22-12:20, 3463 dtk): **110 lulus, 2 merah**, 56 cek expected red dalam 6 temuan
    (ENG-01 x20, MOTION-04 x6, MOTION-15 x1, PERF-12 x2, RELIABILITY-08 x24, SECONDARY-04 x3; main: 60 dalam 9, selisihnya
    entri yang dihapus lane), 0 XPASS, 3 baris SKIP (`f0_1` 1, `q_01` Changli 2). Spring: `q_10` 24 (W1 4,69/6,54°,
    A 0,00/0,05, A2 0,73, A3 0,00 mm/frame, P 5,94 ms/frame), `q_11` 13, `s1_20` 27 (C1 20,1 ms/frame, C3 0,91 vs
    2,06 dtk, K2 125 vs 242), `fix_jobs` 15, `q_06_thin` 131 (PERF-12 XFAIL), `q_04_secondary` 10, `q_04_magic` 17.
    Lainnya: `p0_invariants` 1112 (+33 expected red), `r1` 77, `f2_3` 25, `q_12` 9, `s1_21` 20, `r2_ux` 162,
    `q_06_wiring` 24, `s1_30` 48, `s1_50` 31, `r5_copy_motion` 43, `q_17_hands` 35, `q16_face_semantic` 194, `q_01` 144,
    `q_02_dance` 51, `q_05_retarget` 44 (MOTION-15 XFAIL), `s1_02_keyops` 49 + 24.
  - Merah 1: ruff, 1 temuan `rig_settings.py:195` E501, juga di main `85c7d79` (main punya 2: ditambah
    `sway_spring.py:1160` S112, yang hilang dengan `sway_spring.py` lane; dicek dengan `uv tool run --offline ruff check`
    di kedua checkout). Bukan file lane.
  - Merah 2: `q_04_job` J2 (job Magic 900 frame): langkah Magic terpanjang 0,368 dtk di 'Magic: hair frame 581' (batas
    0,2), langkah collider 0,772 dtk (batas 0,5), total 22,7 dtk. Saat itu Blender berjendela lain jalan (PID 25300,
    tanpa argumen, sejak 10:53). Jalan ulang sendiri di lane: **hijau 2x** (0,085/0,083 dtk, collider 0,223/0,240 dtk,
    total 16,0/15,7 dtk); main `85c7d79`, perintah sama, segera sesudahnya: hijau (0,102 dtk, collider 0,264 dtk,
    17,3 dtk). Flake beban, bukan merah baru; lane tidak lebih lambat dari main di tes ini.
  - Tidak ada merah baru dibanding main. `pre_merge.ps1 -Merge` tidak dipakai (ruff merah juga di main), jadi
    `kyoushvi/main` di-fast-forward ke `ae44d1f` dengan `git merge --ff-only ky/L-spring2`.
- Catatan: `q_04_job` J2 (batas langkah 0,2/0,5 dtk) ternyata juga peka beban seperti `s1_02` K1c/K1e dan `s1_20` C3;
  belum tercatat sebagai flake di HANDOFF-ANTIGRAVITY.md (docs agent).
- Log: `E:/Keshii/Dev/wt/_logs/L-spring2-merge-gate/` (`gate.sh`, `gate.log`, `run_A.log`, `run_B.log`, ringkasan
  JSON, log per tes di `out_A`/`out_B`, jalan ulang `q_04_job` di `out_rerun1`, `out_rerun2`, `out_main`).

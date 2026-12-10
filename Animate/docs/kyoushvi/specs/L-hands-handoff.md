# Handoff lane L-hands (Q-17)

Branch `ky/L-hands`, worktree `E:/Keshii/Dev/wt/L-hands`, berisi `kyoushvi/main` @ `005a8f3` (merge `96c8fe8` main
`a439427` L-alpha 04:54, lalu `701e803` main `005a8f3` L-dance 06:06, 27 Nov 2026; tanpa konflik). Tidak di-push. Spec: `specs/Q-17.md`. Temuan: SECONDARY-15.
Brief: `E:/Keshii/Dev/wt/_brief/lanes/L-hands.md`.

**Status 27 Nov 2026: ROADMAP Q-17 terpenuhi di 8 dari 8 karakter harness** (Fist 1: setiap ujung jari ≤ 1 cm dari
telapak, 0 tabrakan jari termasuk jempol, jempol dengan target sendiri ≤ 1 cm dari telunjuk + tengah). Siap untuk
gerbang merge integrator (angka gerbang di bagian Tes). Kode lane terakhir: `f35c16c` (+ docstring `9338d09`).

## Selesai (di branch)
- **Alat ukur** `tools/kyoushvi/qa/q_17_hands.py` (tidak memakai kode ukur add-on): mesh tangan dibaca dengan skinning
  manual; jarak tanpa tanda bantalan ujung jari ke permukaan telapak (telapak + pangkal jempol), ruas ujung yang
  menembus telapak, bantalan jempol ke telunjuk + tengah yang mengepal, tabrakan jari-jari (BVH overlap dikurangi yang
  sudah bersentuhan di model), sudut bantalan jempol ke telunjuk (dibaca pada Fist 1), tekukan, rentang. Mesh tangan
  sintetis untuk tes (`build_test_hand`). `verdict(result)` = kriteria ROADMAP per karakter.
- **Relax Hands** = tangan rileks: Fist 0,25, tekukan naik telunjuk < tengah < manis < kelingking (`relaxed_values`).
  API Walk/Idle: `queue_relaxed(rig, writer, frames)`, `write_relaxed(rig, channelbag, frames)`.
- **Spread − 0,3 × (Fist + jari)** di driver Spread (bukan jempol), batas bawah Spread −0,5. Dengan mesh, besar rapat
  dicocokkan per tangan (langkah 0,1) bila jari bertetangga bertabrakan; nilai di `ky_hand_fit["converge"]`.
- **Kepalan dicocokkan ke mesh** saat Make (bila ada mesh tangan): (1) tiap jari menutup sampai bantalannya 2 mm dari
  telapak atau ruas ujungnya menyentuh telapak / pangkal jempol; (2) jempol: sumbu ruas 2-3 dipilih dari jarak, lalu
  dicari dengan biaya tabrakan; (3) jari dicocokkan lagi pada Fist 1 dengan jempol tertutup; (4) **penyelesaian
  (settling)**: kepalan Fist 1 diperiksa dengan definisi alat ukur; jari yang masih bertabrakan diputar ke samping di
  pangkalnya (2,5° per langkah, maks. 15° per jari, × tutupnya; `converge[side]["fan"]`); jempol dicari lagi di
  sekitar posenya terhadap jari yang sudah jadi, **dengan twist** (pangkal jempol berputar pada sumbunya, maks. 45°,
  `ky_hand_fit["thumb_twist"]`); target jarak jempol hanya pemecah seri. Sisa kesalahan di `ky_hand_fit["faults"]`
  (nol di 8 karakter). Tanpa mesh: tabel lama (75/95/70°).
- **File lama**: `ky_hand_version` tetap 3 (tidak ada Update merah); `refit_available(rig)` + `draw_fit_offer(layout,
  rig)` (tombol biasa "Fit Fist to This Hand"). Slider yang di-key dan track NLA di-mute selama Make mengukur.
- **Make = job** (`make_steps`, `jobs.Job` "Make/Update Hand Sliders"): progress di status bar, Esc di langkah mana pun
  mengembalikan rig persis (Make pertama: tanpa slider; Update: driver lama lewat `_snapshot`/`_restore`). Satu langkah
  setelah setiap evaluasi rig: langkah terpanjang 0,19 dtk (sintetis), 0,23-0,47 dtk (harness). `set_up(rig)` tetap
  sinkron untuk script/tes.
- `tests/kyoushvi/q_17_reference.py` = `hand_sliders.py` dari main @ `8618721` (membuat "file lama" di tes).

## Tes (angka nyata, 27 Nov 2026, kode `121e816` = kode `f35c16c`)
- `python tools/kyoushvi/run_all.py --tier fast --jobs 1 --only "q_17*"` (dengan harness, 04:33-04:37) → GREEN,
  `q_17_hands_blender.py` **34 cek, 0 gagal** (29 sintetis + 5 harness: 8 karakter terbuka dengan tangan terpakai,
  ujung ≤ 1 cm, tidak menembus, 0 tabrakan, jempol ≤ 1 cm). Sama lagi di gerbang (34 cek) setelah merge main.
- Gerbang integrator: lihat "Gerbang fast tier" di bawah.
- Merge dari integrator: `tools/kyoushvi/pre_merge.ps1 ky/L-hands -Merge` tidak bisa lulus selama ruff/s1_20 C3 merah
  di main; seperti malam sebelumnya, fast-forward manual dengan angka gerbang di atas (keputusan integrator).

### Gerbang fast tier
`python tools/kyoushvi/run_all.py --tier fast --jobs 1` (harness + lint) pada `96c8fe8` (= lane + main `a439427`),
27 Nov 2026 04:54-06:04: **117 passed, 2 failed, 0 timeout, 0 error, 8 skipped** (4208 s); expected red 61 cek di 10
temuan (sudah terdaftar). Angka lane: `q_17_hands_blender.py` **34 cek** (termasuk 8 karakter harness),
`f2_10_hand_sliders_blender.py` **30**, `p0_invariants_blender.py` 1112 (+33 expected red yang sudah ada),
`s1_05_rig_settings` 61, `s1_95_guards` 93, `s1_95_preview_clear` 26, `s1_30_walk_idle` 48, `s1_50_copy_bulk` 31,
`r5_copy_motion` 43 (dengan harness, hijau), `r2_ux` 162, `s1_02_keyops_blender` 49, `s1_03_jobs` 24 + 35,
`test_p0_metrics` 35 (+20 expected red ENG-01), `p0_09` 7.
Invariants tangan saja (`p0_invariants_blender.py -- --features hands --no-outcomes --no-scenarios`, 24/30/60 fps,
lewat `_blender_boot.py`, origin = worktree ini) → **88 passed, 0 failed**.

Dua merah, **keduanya bukan dari lane ini** (aturan gerbang PLAN-FASE2-FINISH.md bagian 8: tidak ada merah baru):
- `ruff` 2 temuan di file main: `setup_wizard/kyoushvi/rig_settings.py:195` E501 dan `sway_spring.py:1160` S112.
  Merah yang sama di checkout main `a439427` (`uv tool run --offline ruff check ...`, 27 Nov ±05:00). Lane ini tidak
  menyentuh kedua file. Pemilik: integrator / lane spring (R8b).
- `s1_20_spring_one_pass` C3 Changli, kolider 1,42 dtk vs 60 % dari 2,13 dtk: flake beban yang sudah tercatat di
  HANDOFF-ANTIGRAVITY.md ("Known reds and flakes", pemilik L-spring2). Lane ini tidak menyentuh spring.
Run pertama pada `44693e5` (sebelum main `a439427`) dihentikan setelah 35 tes: main maju saat itu; `p0_12_status`
merah di sana (B-31/B-32, hitungan 70/71) hilang setelah merge main.

Setelah merge main `005a8f3` (L-dance, `701e803`), run terfokus 06:07-06:16 (`--only` q_17*, f2_10*, s1_05*,
s1_95*, s1_30*, r2_ux*, r5_copy*, p0_12*, q_02*, ruff): **10 passed, 1 failed** (539 s); q_17 34, f2_10 30, s1_05 61,
s1_95_guards 93, s1_95_preview_clear 26, s1_30 48, r2_ux 162, r5_copy_motion 43, q_02_dance 51, p0_12 10; merah hanya
ruff (2 temuan main yang sama). L-dance mengubah `bounce.py`, `animate_sections.py`, `results.py`, tidak ada yang
menyentuh tangan.

## Metrik
`tools/kyoushvi/qa/q_17_hands.py` (versi `9b2b3ef`), Fist 1. Sebelum = `kyoushvi/main` @ `5e088bf` (hand_sliders sebelum
Q-17, alat yang sama, diukur 27 Nov ±02:30, `specs/Q-17.md` bagian 4). Sesudah = run `q_17*` di atas (27 Nov 04:33,
kode `121e816`). Bantalan = jarak terjauh bantalan ujung jari ke telapak (kedua tangan); menembus/tabrakan = pasangan
segitiga, kedua tangan dijumlah; jempol/sudut = kiri/kanan.

| Karakter | Bantalan maks (cm) | Menembus | Tabrakan | Jempol ke telunjuk+tengah (cm) | Sudut bantalan jempol (°) | Make (dtk) | Langkah job / terpanjang |
|---|---|---|---|---|---|---|---|
| Changli | 0,08 → 0,24 | 274 → 0 | 78 → **0** | 0,00 → 0,60 | 81 → 160 | 1,7 → 14,0 | 994 / 0,24 dtk |
| Jinhsi | 0,15 → 0,79 | 352 → 0 | 192 → **0** | 0,01 → 0,59 / 0,66 | 78 → 70 / 76 | 1,6 → 13,4 | 980 / 0,26 dtk |
| Carlotta | 0,07 → 0,13 | 186 → 0 | 276 → **0** | 0,00 → 0,31 | 151 → 46 | 4,5 → 14,4 | 1000 / 0,24 dtk |
| Yvonne | 0,47 → 0,59 | 32 → 0 | 342 → **0** | 0,03 → 0,37 | 108 → 31 | 2,3 → 12,6 | 683 / 0,23 dtk |
| Nanally | 0,43 → 0,33 | 60 → 0 | 361 → **0** | 0,01 → 0,25 / 0,49 | 128 → 57 / 52 | 3,0 → 24,7 | 996 / 0,37 dtk |
| Mint | **2,02** → 0,77 | 0 → 0 | 300 → **0** | 0,00 → 0,02 / 0,07 | 114-68 → 22 / 102 | 9,2 → 21,1 | 856 / 0,28 dtk |
| Elyms | 0,03 → 0,51 | 345 → 0 | 507 → **0** | 0,01 → 0,08 / 0,02 | 72 → 40 / 46 | 3,7 → 19,9 | 718 / 0,32 dtk |
| Laevatain | 0,77 → 0,42 | 0 → 0 | 170 → **0** | 0,01 → 0,18 / 0,17 | 140 → 30 | 3,1 → 15,6 | 688 / 0,47 dtk |

Per tangan (16), sebelum → sesudah: ujung ≤ 1 cm 14 → **16**; ruas ujung tidak menembus 4 → **16**; 0 tabrakan 0 →
**16**; jempol ≤ 1 cm dari telunjuk + tengah 16 → **16** (sebelum: 0,00-0,03 cm = jempol **di dalam** telunjuk, terhitung
tabrakan). **Karakter yang lolos ROADMAP di kedua tangan: 0 → 8 dari 8** (tahap 1 lane 26 Nov: 5 dari 8). Sudut
bantalan jempol ≤ 60° di 11 dari 16 tangan (main 0 dari 16). Relax Hands di 8 karakter: Fist 0,25, 0 tabrakan di 15
dari 16 tangan (Elyms kiri telunjuk × tengah 14; tangan itu sudah bersilangan 28 pasangan seperti dimodelkan).
Rig sintetis (`q_17_hands_blender.py`, median 3 run): Make 1,65 dtk (main) → 8,32 dtk; 666 langkah job, terpanjang
0,19 dtk. Rapat jari di Fist dari settling (`ky_hand_fit["converge"][side]["fan"]`, radian, + = ke kelingking): Mint
kiri/kanan telunjuk −0,044; Elyms kiri telunjuk −0,044, tengah +0,087, manis +0,044, kelingking +0,044.

Contact sheet baru (kode `121e816`, render Workbench tangan kiri, GPU lock 27 Nov 04:37):
`E:/Keshii/Dev/test-runs/review/q17-hands/q17_<karakter>.jpg` (8 file; kolom: seperti dimodelkan, Relax, Fist 1,
menunjuk, Spread 1; baris: sisi telapak, sisi jempol). Tidak masuk repo.

### Dicoba malam ini lalu dibuang (diukur, Changli + Mint, alat yang sama)
Jempol Changli menghadap menjauh dari telunjuk (160°: bantalan paling dekat ke jari manis 0,48 cm dan tengah 0,60 cm,
telunjuk 1,44 cm). Tiga percobaan pada penyelesaian jempol, semuanya dibuang:
1. Grid lebar 567 pose (15°: tekuk −30..90, ayun −60..60, twist −45..45) bila sudut > 90°, biaya sama: tidak ada pose
   yang lebih murah, sudut tetap 160°, Make Changli 14 → 25 dtk.
2. Sama, ditambah biaya 0,05 m/radian untuk sudut > 90°: sudut 160 → 78°, tetapi ujung jari 0,24 → **1,14 cm**
   (pangkal jempol ikut bergeser; ROADMAP merah) dan jempol 0,70 cm.
3. Sama, ditambah jangkauan dijaga keras (60 m/m): tidak ada pose yang lolos, sudut tetap 160°.
Kesimpulan: di Changli sudut lebih baik hanya bisa dengan tekukan ruas 2-3 jempol yang ikut dicari (sekarang tetap
tabel 45/55°). Tidak dibangun (sudut tidak punya batas lulus, pertanyaan 7).

## Belum / terbuka
- **Sudut bantalan jempol** tanpa batas lulus: Changli 160° (kedua tangan), Mint kanan 102°, Jinhsi 70-76°. Jempol
  tetap ≤ 1 cm dari jari dan tidak menembus apa pun. Lihat "Dicoba malam ini".
- **Relax Elyms kiri**: telunjuk × tengah 14 pasangan (rapat dari settling hanya ±¼ di Fist 0,25).
- **Make lebih lama**: 12,6-24,7 dtk per karakter harness (main 1,6-9,2), sebagai job dengan progress dan Esc, langkah
  ≤ 0,47 dtk. Sebagian besar waktunya penyelesaian jempol (±190 percobaan per tangan, tiap percobaan mengevaluasi rig).
- Job Make belum dicoba di Blender berjendela dengan Esc sungguhan (tes menutup generator seperti Esc).
- Esc saat Update di file lama yang slidernya masih di objek rig (sebelum 18 Nov 2026): slider sudah dipindah ke bone
  tangan, driver lama dikembalikan dengan path lama, jadi tangan tidak bergerak sampai Update dijalankan sampai
  selesai (Update merah tetap tampil). Kasus jarang; belum dites.
- Wiring C1 (Walk/Idle) dan C2 (tombol Fit untuk file lama) perlu baris di file lane lain: bagian Wiring.
- `hand_sliders.py` bersih dari E501 (baris ≤ 120): entri `"setup_wizard/kyoushvi/hand_sliders.py" = ["E501"]` di
  `pyproject.toml` bisa dihapus (bukan file lane ini; integrator).
- Nanally: grup telapak (`DEF-hand`) ikut manset lengan baju, jadi "telapak" di alat ukur dan pencocokan termasuk
  manset itu.
- Fluorite (`10.blend` Kyoushvi) tidak diukur: path tidak tercatat.

## Jawaban pertanyaan 1-6 (Kyoushvi tidur; agen memakai opsi yang direkomendasikan, 27 Nov 2026)
Juga di `specs/Q-17.md` bagian 7. Kyoushvi boleh membalik salah satunya; tiap asumsi disebut di mana diubah.
1. Make langsung membuat tangan rileks? **Tidak.** Make tidak mengubah layar (0 = seperti dimodelkan); rileks lewat
   Relax Hands, nanti Walk/Idle (C1). Diubah di `make_steps` bila Kyoushvi ingin sebaliknya.
2. File lama ditawari fit? **Ya**, tombol biasa "Fit Fist to This Hand" (bukan merah), baris C2.
3. Jempol ikut "setiap ujung jari ≤ 1 cm dari telapak"? **Tidak**: jempol punya target sendiri, bantalan ≤ 1 cm dari
   telunjuk + tengah yang mengepal dan 0 tabrakan. Dicek alat ukur (`verdict`) dan cek harness ke-5 di tes.
4. Siapa mengubah `walk_policy` supaya Walk boleh menulis key tangan? **Integrator (atau lane Walk)** saat memasang
   C1; lane ini tidak menyentuh `invariants.py`.
5. "Menempel" = 2 mm dari telapak, tidak menembus, cocok dengan mata? **Ya**; penyelesaian boleh membiarkan ujung
   sampai 0,8 cm (batas ROADMAP 1 cm). Contact sheet baru untuk dicek mata (lihat Metrik).
6. Jari tebal: 0 tabrakan atau 0,3 apa adanya? **0 tabrakan**: rapat per tangan (langkah 0,1), lalu per jari di Fist
   (settling). "Spread − 0,3 × Fist" apa adanya hanya di jari yang tidak bertabrakan.
7. (baru, 27 Nov) Sudut bantalan jempol perlu batas lulus (mis. ≤ 60°)? **Dilaporkan saja** sampai Kyoushvi melihat
   contact sheet; Changli butuh tekukan ruas jempol yang dicari (lihat "Dicoba malam ini").

## Baris STATUS.md yang disiapkan (integrator menulisnya di commit merge, bukan sekarang)
Baris baru setelah Q-16 (status `built` hanya bila integrator me-merge dengan gerbang hijau):

`| Q-17 | Tangan rileks, kepalan nyata: Relax Hands = Fist 0,25 dengan kelingking paling menekuk dan telunjuk paling sedikit; Spread berkurang 0,3 × (Fist + jari); dengan mesh tangan, kepalan tiap jari dicocokkan ke telapak saat Make, lalu kepalan Fist 1 diselesaikan (jari yang bertabrakan diputar ke samping, jempol dicari lagi dengan twist pada sumbunya); jempol tidak masuk ke jari yang mengepal; file lama tetap sampai Make lagi; Make sebagai job (progress, Esc mengembalikan rig persis); API tangan rileks untuk Walk/Idle | \`built\` | Baru <tanggal merge> (\`specs/Q-17.md\`, lane L-hands; \`q_17_hands_blender.py\` 34 cek termasuk 8 karakter harness, f2_10 30 cek, invariants hands 88 di 24/30/60 fps; fast tier 117/119, dua merah dari main): 8 karakter harness, Fist 1, per tangan (16): ujung jari ≤ 1 cm 14 → 16; ruas ujung tidak menembus telapak 4 → 16; 0 tabrakan jari (jempol ikut) 0 → 16; karakter yang lolos ROADMAP di kedua tangan 0 → 8 dari 8; jempol 0,02-0,66 cm dari telunjuk + tengah (dulu di dalam telunjuk); sudut bantalan jempol ≤ 60° di 11 dari 16 tangan (main 0). **Belum:** sudut jempol Changli 160° / Mint kanan 102° (tanpa batas lulus), Relax Elyms kiri 14 pasangan, Make 12,6-24,7 dtk (main 1,6-9,2; job, langkah ≤ 0,47 dtk), wiring Walk/Idle dan tombol Fit file lama | – |`

## Wiring untuk file lane lain (perlu OK pemilik file)
- **C2 `animate_sections.draw_hands`** (main @ `005a8f3` baris 1021-1022), setelah tombol Update:
  ```python
      if hand_sliders.needs_update(rig):   # made by an older version: the pinky and thumb could bend wrong
          main_button(layout, "kyoushvi.hands_set_up", "Hand Sliders", ICONS["hands"], changed=True)
      hand_sliders.draw_fit_offer(layout, rig)   # Q-17: sliders made before the fist was fitted to the hand
  ```
- **C1 Walk** (`walk_generator.make_walk`, main :1404): di dalam `keyops.Writer(rig, FEATURE)` milik walk,
  `hand_sliders.queue_relaxed(rig, writer, [start, end])`. Butuh `walk_policy` (`qa/invariants.py` :809) mengizinkan
  `kyh_*` (pertanyaan 4), kalau tidak `walk@N make: slider keys unchanged` merah. s1_30 A2/A3 melarang key slider di
  action rig: perlu keputusan.
- **C1 Idle** (`anti_stiff.make_idle`, main :445): setelah `_layer_action` (:352), `hand_sliders.write_relaxed(rig,
  bag, [start, end])` pada channelbag lapisan "Animate Idle" (`idle_policy` :818 memiliki kanal lapisan Animate:
  lolos).

## Coba sendiri (bahan UNTUK-KYOUSHVI.md setelah merge, maks 6 baris)
1. Karakter mana saja (mis. Changli) → tab **Animate** → **Hands** → **Make Hand Sliders**: status bar menunjukkan
   progress (±13-25 dtk). Tekan **Esc** di tengah: tidak ada yang berubah. Klik lagi sampai selesai.
2. **Relax Hands**: tangan rileks, kelingking paling menekuk, telunjuk paling lurus.
3. Slider **Fist** kiri/kanan = 1: ujung jari menempel di telapak (tidak masuk), jari tidak saling tembus, jempol di
   luar jari (lihat apakah arah jempol Changli bisa diterima).
4. Fist 1 + **Index** −1: menunjuk. **Spread** 1: jari merenggang; saat Fist naik, jari merapat.
5. Contact sheet tangan kiri 8 karakter: `E:/Keshii/Dev/test-runs/review/q17-hands/` (kepal / rileks / menunjuk).

## Gate merge integrator (27 Nov 2026)
- Merge `kyoushvi/main` `3ef6410` (L-vmd Q-27, L-review-rest) ke lane: `3ec6537`, tanpa konflik (tidak ada file yang
  diubah kedua sisi). `expected_red.json` = versi main (lane tidak mengubahnya; tidak ada baris yang jadi hijau).
- Wiring UI: `49574d2` C2, `animate_sections.draw_hands` memanggil `hand_sliders.draw_fit_offer(layout, rig)` setelah
  tombol Update merah; cek baru di `q_17_hands_blender.py` menggambar seluruh section Hands lewat layout pencatat
  (tombol Fit tepat sekali, tidak ada tombol Update): 30 cek sintetis, 35 dengan harness. Tidak perlu hook di
  `animate_ui.py` atau `kyoushvi/__init__.py` (operator sudah didaftarkan lane).
- **C1 tidak dipasang (keputusan integrator, Kyoushvi tidur):** Walk butuh `walk_policy` (`qa/invariants.py`) dan
  s1_30 A2/A3 mengizinkan key `kyh_*` di action rig, yaitu melonggarkan cek keamanan data, dan itu tidak boleh tanpa
  keputusan Kyoushvi. Idle (`anti_stiff.make_idle` → `write_relaxed`) mengubah hasil Idle di file lane lain, dan
  jawaban 1 di atas menyimpan rileks hanya di Relax Hands; jadi juga belum. API `queue_relaxed`/`write_relaxed` siap.
- Dokumen: `022fd9d` (baris STATUS.md Q-17 `built`, `Jumlah:` 74 -> 75 baris, `built` 59 -> 60, baris Riwayat;
  baris tes Q-17 di CLAUDE.md; bagian Q-17 di UNTUK-KYOUSHVI.md Fase 2, Coba 1-5; entri E501 `hand_sliders.py`
  dihapus dari `pyproject.toml`), `6fed22d` (scorecard `accepted` 2 dari 73). `p0_12_status_test` dan
  `p0_09_expected_red_test` 17 OK.
- Gate di HEAD `6fed22d` (fast tier dengan harness, `--jobs 1`, `--require-lint`, opsi sama di kedua panggilan):
  - render, di bawah GPU lock (diambil 08:36, dilepas 10:05): **11/11 lulus** (`q23_line_weight` 19, `f1_2` 40,
    `f1_3_shorts_ready` 42, `f1_3_shot_extras` 22, `f3_4` 25, `p0_journey` 19, `q27_vmd_import` 58 dengan harness,
    `q_20_look` 35, `q_25_alpha` 30, `s1_80_song_sound` 50, `s1_90` 48). `q23_line_weight` butuh 4748 dtk (Blender
    baru membaca file uji setelah 1:18 jam; laptop dipakai Blender lain), jadi lock dipegang 89 menit; sejak 09:57
    mtime lock disegarkan tiap 2 menit sampai dilepas, supaya agen lain tidak menganggapnya basi.
  - 112 item lain termasuk ruff (10:05-11:02, 3403 dtk): **110 lulus, 2 merah**, 60 cek expected red dalam 9 temuan
    (sama dengan main), 0 XPASS, 3 baris SKIP (`f0_1` 1, `q_01` Changli 2). `q_17_hands` **35/35** dengan harness
    (204 dtk), `f2_10` 30, `p0_invariants` 1112 (+33 expected red), `r2_ux` 162, `s1_95_guards` 93,
    `s1_95_preview_clear` 26, `s1_30` 48, `s1_05` 61, `s1_50` 31, `r5_copy_motion` 43, `q16_face_semantic` 194,
    `q_01` 144, `q_02_dance` 51, `q_05_retarget` 44 (MOTION-15 XFAIL), `q_06_thin` 131 (PERF-12 XFAIL),
    `s1_02_keyops` 49/49, `s1_60_ragdoll_clear` 86/86.
  - Merah 1: ruff, 2 temuan sama persis dengan main `3ef6410` (`rig_settings.py:195` E501, `sway_spring.py:1160`
    S112; dicek dengan `uv tool run --offline ruff check` di kedua checkout). Lane tidak mengubah kedua file.
  - Merah 2: `s1_20` C3 (flake beban yang sudah tercatat, pemilik L-spring2): gate 1,20 dtk vs 60 % dari 1,92 dtk.
    Jalan ulang sendiri: 1,25 / 1,98 dtk merah (Blender lain masih jalan); main `3ef6410`, perintah sama, segera
    sesudahnya: 0,97 / 1,75 dtk hijau; lane lagi: 1,13 / 2,06 dtk **hijau** (26 cek, C1 XFAIL PERF-01). Lane tidak
    menyentuh spring; bukan merah baru.
  - Tidak ada merah baru dibanding main. `pre_merge.ps1 -Merge` tidak dipakai (gate-nya merah karena ruff, juga merah
    di main), jadi `kyoushvi/main` di-fast-forward ke `6fed22d` dengan `git merge --ff-only ky/L-hands`.
- Log: `E:/Keshii/Dev/wt/_logs/L-hands-merge-gate/` (`gate.sh`, `run_A.log`, `run_B.log`, ringkasan JSON, log per tes
  dan ketiga jalan ulang `s1_20`).

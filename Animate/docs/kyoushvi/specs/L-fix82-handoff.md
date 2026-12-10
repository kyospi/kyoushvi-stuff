# Handoff lane L-fix82 (merged review #1-#4 + tugas #0) — 26 Nov 2026

Branch `ky/L-fix82` dari `kyoushvi/main` 8618721 (setelah Langkah 0), worktree `E:/Keshii/Dev/wt/L-fix82`.
Tidak di-push. Bukti: `E:/Keshii/Dev/wt/_brief/checks-26nov/merged-review.md` (defect #1-#4), rencana
`E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 4 (L-fix82) dan bagian 8 (tugas #0, aturan gerbang merge).
Worktree dibuat bersih dari main, jadi tidak ada snapshot `wip:` (tidak ada file kotor untuk diselamatkan).

## Selesai

### Tugas #0 (paling dulu)
- **(a) `r5_copy_motion` rambut Yvonne 0 key** (commit 9c2274d `test(copy)`). Bukan bug kode: tesnya basi.
  Probe Changli → Yvonne di kode main: Copy Motion memang mem-bake ulang rambut Yvonne. Lapisan
  `"Animate Spring"` menutup frame 1-24, ke-13 ujung untaian punya key lapisan (32-104 per ujung), dan lapisan
  memutar rambut sampai 11,7° dibanding rambut tanpa lapisan. Cek lama membaca action milik rig dan buku kunci
  `keyops`, tempat spring tinggal sebelum Q-12 (f75ae47, merge 63c83f2). Edit tes Q-06 8ae4620 dibuat sebelum
  merge itu, dan tidak ada run harness yang menangkapnya. Cek sekarang membaca lapisan (HAIR 1-24, setiap ujung
  ber-key dari frame 1 sampai 24), plus dua cek baru: action Yvonne sendiri tidak dapat key rambut, dan lapisan
  benar-benar menggerakkan rambut (≥ 1°, terukur 11,7°).
- **(b) `s1_20` C1 terdaftar expected red** (commit fba6a87 `test(spring)`). `s1_20` kini memakai
  `expected_red.Gate`. Entri PERF-01 untuk L-spring2, angka nyata: 42,1 ms/frame saat merge L-spring; hari ini
  49,4 dan 59,7 ms/frame (headless, kode main 8618721, 2 Blender lain jalan; putaran utama 39,2 / 47,1 dtk,
  collider 1,37 / 1,82 dtk) dan 58,1 ms/frame di fast tier. Batas tetap 30 ms/frame.
- **(c) `s1_02` K1c/K1e waktu**: lihat "Masalah terbuka" (catatan saja, sesuai rencana).

### Defect merged review
- **#1 + #2 viewport compositor** (commit 79cf8f5 `fix(look)`). Fast preview kini menyimpan nilai compositor
  tiap 3D view di screen-nya (ID property `ky_view_compositor`, ikut tersimpan di file) dan Full look
  mengembalikannya, kecuali user mengubah view itu di tengah jalan. View Disabled yang tidak dimatikan Fast
  preview hanya diubah ke Camera (Q-24) saat compositor game baru muncul (setup, append) atau saat Animate pertama
  kali bertemu screen itu (file dari sebelum catatan ini). Membuka file tidak lagi mengubah Disabled milik user.
- **#3 Look at per karakter** (commit a773151 `fix(face)`). Target Look at kini pointer di tiap rig
  (`Object.ky_eyes_target`), digambar dari rig di kotak Eyes, dibaca `settings()` dan Make Eyes
  (`face_semantic.eyes_target`). `scene.ky_eyes_target` tetap untuk file lama: rig yang record Eyes-nya dibuat
  dengan pilihan scene itu tetap membacanya, dan langkah migrasi `eyes target` memberikan pilihan itu ke rig itu
  saja.
- **#4 rollback Skirt Follows Legs** (commit 91171e8 `fix(skirt)`). RuntimeError diteruskan ke
  `@character.transaction` (properti kembali, satu baris ERROR di Activity, tanpa langkah undo). ValueError
  (tidak ada karakter, rig dari file lain) tetap peringatan biasa. `ky_skirt_follow` baru ditulis setelah helper
  selesai dibangun dan diset. Karena transaksi tidak memegang edit bone, `apply()` sendiri mencabut helper yang
  dibuat di run itu dan mengembalikan rantai ke parent lamanya bila gagal (juga bila gagal di dalam Edit Mode).
  Setiap bone helper menyimpan parent lama rantainya sejak dibuat (`ky_follow_parent` di bone), jadi helper tanpa
  record tetap dapat parent yang benar (bukan "").

## Tes (angka nyata)
| Tes | Sebelum (kode main, tes baru) | Sesudah |
|---|---|---|
| `r5_copy_motion_blender.py` (harness) | 40/41 (cek rambut Yvonne merah) | 43/43 |
| `s1_20_spring_one_pass_blender.py` sintetis | 24 PASS | 24 PASS (Gate) |
| `s1_20` harness C1 | FAIL 49,4 / 59,7 ms/frame | XFAIL [PERF-01] 58,1 ms/frame |
| `q24_look_blender.py` | 41 cek; cek baru di kode lama: 6 merah (C13 ×2, C14 ×2, O2, O3) | 50 PASS |
| `q16_face_semantic_blender.py` (R16_SKIP_HARNESS=1) | cek baru di kode lama: 2 merah (A menampilkan LookB dan Update menyala; mata A 53,5° dari LookA) | 161 PASS |
| `r7_skirt_follow_blender.py` | 12 cek; cek baru di kode lama: 5 merah (R7-16: parent "" untuk rok depan) | 18 PASS |
| `p0_09_expected_red_test.py` | 7 OK | 7 OK |
| fast tier + harness (`run_all.py --tier fast --jobs 1`) | main: 3 merah (r5, s1_20 C1, s1_02) | 103/104, merah hanya s1_60 (B-30 flake) |

Fast tier dengan harness di `ky/L-fix82` @ 91171e8 (`python tools/kyoushvi/run_all.py --tier fast --jobs 1`,
18:12-19:09 WIB, 2-3 Blender lane lain jalan bersamaan): **104 item, 103 passed, 1 failed, 0 timed out, 0 errors,
7 skipped** (3398 dtk); ruff: no findings. Expected red 60 cek dalam 9 temuan (ENG-01 ×20, MOTION-04 ×6,
PERF-01 ×1 baru dari lane ini, PERF-12 ×2, PRODUCT-04 ×1, RELIABILITY-08 ×24, SECONDARY-01 ×2, SECONDARY-04 ×3,
SECONDARY-12 ×1). Satu-satunya merah: `s1_60_ragdoll_clear_blender.py` `C limp@60` (152,8 vs 136,7 cm) = flake
**B-30** yang sudah tercatat (lihat Masalah terbuka). Dibanding tiga merah main pada aturan gerbang: (a) r5 kini
hijau (43 cek), (b) s1_20 C1 kini XFAIL [PERF-01] (58,1 ms/frame), (c) s1_02 hijau di run ini (K1c 0,884 dtk,
K1e 0,902 dtk). Suite lane: q24_look 50, q16_face_semantic (dengan harness) 192, r7_skirt_follow 18,
r5_copy_motion 43, s1_20 26 + 1 expected red, q16 unit 13, p0_invariants 1112 cek + 33 expected red.

Cek baru:
- q24 C13: tanpa compositor game, Always / Camera → Fast preview (Disabled) → Full look kembali ke nilai awal.
  C14: dengan compositor game, Always / Camera / Disabled sama. C15: view yang diubah user selama Fast preview
  tetap pilihan user. O1: file dari sebelum catatan (Disabled, compositor game) dapat Camera sekali saat dibuka
  (seperti Q-24). O2: Disabled milik user tetap Disabled setelah simpan + buka. O3: file disimpan dalam Fast
  preview, setelah dibuka Full look mengembalikan Always.
- q16: dua karakter dengan Look at Object, pilihan lewat property yang digambar panel: pilihan B tidak mengubah
  A (LookA) dan tidak menyalakan Update Eyes; Make Eyes lagi di A tetap melihat LookA (galat 0,0°, batas 3°);
  langkah migrasi memberi pilihan scene lama hanya ke rig yang dibuat dengannya.
- r7 R7-13..18 di salinan rig kedua dengan `_set_shares` yang sengaja gagal: berhenti dengan error dan tetap off,
  tidak ada helper tersisa dan setiap rantai di parent lamanya, baris merah di Activity, klik berikutnya
  mengingat pinggul, helper tanpa record dapat pinggul kembali, off lagi = rok lama persis (0,01 mm / 0,01°).
- `q24_viewport_windowed.py` V2 kini juga menghapus catatan screen untuk meniru file dari sebelum Q-24.
  Dijalankan sekali dengan GPU lock (Changli, 19:13 WIB): 8 PASS, 0 FAIL; viewport vs F12 mean ΔE00 4,19 → 0,98
  (batas < 2), Fast preview mematikan compositor lagi (V4).

## Baris STATUS.md (disiapkan; integrator yang menulis)
- **Q-24** (kolom bukti, tambahkan): "26 Nov 2026 (L-fix82, merged review #1/#2): Fast preview menyimpan
  compositor tiap view di screen dan Full look mengembalikannya (Always/Camera/Disabled, dengan dan tanpa
  compositor game); membuka file tidak lagi mengubah Disabled milik user; Camera otomatis hanya saat compositor
  game baru muncul atau screen pertama kali ditemui. `q24_look` 50 cek." Status tetap `built`.
- **Q-16** (kolom bukti, tambahkan): "26 Nov 2026 (L-fix82, merged review #3): Look at Object per karakter
  (`Object.ky_eyes_target`, migrasi `eyes target`); pilihan karakter lain tidak menyalakan Update Eyes dan tidak
  memindahkan mata. `q16` +3 cek." Status tetap.
- **R7** (kolom bukti, ganti "12 cek"): "`r7_skirt_follow` 18 cek; 26 Nov 2026 (L-fix82, merged review #4): error
  di tengah setup mengembalikan rig (helper dicabut, rantai ke parent lama, satu baris ERROR), helper menyimpan
  parent lamanya sendiri." Status tetap `built`.
- **R5** (kolom bukti, tambahkan): "26 Nov 2026: cek harness rambut Yvonne membaca lapisan spring (Q-12); kode
  tidak berubah, `r5_copy_motion` 43/43 dengan harness."
- **S1-20** (kolom bukti, tambahkan): "C1 Changli expected red [PERF-01] untuk L-spring2: 42,1 → 49,4-59,7
  ms/frame (beban 2 Blender lain), batas 30."

## Wiring UI (satu baris, untuk integrator)
- Kotak Eyes (`face_semantic.draw_eyes`, dipanggil `animate_sections.py:926`): field Look at kini
  `rig.ky_eyes_target` (dulu `scene.ky_eyes_target`). Tidak ada file UI lain yang diubah.

## Yang perlu dicoba Kyoushvi
1. Buka file karakter (WuWa/NTE dengan compositor game) → set salah satu 3D view ke viewport compositor
   **Always** → klik **Fast preview** → klik **Full look**: view itu harus kembali **Always** (dulu jadi Camera).
2. Set view ke **Disabled** → simpan → buka lagi: tetap **Disabled** (dulu jadi Camera).
3. Dua karakter di scene: Eyes → Look at **Object** → karakter A pilih objek X → Make Eyes → pindah ke karakter B,
   pilih objek Y → kembali ke A: tombol tetap **Make Eyes** (tidak merah "Update Eyes") dan A tetap melihat X.
4. Elyms: Hair & cloth → **Skirt Follows Legs** nyala/mati seperti biasa (perilaku normal tidak berubah).

## Masalah terbuka
- **s1_02 K1c/K1e (waktu, tugas #0c)**: bukan bug, beban CPU. Run sendiri (satu Blender milik lane ini, tetapi 3
Blender lane lain jalan; Blender benar-benar sendirian tidak bisa didapat malam ini): run 1 K1c 1,100 dtk FAIL,
K1e 1,251 dtk FAIL; run 2 K1c 1,165 dtk FAIL, K1e 0,959 dtk PASS; di fast tier 18:12-19:09 K1c 0,884 dtk dan K1e
0,902 dtk PASS (batas 1 dtk, K1a tulis 0,97 dtk di dua run sendiri). Sisa ruang hanya ±10 %, jadi beban Blender
lain cukup untuk merah. Tes dan batas tidak diubah. Saran: ukur ulang saat laptop sepi; bila tetap di atas 1 dtk,
itu pekerjaan PERF untuk lane lain.
- **s1_20 C3 (collider ≤ 60 % dari bake per bagian) flaky karena beban**: merah di dua run sendiri (1,37 vs 2,22
dtk = 62 %; 1,82 vs 2,60 dtk = 70 %), hijau di fast tier (1,52 vs 2,77 dtk = 55 %). Tidak ada di daftar tiga merah
supervisor. Sengaja **tidak** didaftarkan di `expected_red.json`: di laptop sepi ia bisa lulus, dan entri yang lulus
menjadi XPASS (merah). Pemilik wajar: L-spring2 (PERF-11, collider v2 Q-11 lebih berat).
- **s1_60 `C limp@30/60` = B-30 (flake ragdoll, Terbuka; ragdoll `cut` oleh Kyoushvi)**: merah di fast tier
  (@60: 152,8 vs 136,7 cm); jalankan ulang sendiri dua kali: run 1 hijau semua (139,9 / 135,9 cm), run 2 merah di
  @30 (153,5 cm, pinggul 5,6 cm). Kode ragdoll tidak disentuh lane ini; angka sama dengan catatan B-30 dari 82ada9b.
  Integrator: ini merah lama yang flaky, bukan merah baru dari L-fix82.
- `q24_light_harness_blender.py` (render Nanally, GPU lock) dan contact sheet q16 tidak dijalankan di lane ini (kode
  cahaya/wajah yang diukurnya tidak berubah).
- Kunci view memakai urutan area/space di screen: bila user menggabung area selama Fast preview, nilai bisa
  kembali ke view yang salah. Dibatasi: nilai hanya dikembalikan ke view yang masih Disabled.

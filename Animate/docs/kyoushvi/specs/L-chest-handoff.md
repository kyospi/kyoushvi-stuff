# Handoff lane L-chest (Q-13 dada aman dan bervariasi) — 27 Nov 2026

Branch `ky/L-chest` (worktree `E:/Keshii/Dev/wt/L-chest`), dibuat dari `kyoushvi/main` @ `b6a5f25` (setelah L-spring2
di-merge). Tidak ada push. Spec: `docs/kyoushvi/specs/Q-13.md`. Q-14 `cut` (PLAN-FASE2-FINISH.md bagian 8), tidak
dikerjakan.

## Selesai (dibuktikan tes)
Semua angka di bawah dari `tools/kyoushvi/qa/q_13_chest_measure.py` (skinning linear sendiri: kontrol dada seperti
di-key vs di rest, bobot dibagi jumlah bobot bone deform; tidak memakai model `chest_bounce`). Sebelum =
`kyoushvi/main` @ `b6a5f25`, sesudah = lane ini. Walk Female Happy 3 dtk, Chest Strength 3.

| Karakter | fps | Regang terburuk sebelum | sesudah | p99 sebelum / sesudah | Gerak dada (cm) sebelum / sesudah | Jeda kanan-kiri (frame) sebelum / sesudah |
|---|---|---|---|---|---|---|
| Changli (WuWa) | 60 | 381,8 % | **11,5 %** | 102,1 / 5,2 % | 4,44 / 0,26 | 0,0 / **0,70** |
| Yvonne (Endfield) | 60 | 136,3 % | **11,5 %** | 46,5 / 4,4 % | 4,75 / 0,55 | 0,0 / **0,70** |
| Nanally (NTE) | 24 | 361,6 % | **11,5 %** | 61,7 / 4,6 % | 4,31 / 0,35 | 0,0 / **0,80** |
| Laevatain (PMX) | 60 | 568,7 % | **9,6 %** | 81,4 / 2,3 % | 5,26 / 0,21 | 0,0 / **0,70** |
| Sintetis (mesh dada bergradasi) | 30 | 105,8 % | **11,3 %** | 100,6 / 10,1 % | 5,2 / 0,60 | 0,0 / **0,70** |

1. **Batas regang 12 %** (A): sintetis walk / lompatan objek rig + Make Chest / dansa Groove di 24/30/60 fps:
   11,5/11,1/10,7 %, 11,3/10,9/10,5 %, 11,3/10,8/10,4 %. 4 karakter harness di atas. Batas dihitung sekali per karakter
   dari data mesh (162 arah simetris kiri-kanan), lalu tiap key dicek di badan seperti ditekuk pada frame itu (bone
   yang memberi bobot ke tepi dada direkam saat stepping) dan tepi di antara kedua dada dicek dengan kedua key
   sekaligus. Rig tanpa mesh berbobot dada: batas lama (sintetis tanpa mesh 5,2-5,4 cm, sama seperti dulu).
2. **Softness 2-4 Hz** (B): Softness 0 / 0,5 / 1 berdering 4,29 / 3,16 / 2,00 Hz (24 fps), 3,95 / 3,00 / 2,00 (30),
   4,05 / 3,00 / 2,06 (60); kriteria ±10 %. Dulu: tidak ada kontrol, 3 Hz tetap.
3. **Detune** (C): sisi kanan 0,70 frame setelah kiri di 24/30/60 fps, dengan dan tanpa mesh (sebelum: 0,0). Kriteria
   0,5-1 frame. Diukur sebagai selisih waktu gerak (lihat Q-13.md bagian 2 catatan C).
4. **Key dada di buku kunci** (D): key dada user di frame walk kembali persis setelah Clear Walk (fingerprint sama);
   bake sebelum Q-13 ikut terhapus oleh Clear Chest; p0_invariants: `walk/idle/chest@24/30/60 clear: control keys
   back as before Make` (juga setelah reload dan re-enable) kini hijau: 15 cek, 3 entri RELIABILITY-08 dihapus dari
   `expected_red.json`.
5. **Dada sebelum rambut** (E): urutan terekam Walk, Idle, Make Chest (+ rambut dipanggang ulang), Magic, Copy Motion:
   semua `chest` lalu `hair`. Sebelum: Copy Motion `hair` dulu, Make Chest tidak memanggang ulang rambut.
6. **Tabrakan lengan di render** (F): `tools/kyoushvi/qa/q_13_chest_render.py` (EEVEE, GPU lock) merender 2 frame
   dengan geser dada terbesar per karakter, depan dan tiga perempat, sebelum dan sesudah:
   `E:/Keshii/Dev/test-runs/review/q13/{before,after}/` + `before_sheet.png` / `after_sheet.png`
   (`qa/q_13_contact_sheet.py`). 16 gambar sesudah dilihat: tidak ada lengan atau baju yang menembus dada; tangan
   yang menyentuh dada di Changli f083 adalah ayunan lengan walk itu sendiri (dada hanya bergeser 0,26 cm). Sebelum:
   kulit/baju dada Changli dan Laevatain tampak tertarik. Nanally tampil hitam (tekstur badan tidak ada di rip, B-04),
   bentuknya tetap terbaca.
7. **Biaya**: Make Chest Changli 201 frame 60 fps: main 0,85 dtk; lane 3,8 dtk pertama kali (baca mesh 70k vertex +
   batas 2 x 162 arah), 1,7 dtk sesudahnya (cache per karakter; sisanya cek pose tiap frame).

## Tes (run terakhir, di HEAD lane)
Semua di Windows, satu Blender, `--jobs 1`.
- `q_13_chest_blender.py` dengan 4 karakter harness, HEAD `dd52457`: **25 cek, 0 gagal** (A 9, B 3, C 6, D 2, E 1,
  H 4). Lewat `run_all --skip-harness` (`22f8624`): 21 cek + 1 SKIP line (H).
- `run_all --tier fast --skip-harness --jobs 1` di `22f8624`: `f2_8_chest_bounce` 44 cek, `p0_invariants` 1126 cek
  (18 expected red: MOTION-04 x6, RELIABILITY-08 x9, SECONDARY-04 x3; 0 XPASS), `q_13` 21 cek: **GREEN** (548 dtk).
- Subset dependen, run sebelumnya di `74f127e` (+ klem `22f8624` di tengah run): 25 lulus, 2 merah yang lalu
  diperbaiki dan dijalankan ulang di atas (f2_8 menonjol 4,74 > 4,56 cm → `_within`; invariants 15 XPASS → entri
  dihapus): `fix_jobs` 15, `fix_magic_ledger` 13, `nte_hair_bones` 5, `p0_13_diagnostics` 29, `p0_13_session_log` 5,
  `s1_02_keyops_test` 24, `s1_02_keyops` 49, `q_02_dance` 39 (+1 SKIP), `q_04_job` 18, `q_04_magic` 17,
  `q_04_secondary` 9 (+1 SKIP), `q_12_spring_layer` 9, `f2_9_magic` 11, `r2_ux` 162, `r5_copy_motion` 36 (+1 SKIP),
  `s1_04_character` 86, `s1_05_rig_settings` 61, `s1_21_stale_rebake` 20, `s1_31_dance` 25, `s1_40_magic_safe` 47,
  `s1_50_copy_bulk` 28 (+1 SKIP), `s1_80_song_range` 26, `s1_95_guards` 93, `s1_95_preview_clear` 26.
- `dd52457` (perf: matmul, skinning sekaligus, 11 langkah batas) diuji ulang dengan `f2_8` (44 lulus) dan `q_13` +
  harness (25/25). `p0_invariants` tidak diulang di `dd52457`: rig Hero tidak punya mesh berbobot dada, jadi jalur
  yang diubah tidak berjalan di sana.
- Lint ruff lingkup fork: hanya `rig_settings.py:195 E501`, sudah ada di main (bukan dari lane ini).
- Fast tier penuh tidak dijalankan (lean verification); gate merge integrator tetap menjalankannya.

## File yang disentuh
- Milik lane: `setup_wizard/kyoushvi/chest_bounce.py`, `tests/kyoushvi/q_13_chest_blender.py`,
  `tools/kyoushvi/qa/q_13_chest_measure.py`, `tools/kyoushvi/qa/q_13_chest_render.py`, `docs/kyoushvi/specs/Q-13.md`,
  handoff ini.
- Wiring kecil di file lain (perlu dilihat integrator):
  - `results.py`: `settings(CHEST)` mencatat `softness`; `changed()` tidak menyalakan Update untuk record dada tanpa
    `softness` (dada sebelum Q-13); `made(CHEST)` memanggil `secondary.refresh_after_motion(..., CHEST, scene range,
    True)` bila rig punya spring (rambut mengikuti dada baru).
  - `copy_motion.py` `remake_secondary_steps`: blok dada dipindah sebelum blok spring (isi tidak berubah).
  - `animate_sections.py`: `chest_bounce.draw_softness(strength, context)` di `draw_chest_toggle`; pertanyaan Clear
    Walk / Idle / Hair & cloth menambah `chest_bounce.preview_back(...)` ke jumlah key yang kembali (s1_95 B4/B5 hijau).
  - `tools/kyoushvi/qa/expected_red.json`: 3 entri RELIABILITY-08 dihapus, `why` entri tail diperbarui.
- Tes lama milik fitur ini yang diubah (D-run-1, commit `facbe29`): `f2_8_chest_bounce_blender.py` "both sides move
  alike" → detune 0,5-1 frame; cek Bake/Clear kini menuntut key user di frame 50 **kembali** (lebih ketat).

## Belum / keputusan untuk Kyoushvi
1. **12 % membuat dada bergerak kecil di karakter asli: 0,2-0,6 cm (dulu 4,3-4,8 cm).** Bobot dada di mesh turun dari
   1 ke 0 dalam beberapa cm, jadi tiap cm geser meregangkan kulit ±20 %. Strength 1 dan 3 jadi hampir sama di karakter
   asli. Bila terasa terlalu kaku: naikkan `MAX_STRETCH` di `chest_bounce.py` (0,115; mis. 0,25 memberi kira-kira dua
   kali gerak) — perlu keputusan Kyoushvi karena baris ROADMAP menulis 12 %.
2. Detune = selisih waktu 0,75 frame (bukan frekuensi ±3-5 %, alasan di Q-13.md bagian 5).
3. Clear Chest tidak memanggang ulang rambut.
4. Dansa: batas regang dicek pada pose rest (gerak badan dansa tidak di-step per frame); terukur 10,4-10,7 % sintetis.

## Catatan tes untuk CLAUDE.md / AGENTS.md (integrator)
```text
- Q-13 (dada aman dan bervariasi): `tests\kyoushvi\q_13_chest_blender.py` (rig Rigify asli + mesh dada sintetis `qa/q_13_chest_measure.build_test_chest`, 24/30/60 fps, lalu Changli/Yvonne/Nanally/Laevatain read-only; `R113_SKIP_HARNESS=1` = sintetis saja). Alat ukur `tools/kyoushvi/qa/q_13_chest_measure.py` (`--root <checkout>` = angka sebelum; skinning linear sendiri, kontrol dada di-key vs rest), render `qa/q_13_chest_render.py` (GPU lock) dan `qa/q_13_contact_sheet.py`. Logika di `chest_bounce.py`: `_mesh_model` (cache per karakter, `forget_meshes()`), `_Side` (batas per arah, `enforce_posed` dengan matriks skinning yang direkam saat stepping), `_Both` (tepi di antara kedua dada), `detuned` (kanan 0,75 frame setelah kiri, setelah batas), Softness `ky_chest_softness` (proxy rig_settings "chest", 0..1 = 4..2 Hz), key lewat keyops fitur `chest` (`displace` atas frame bake; bake lama diadopsi `_adopt`; `preview_back` untuk pertanyaan Clear). Puncak key selalu di frame utuh (handle auto-clamped): ukur jeda kiri-kanan dengan `side_lag`, bukan jarak puncak.
```

## Baris STATUS.md (untuk integrator)
```text
| Q-13 | Dada aman dan bervariasi: geser dada dibatasi supaya tepi mesh berbobot dada meregang ≤ 12 % (dihitung dari data mesh per karakter, dicek di badan yang ditekuk tiap frame), Softness per karakter 0-1 = 4-2 Hz, sisi kanan 0,75 frame setelah kiri, key dada lewat buku kunci (key dada user kembali saat Clear), dada dipanggang sebelum rambut di semua jalur (Copy Motion, Make Chest + rambut) | `built` | Baru 27 Nov 2026 (`specs/Q-13.md`, lane L-chest; `q_13_chest_blender.py` 25 cek): Strength 3 walk regang terburuk Changli 381,8 → 11,5 %, Yvonne 136,3 → 11,5 %, Nanally 361,6 → 11,5 %, Laevatain 568,7 → 9,6 %; jeda kanan-kiri 0,7-0,8 frame; Softness 2,0/3,0/4,0 Hz. Dada kini bergerak 0,2-0,6 cm di karakter asli (dulu ±4,4 cm): keputusan Kyoushvi bila terlalu kaku. Q-14 `cut` | – |
```

Riwayat (baris di bagian Riwayat STATUS.md): "27 Nov 2026: merge lane L-chest (Q-13). Baris baru Q-13 = `built`;
catatan F2.8 diperbarui (Softness, detune, key ledger; tetap `fixed, awaiting re-check`). Wiring UI: slider Softness
di baris Chest Bounce (Motion)."

## Gate merge integrator (27 Nov 2026)
- `kyoushvi/main` tidak bergerak sejak dasar lane `b6a5f25` (merge-base = ujung main), jadi tidak ada merge main ke
  lane dan tidak ada konflik. `expected_red.json` = versi lane (main tanpa 3 entri RELIABILITY-08 yang dihijaukan lane).
- Wiring UI: tidak perlu tambahan. Lane sudah memasang `chest_bounce.draw_softness` di
  `animate_sections.draw_chest_toggle` dan `chest_bounce.preview_back` di pertanyaan Clear Walk / Idle / Hair & cloth;
  properti `ky_chest_softness` didaftarkan `chest_bounce.register()` lewat `rig_settings.scene_property`.
- Dokumen: `6e4922e` (STATUS.md baris Q-13, catatan F2.8, jumlah 76 baris / 61 `built`, scorecard 2 dari 74, baris
  Riwayat; CLAUDE.md baris Q-13 setelah Q-06 dan catatan Softness di baris F2.8; UNTUK-KYOUSHVI.md Fase 2 bagian
  L-chest, Coba 1-6). AGENTS.md tidak diubah (catatan tes per modul ada di CLAUDE.md).
- Gate di HEAD `6e4922e` (fast tier dengan harness, `--jobs 1`, `--require-lint`, opsi sama di kedua panggilan):
  - render, di bawah GPU lock (diambil 14:28, dilepas 14:40): **11/11 lulus** dalam 707 dtk (`q27_vmd_import` 58,
    `q_20_look` 35, `q_25_alpha` 30, `s1_80_song_sound` 50, `s1_90` 48, dan seterusnya).
  - 113 item lain termasuk ruff (14:40-17:09): **111 lulus, 2 merah**, 41 cek expected red dalam 6 temuan (ENG-01 x20,
    MOTION-04 x6, MOTION-15 x1, PERF-12 x2, RELIABILITY-08 x9, SECONDARY-04 x3; main 56 dalam 6, selisihnya 15 cek
    RELIABILITY-08 yang dihijaukan lane), 0 XPASS, 3 baris SKIP (`f0_1` 1, `q_01` Changli 2). `q_13` 25 dengan harness,
    `f2_8` 44, `p0_invariants` 1126 (+18 expected red), `r2_ux` 162, `s1_95_guards` 93, `s1_95_preview_clear` 26,
    `r5_copy_motion` 43, `s1_30` 48, `s1_31` 25, `q_02_dance` 51, `q_04_job` 18, `q_04_magic` 17, `q_04_secondary` 10,
    `s1_40` 47, `q_10` 24, `q_11` 13, `q_12` 9, `q_17_hands` 35, `q16_face_semantic` 194, `q_01` 144, `q_05_retarget` 44
    (MOTION-15 XFAIL), `q_06_thin` 131 (PERF-12 XFAIL), `s1_50` 31, `fix_jobs` 15, `s1_02_keyops` 49 + 24,
    `p0_12_status_test` dan `p0_09_expected_red_test` hijau.
  - Merah 1: ruff, 1 temuan `rig_settings.py:195` E501; main `b6a5f25` dengan `uv tool run --offline ruff check`
    memberi temuan yang sama persis. Bukan file lane.
  - Merah 2: `s1_20` C3 (flake beban yang sudah tercatat): 1,80 dtk vs 60 % dari 2,51 dtk, saat Blender berjendela lain
    (PID 5644, 5,5 GB) jalan. Jalan ulang sendiri di lane: **hijau** (C3 1,12 vs 2,40 dtk; C1 25,0 ms/frame).
  - Laptop tidur 14:57:06-16:10:35 (Power-Troubleshooter, event 1) di tengah gate: `q22_shot_camera` tercatat
    4473 dtk (biasanya 75-100 dtk), tetapi 61/61 lulus; log Blender-nya menunjukkan jeda di pembuatan karakter sintetis.
  - Tidak ada merah baru dibanding main. `pre_merge.ps1 -Merge` tidak dipakai (ruff merah juga di main), jadi
    `kyoushvi/main` di-fast-forward ke `6e4922e` dengan `git merge --ff-only ky/L-chest`.
- Log: `E:/Keshii/Dev/wt/_logs/L-chest-merge-gate/` (`gate.sh`, `gate.log`, `run_A.log`, `run_B.log`, ringkasan JSON,
  log per tes di `out_A`/`out_B`, jalan ulang `s1_20` di `out_rerun1` / `rerun1.log`).

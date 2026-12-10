# Handoff lane L-dance (Q-02), 26-27 Nov 2026

Branch `ky/L-dance` (worktree `E:/Keshii/Dev/wt/L-dance`). Basis: `kyoushvi/main` @ `82ada9b` (lewat merge `4458747`), 0 commit di belakang `82ada9b`. `kyoushvi/main` sekarang sudah maju (merge L-walk, `8618721`): integrator yang menggabungkan. Spec: `docs/kyoushvi/specs/Q-02.md`. Rencana: `E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 4, L-dance.

## 0. 27 Nov 2026: blocker q22 selesai, merged review #6 diperbaiki (agen lane, Claude Opus)

Basis sekarang: `kyoushvi/main` @ `5e088bf` (merge `0c80fa6` lalu `ff3ac80`), 0 commit di belakang main pada 01:30 WIB.

### Commit baru (urut)

| Commit | Isi |
|---|---|
| `0c80fa6` | merge `kyoushvi/main` `5457358` (L-retarget, L-fix82, fixer, R8): konflik STATUS.md (Riwayat: kedua sisi disimpan) dan UNTUK-KYOUSHVI.md (bagian Q-05 lalu Q-02); `expected_red.json` di-merge git = versi main tanpa PRODUCT-04 |
| `1cf3221` | `test(shot)`: q22 `fresh()` set `ky_bounce_blend_in = ky_bounce_blend_out = 0.0` (alasan di pesan commit); batas 1,1× D3 tidak diubah |
| `da822ff`, `dfae9fe` | `wip` lalu `fix(dance)`: Clear Dance mengambil key "kept pose" dan action yang dibuat Make (merged review #6), dialog Clear menghitungnya; tes q_02 E1-E4 |
| `4cdfad7` | `docs(dance)`: Q-02.md bagian 4, UNTUK-KYOUSHVI Coba 4, catatan tes Q-02 di CLAUDE.md |
| `2d31535` | `docs(status)`: `Jumlah:` 72 baris, `built` 57, `accepted` 2 dari 70 |
| `ff3ac80` | merge `kyoushvi/main` `5e088bf` (R8b) tanpa konflik |
| `6e2874b` dan commit terakhir | `docs`: baris STATUS Q-02 dan Riwayat L-dance, handoff ini |

### Keputusan yang diambil (Kyoushvi tidur, opsi yang disarankan)

- **q22 D3**: keputusan supervisor 27 Nov ("tes kamera mengukur kamera"): fixture q22 membuat Dance tanpa Blend In/Out (perilaku sebelum Q-02c), batas 1,1× tetap. Ini perubahan di file tes Q-22 (bukan file lane), dalam commit `test(shot)` sendiri supaya mudah di-revert bila Kyoushvi memilih alternatif (blend tetap 0,5 dtk dan pemilik Q-22 menilai ulang margin D3).
- **Merged review #6** muat dalam 1 jam: dikerjakan (bukan hanya dicatat). Asumsi: key user yang ditulis di frame `start` dengan nilai yang persis sama dengan key Make tidak bisa dibedakan; key itu ikut terhapus, pose tetap sama. Dance lama tanpa `kept` di record tidak disentuh (key-nya tetap, seperti dulu).
- Catatan: teks tugas menyebut D3 "Beat Zoom punch"; di file q22, D3 adalah "This character: the shot is framed on it alone (it is bigger than with both)". Yang diperbaiki adalah cek itu (angka 0,62 vs 0,57 cocok).

### Angka sebelum / sesudah (diukur di worktree ini, satu Blender)

| Ukuran | Sebelum | Sesudah | Batas |
|---|---|---|---|
| q22 D3 tinggi karakter di frame, "This character" vs berdua | 0,62 vs 0,57 = **1,088×** (`0c80fa6`, 60 PASS 1 FAIL) | 0,62 vs 0,55 = **1,127×** (`1cf3221`, **61 PASS 0 FAIL**) | > 1,1× (tidak diubah) |
| q_02 E1: key tertinggal di action rig setelah Make + Clear (rig tanpa action, torso + chest di-pose tanpa key) | **7 key**, `HeroAction` tertinggal | **0 key**, tidak ada action baru, selisih pose 0,0 | 0 |
| q_02 E2: kurva di action user setelah Make, Make lagi, Clear | **11 kurva vs 4** milik user | 4 kurva, fingerprint `keyops` identik | identik |
| q_02 E3: kurva dada tertinggal (kanal torso di-key ulang user) | **4** | 0 (kanal torso user tetap 2 key per kurva) | 0 |
| Dialog Clear Dance menghitung key itu | tidak (fungsi belum ada) | "7 pose-holding keyframes" | ada |

"Sebelum" untuk q_02 E = `Q02_ROOT` export `1cf3221` (sesudah merge, sebelum perbaikan): 4 FAIL (E1 dialog, E1 key, E2, E3), E4 lulus.

### Tes 27 Nov 2026 (HEAD `ff3ac80`/`6e2874b`, satu Blender, `--jobs 1`)

| Perintah | Hasil |
|---|---|
| `run_all.py --tier fast --jobs 1 --require-lint --only` 18 pola (semua tes yang memanggil Dance, q22, p0_invariants, p0_12, ruff) | **RED: 18 passed, 2 failed**, 1142 dtk. Merah: ruff 2 temuan dan p0_12 `test_every_bug_belongs_to_a_row`, keduanya juga merah di main `5e088bf` (lihat bawah) |
| per tes | `q_02_dance_blender.py` **51 cek** (harness Changli/Yvonne/Nanally), `q22_shot_camera_blender.py` **61**, `q22_place_beside_setup` 11, `p0_invariants` 1112 (33 expected red), `f2_7_bounce` 17, `f2_8_chest_bounce` 44, `r6_dance_xy` 20, `s1_31_dance` 25, `s1_95_guards` 93, `s1_95_preview_clear` 26, `r2_ux` 162, `q_04_magic` 17, `s1_04` 86, `s1_05` 61, `s1_80_song_panel` 25, `s1_80_song_range` 26, `r3_lyrics` 23, `f3_4_reference` 25 |
| `q_02_dance_blender.py` dengan `R202_SKIP_HARNESS=1` | **39 PASS, 0 FAIL** |
| render dengan GPU lock: `p0_journey_blender.py`, `s1_80_song_sound_blender.py` | **GREEN 2/2** (19 dan 50 cek), 182 dtk |
| `tools/kyoushvi/qa/q_02_old_file.py -- --old-root <export kyoushvi/main 5e088bf>` | **15/15 PASS**, "Q-02 old file: PASSED" |

Merah yang bukan dari lane (sama di main `5e088bf`, file tidak diubah lane):
- ruff: `setup_wizard/kyoushvi/rig_settings.py:195` E501 (baris dari `365a0bb` R8) dan `setup_wizard/kyoushvi/sway_spring.py` S112 `try`-`except`-`continue` (R8/R8b).
- `p0_12_status_test.py`: B-31 dan B-32 (BUGS.md, dari R8) tidak disebut di baris mana pun di STATUS. Di main juga hitungan `Jumlah:` salah (70 tertulis, 71 baris); di lane hitungan sudah benar (72).

Fast tier penuh dengan harness belum dijalankan di HEAD ini (integrator: gate).

### Untuk integrator (langkah merge)

1. Bila `kyoushvi/main` masih `5e088bf`: jalankan gate (fast tier dengan harness, `--jobs 1`, `--require-lint`; render dengan GPU lock) di HEAD `ky/L-dance`.
2. Merah yang boleh (aturan 26 Nov 17:35 + main sekarang): `r5_copy_motion` Yvonne, `s1_20` C1/C3 (beban CPU), `s1_02` K1c/K1e (beban CPU), ruff 2 temuan R8 dan p0_12 B-31/B-32 (keduanya merah di main). Merah lain = blokir.
3. Hijau: `git merge --ff-only ky/L-dance` dari `kyoushvi/main`, lalu tambahkan hasil gate di ujung baris Riwayat L-dance. Main bergerak dulu: merge main ke lane lagi, betulkan `Jumlah:` bila ada baris baru, ulangi gate.

## 1. Commit di lane (urut)

| Commit | Isi |
|---|---|
| `d604f5a`, `670e04e` | wip Gemini 22 Nov: Q-02a/b/c di `bounce.py`, tes `q_02_dance_blender.py`, alat `qa/q_02_dance_measure.py`, spec, hapus baris PRODUCT-04 dari `expected_red.json` |
| `4458747` | merge `kyoushvi/main` (run Claude Pro 25 Nov), tidak menyentuh `bounce.py` |
| `c010909` | `wip:` snapshot semua file kotor 25-26 Nov (jalur cepat lengan, cek B11 + bagian H di q_02, `tools/kyoushvi/qa/q_02_old_file.py`) |
| `9cca408` | `test(dance)`: S1-80 S3 cek peringatan vocal dengan slot Song di-mute + cek "tidak ada peringatan saat slot Song berbunyi" (keputusan rencana 3) |
| `a3b7485` | `fix(dance)`: jalur cepat lengan hanya untuk rig yang benar-benar diam (review langkah 2) |
| `5d5e325` | `fix(dance)`: Dance di Strength 0 tetap menulis putaran kaki FK (merged review #5) + cek r6 D2 |
| `16cbd6a` | `feat(dance)`: Phrasing / Blend In / Blend Out di Motion > Dance > More, dicatat di `results` (Update menyala) + cek q_02 C9 |
| `ef5da53` | `docs(dance)`: Q-02.md (review jalur cepat, Strength 0, deviasi blend, catatan merged review #6, wiring) |
| `a4aed60` | `test(dance)`: B1 (ayunan ≥ 1,5 mm) dan C2 (rasio downbeat ≥ 1,15×) kembali ke nilai spec; run 25-26 Nov sempat melonggarkannya |
| `63d2904`, `e54f1ec` dan commit terakhir | `docs(dance)`: handoff ini (hitungan tes, baris STATUS, probe jalur cepat di karakter asli) |

## 2. Yang dikerjakan hari ini (rencana langkah 1-8)

1. **Snapshot wip**: `c010909`. File S1-80 di commit sendiri (`9cca408`).
2. **Review jalur cepat (`_holds_still` / `_predict_moved`)**: tes baru membuktikan celah. Rig dengan driver `frame` di skala `torso` yang nilainya sama di key pertama, tengah, terakhir lolos sebagai "diam"; tangan meleset **100,16 mm** dari hasil baca semua key (B12 dan B13 merah di HEAD sebelum perbaikan). Diperbaiki, tidak dibuang:
   - `_holds_still(scene, rig, ...)` kini juga menolak driver yang membaca `frame`, Python, scene, atau context (`_driver_moves`), armature data beranimasi, constraint path/solve, dan objek beranimasi yang dibutuhkan rig (`bake.needs`), seperti cek satu-putaran Copy Motion.
   - Rig "diam" dibaca di key pertama, tengah, terakhir **dan** 10 key cek fit; semua harus sama.
   - Fit yang ditolak = semua key dibaca ulang, dengan dan tanpa Dance.
   - Hasil: B12 gap 0,0000 mm (484 baca, deteksi statis menangkap driver), B13 (semua cek diam dibutakan) fit ditolak, gap 0,0000 mm. B11 rig diam: 63 baca vs 245, gap 0,0354 mm (≤ 0,5 mm D-5).
3. **S1-80 S3**: commit `9cca408`.
4. **Wiring UI + results**: `animate_sections.draw_motion` (lipatan More milik Dance) memanggil `bounce.draw_dance`; `results._settings` mencatat `phrasing` / `blend_in` / `blend_out` hanya bila tidak di bawaan (0,5 / 0,5 dtk / 0,5 dtk); `scene_values` mengembalikannya. Cek C9: More menggambar ketiganya, tiap perubahan menyalakan Update, Update Dance memadamkannya, record sebelum Q-02 tetap tenang di bawaan dan menyala saat Phrasing diubah. File asli dari `kyoushvi/main` @ `8618721`: `q_02_old_file.py` 15/15 PASS (24/30/60 fps: tidak ada Update merah saat dibuka, Strength 1,5 → influence 0,75, Clear dan Update + Clear persis).
5. **Merged review #5 (kaki FK saat Strength naik dari 0)**: kaki diukur di Strength 1 bila dibuat di Strength 0, seperti tangan. Cek r6 D2: slip telapak **50,05 mm → 0,61 mm** (batas 2 mm, B-27).
6. **Merged review #6 (key "kept pose" tidak dihapus Clear)**: didokumentasikan di Q-02.md bagian 4. Perbaikan penuh nanti (lihat bagian 6).
7. **Deviasi blend**: Q-02.md bagian 4. Blend In / Out = amplop amplitudo di key (`Phrase`), bukan `NlaStrip.blend_in/out`, karena Blender mengabaikan blend strip saat influence-nya di-animasikan (influence = Strength).
8. **Fast tier dengan harness + ruff**: lihat bagian 3.

Juga: run 25-26 Nov menurunkan batas B1 (ayunan tangan 1,5 → 0,5 mm) dan mengganti C2 (rasio ≥ 1,15× → hanya urutan). Nilai terukur jauh di atas batas lama (4,53 mm; 1,181×), jadi batas lama dikembalikan (`a4aed60`).

## 3. Tes dan hasil (26 Nov 2026, laptop dipakai bersama agen lain)

Semua di worktree ini, satu Blender sekaligus.

| Perintah | Hasil |
|---|---|
| `blender ... --python tests/kyoushvi/q_02_dance_blender.py` dengan `R202_SKIP_HARNESS=1` | **33 PASS, 0 FAIL** (di `16cbd6a`) |
| sama, dengan add-on HEAD sebelum perbaikan (`Q02_ROOT` = export `9cca408`) | 31 cek, **2 FAIL** (B12, B13: gap 100,16 mm) |
| `blender ... --python tests/kyoushvi/r6_dance_xy_blender.py` | **20 PASS, 0 FAIL** |
| sama, tes baru terhadap add-on HEAD sebelum perbaikan | 20 cek, **1 FAIL** (D2: 50,05 mm) |
| `blender ... --python tools/kyoushvi/qa/q_02_old_file.py -- --old-root <export kyoushvi/main 8618721>` | **15/15 PASS**, "Q-02 old file: PASSED" |
| ruff (`uv tool run --offline ruff check ... setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`) | **All checks passed** |
| `python tools/kyoushvi/run_all.py --tier fast --jobs 1` (dengan harness, ruff; mulai di `ef5da53`, q_02 dibaca dari `a4aed60`) | **RED: 100 passed, 4 failed, 0 timed out, 0 errors, 7 skipped**, 3318 s; expected red 57 cek (ENG-01 ×20, MOTION-04 ×8, PERF-12 ×2, RELIABILITY-08 ×24, SECONDARY-04 ×3). 4 merah dijelaskan di bawah |

Hitungan per tes yang terkait Dance di run fast tier itu: ruff no findings; `q_02_dance_blender.py` **45 PASS** (dengan Changli, Yvonne, Nanally); `f2_7_bounce` 17; `f2_8_chest_bounce` 44; `s1_31_dance` 25; `r6_dance_xy` 20; `p0_invariants` 1110 (35 expected red); `test_p0_metrics` 35 (20 expected red); `r2_ux` 162; `s1_04_character` 86; `s1_95_guards` 87; `p0_journey` 19; `s1_80_song_sound` 50; `s1_80_song_panel` 25; `s1_80_song_range` 26. Semua PASS.

Empat yang merah, masing-masing dijalankan ulang terhadap basis lane `82ada9b` (export di scratchpad, satu Blender):

| Tes | Merah di lane | Di basis `82ada9b` | Sebab |
|---|---|---|---|
| `q22_shot_camera_blender.py` D3 | 0,62 sendiri vs 0,57 berdua (perlu > 1,1×) | **PASS**, 0,62 vs 0,55 (1,127×) | **Disebabkan lane.** Probe: dengan Blend In/Out 0 → 0,62 vs 0,55 PASS; Phrasing 0 saja → tetap merah (0,58); lengan mati saja → tetap merah (0,57). Jadi Blend In / Out bawaan 0,5 dtk (scene 6 dtk) membuat goyangan kedua karakter lebih kecil, framing "berdua" lebih rapat, dan margin 1,1× di tes q22 tidak tercapai. Lihat bagian 5 |
| `r5_copy_motion_blender.py` "R5 Yvonne gets her own hair spring baked over the copied frames" | gagal | **gagal sama persis** | Bukan lane. Dugaan (belum dicek di kode): cek bagian harness mencari key spring di action (ledger `spring`: 0 key, `tip_rows` kosong), padahal sejak Q-12 spring ada di lapisan NLA. Belum terdaftar expected red |
| `s1_20_spring_one_pass_blender.py` | C3 waktu collider 1,31 dtk vs 2,05 dtk (batas 60 %) | gagal di C1 (33,6 ms/frame, batas 30) | Bukan lane. Cek waktu di Changli saat laptop dipakai agen lain |
| `s1_60_ragdoll_clear_blender.py` C limp@30 | 5,1 cm dari 87,8 cm (batas 5 %) | – | Flake B-30 (terbuka). Diulang sendiri di lane: **PASS** |

## 4. Baris STATUS.md (sudah ada di branch ini sejak `785cdc0`, diperbarui 27 Nov 2026)

Baris di tabel Fitur, setelah Q-01 (teks persis di `docs/kyoushvi/STATUS.md` branch ini):

```
| Q-02 | Dance dengan lengan dan frasa: ketukan dari slot Song (menang atas vocal stem / suara referensi di channel bawah), tangan IK (dan pole) ikut bahu dengan ayunan tertinggal, lengan A-pose polos turun ke ±12°, aksen downbeat, variasi per birama ber-seed, Blend In / Out dalam detik; Phrasing / Blend In / Blend Out per karakter di Motion > Dance > More (menyalakan Update Dance) | `built` | Baru 26 Nov 2026 (`specs/Q-02.md`, lane L-dance, audit MOTION-05, PRODUCT-04; `q_02_dance_blender.py` 51 cek dengan karakter harness Changli/Yvonne/Nanally, 39 sintetis; angka lewat `qa/q_02_dance_measure.py`, sebelum = `kyoushvi/main`): bahu–tangan Hero 12,37–12,57 → 0,66–0,71 mm (< 10 mm), Changli 19,61/21,61 → 3,21/2,85 mm, Yvonne 16,52/21,40 → 1,32/1,34 mm, Nanally 15,99/19,72 → 1,10/1,90 mm (unposed/posed); A-pose turun 59,1° → 12,0°; birama identik 0,00 → ≥ 1,73 mm; aksen downbeat 1,000× → 1,181×; dip ≤ 0,121 frame di 24/30/60 fps; tepi blend 0,000 mm; slot Song 120,03 BPM (downbeat 0,25 frame). Dance lama dari `kyoushvi/main` terbuka tanpa Update merah, Clear persis (`qa/q_02_old_file.py` 15/15). Blend = amplop di key, bukan blend strip NLA (deviasi, Q-02.md). Clear Dance kini juga mengambil key "kept pose" yang ditulis Make di action rig, dan action yang dibuat Make untuk key itu; pose tetap persis, kanal yang di-key user sesudahnya tidak disentuh (merged review #6, q_02 E1-E4: sebelum 7 key + `HeroAction` tertinggal, sesudah 0 key, action user identik). Tes kamera q22 membuat Dance dengan Blend In/Out 0 (D3 1,088× → 1,127×, batas 1,1× tetap). Penilaian Kyoushvi ≥ 7/10 belum | – |
```

Baris Riwayat (terakhir di daftar; integrator menambahkan hasil gate di ujungnya):

```
- 27 Nov 2026: merge lane L-dance (Fase 2). Baris baru Q-02 = `built`. Wiring UI: Phrasing, Blend In, Blend Out di lipatan More milik Dance (`bounce.draw_dance`, satu baris di `animate_sections.draw_motion`), dicatat di `results` (hanya bila bukan bawaan). Perbaikan merged review #5 (kaki FK saat Strength naik dari 0, cek r6 D2: 50,05 → 0,61 mm). Jalur baca-sedikit lengan (`_holds_still`) kini menolak driver frame/Python/scene dan objek beranimasi (cek q_02 B12/B13: 100,16 → 0,0000 mm). Tes S1-80 S3 diubah (slot Song di-mute untuk cek peringatan vocal; keputusan 3 rencana 26 Nov). Entri `expected_red.json` PRODUCT-04 dihapus (kini hijau). Merge `kyoushvi/main` `e551874`, lalu `5457358` dan `5e088bf` (27 Nov) ke `ky/L-dance`: konflik hanya di STATUS.md dan UNTUK-KYOUSHVI.md (kedua sisi disimpan); `expected_red.json` = versi main tanpa baris PRODUCT-04. Perbaikan merged review #6: Clear Dance mengambil key "kept pose" dan action yang dibuat Make (q_02 E1-E4). `q22_shot_camera_blender.py` `fresh()` membuat Dance dengan Blend In/Out 0 (commit `test(shot)` sendiri, keputusan supervisor 27 Nov: tes kamera mengukur kamera; D3 0,62 vs 0,57 = 1,088× → 0,62 vs 0,55 = 1,127×, batas 1,1× tidak diubah).
```

Baris `Jumlah:` = 72 baris (`built` 57) dan skor `accepted` 2 dari 70: tabel main sudah 71 baris (R8 masuk tanpa hitungan, main menulis 70), ditambah Q-02.

## 5. Untuk integrator

- **`tools/kyoushvi/qa/expected_red.json`**: lane ini menghapus baris PRODUCT-04 (`s1_80_song_sound_blender.py` S3). Merge L-walk di main juga mengubah file ini (entri q_10 W1 / A). Ambil versi main, lalu hapus hanya baris PRODUCT-04; JSON harus tetap valid.
- **`animate_sections.py`**: lane ini hanya menambah 1 baris di `draw_motion` (lipatan More, cabang Dance, di bawah `ky_bounce_strength`). L-idle-magic mengedit hunk lain.
- **`tests/kyoushvi/q22_shot_camera_blender.py` D3**: selesai 27 Nov 2026 (bagian 0): `fresh(fps)` membuat Dance dengan Blend In/Out 0, commit `test(shot)` sendiri `1cf3221`, batas 1,1× tidak diubah.
- **`CLAUDE.md`** (catatan tes, usulan satu baris setelah baris S1-30/S1-31): `- Q-02 (dance dengan lengan, frasa, slot Song): tests\kyoushvi\q_02_dance_blender.py (R202_SKIP_HARNESS=1 = sintetis; harness Changli/Yvonne/Nanally read-only), angka lewat tools\kyoushvi\qa\q_02_dance_measure.py, file lama lewat tools\kyoushvi\qa\q_02_old_file.py -- --old-root <export kyoushvi/main>. Tangan IK = key delta lokasi di lapisan Dance (bounce._arm_rows: ukur bahu dengan lapisan mute vs aktif); rig yang hanya digerakkan Dance (bounce._holds_still: tanpa driver frame/Python/scene, tanpa objek beranimasi di bake.needs) dibaca di sedikit key lalu di-fit (_predict_moved), fit ditolak = baca semua. Blend In/Out = amplop di key (Phrase), bukan NlaStrip.blend_in/out (diabaikan saat influence di-animasikan). Phrasing/Blend dicatat di results hanya bila bukan bawaan. Dance di Strength 0 tetap menulis kaki FK (diukur di Strength 1).`
- **`UNTUK-KYOUSHVI.md`**: salin bagian 7 di bawah.

## 6. Masalah terbuka

- ~~q22 D3 merah karena Blend In / Out bawaan~~: selesai 27 Nov 2026 (`1cf3221`, bagian 0).
- **r5 Yvonne hair spring dan s1_20 C1/C3 merah juga di basis `82ada9b` dengan harness** (bukan lane ini). Fast tier dengan harness di main belum pernah dicatat (rencana: UNVERIFIED); integrator perlu memutuskan expected red atau perbaikan.

- ~~Merged review #6 (key "kept pose" tidak dihapus Clear)~~: diperbaiki 27 Nov 2026 (`dfae9fe`, bagian 0). Sisa: Dance yang dibuat sebelum perbaikan tidak punya `kept` di record, jadi key-nya tetap (sengaja, tidak ada cara aman membedakannya dari key user).
- **Jalur cepat di karakter asli**: diukur 26 Nov (probe scratch, file harness dibuka read-only, tidak disimpan; Groove, 8 dtk, 120 BPM): Changli, Yvonne, Nanally semuanya dianggap diam (0 driver yang bergerak, 0 objek beranimasi di `bake.needs`), **63 baca lengan, fit diterima** (0 ditolak), Make Dance 0,6 / 0,6 / 1,2 dtk. Hasilnya lolos bagian H q_02 (bahu–tangan < 1 cm). Rig game lain dengan driver Python atau objek beranimasi akan membaca semua key (aman, lebih lambat).
- **Penilaian Kyoushvi ≥ 7/10** dan playblast A/B 3 detik di Blender berjendela: belum (waktu manusia).
- **Deteksi downbeat di lagu asli** Kyoushvi (MP3/WAV): belum dicoba; tes memakai lagu sintetis beraksen.

## 7. Untuk Kyoushvi (apa yang dicoba di Blender)

1. Buka karakter yang sudah di-setup (misalnya **Changli**, **Yvonne**, atau **Nanally**) dengan lengan masih A-pose.
2. Tab **Animate → Shot**: klik **Add Song...**, pilih lagu.
3. Tab **Animate → Motion**: klik **Dance**, pilih **Groove**, klik **Make Dance**, lalu tekan **Spacebar**.
   - Lengan turun dari A-pose ke samping badan.
   - Tangan ikut bahu saat badan memantul, dengan ayunan kecil yang sedikit tertinggal.
   - Ketukan pertama tiap birama terasa lebih mantap; tiap birama sedikit berbeda.
   - Awal dan akhir tarian masuk dan mereda halus (0,5 detik).
4. Buka **More** di bawah tombol Dance:
   - Geser **Strength**: besar goyangan langsung berubah.
   - Ubah **Phrasing**, **Blend In**, atau **Blend Out**: tombol berubah jadi **Update Dance** (merah). Klik untuk membuat ulang.
5. Coba karakter yang duduk dengan kaki FK: di **More**, set **Strength** ke 0, klik **Make Dance**, lalu geser **Strength** ke 1. Telapak kaki harus tetap di tempat (dulu ikut turun).
6. Pose badan atau dada dulu tanpa key (geser `torso`, putar `chest`), klik **Make Dance**, lalu klik **X** di header Motion (Clear Dance). Dialog menyebut "... pose-holding keyframes"; klik **Clear**. Karakter kembali persis seperti pose tadi dan Dope Sheet tidak punya key baru (sejak 27 Nov 2026, merged review #6).
7. Beri nilai tarian (target ≥ 7/10) dan catat yang terasa aneh.

## 8. Integrasi (26 Nov 2026, 19:40-20:52, integrator)

**Hasil: tidak di-merge malam ini.** `kyoushvi/main` tetap `e551874`. Branch `ky/L-dance` dan worktree
`wt/L-dance` disimpan untuk merge berikutnya.

- `785cdc0` merge `kyoushvi/main` `e551874` ke `ky/L-dance`: tanpa konflik (`animate_sections.py` dan
  `expected_red.json` di-merge otomatis; `expected_red.json` = versi main tanpa baris PRODUCT-04, JSON valid). Commit
  itu juga membawa baris STATUS Q-02 + Riwayat, baris tes Q-02 di CLAUDE.md, dan bagian Q-02 di UNTUK-KYOUSHVI.md
  (Fase 2). Wiring `bounce.draw_dance` dan `results._settings` ada setelah merge.
- `9866a97`: baris `Jumlah:` dan skor `accepted` di STATUS.md ikut baris baru (70 baris, `built` 55, 2 dari 68);
  `p0_12_status_test.py` merah di gate (69 != 70) sebelum perbaikan ini, hijau sesudahnya (10/10).
- Gate (fast tier dengan harness, `--jobs 1`, `--require-lint`; dua panggilan `run_all.py` dengan opsi sama): ringan
  108 item di `785cdc0` (working tree = `9866a97` sejak item 7; beda hanya baris hitung STATUS): 104 lulus, 4 merah,
  58 cek expected red, 3180 dtk; render 7 item dengan GPU lock di `9866a97`: 7/7 lulus (p0_journey 19/19,
  s1_80_song_sound 50/50).
- Merah:
  - **`q22_shot_camera_blender.py` D3 (baru, karena lane ini, memblokir):** "This character: the shot is framed on it
    alone" 0,62 vs 0,57 = 1,088× (perlu > 1,1×). Merah 3 kali di lane (dua kali sendirian, sekali di gate); di main
    `e551874` sendirian lulus: 0,62 vs 0,55 = 1,127×. Aturan gerbang: merah dua kali pada item baru = tidak di-merge
    malam ini. File q22 milik Q-22, bukan lane ini, dan tes fitur lain tidak boleh diubah (D-run-1), jadi integrator
    tidak menyentuhnya. **Perlu keputusan Kyoushvi:** usulan lane (bagian 5): di `fresh(fps)` q22 set
    `scene.ky_bounce_blend_in = scene.ky_bounce_blend_out = 0.0` (margin 1,1× tidak diubah). Alternatif: Dance tetap
    0,5 dtk blend dan pemilik Q-22 menilai ulang margin D3.
  - `r5_copy_motion_blender.py` "Yvonne gets her own hair spring baked" 0 key: merah yang sudah ada di main (aturan
    26 Nov 17:35), tidak memblokir.
  - `s1_20_spring_one_pass_blender.py` C1 Changli 46,3 ms/frame vs 30: merah yang sudah ada di main, tidak memblokir.
  - `s1_20` C3 (biaya siapkan collider ≤ 60 % bake per bagian): merah di gate 1,34 / 2,21 dtk dan diulang 1,37 /
    2,24 dtk, lalu lulus di ulangan ketiga 1,23 / 2,17 dtk (57 %). Main di jam yang sama: 1,15 / 2,15 dan 1,26 / 2,60
    dtk, lulus. Cek waktu dengan 1 Blender agen lain jalan; lane tidak mengubah `sway_spring` (diff lane di
    `setup_wizard` hanya `bounce.py`, `results.py`, satu baris `animate_sections.py`). Dicatat sebagai beban CPU,
    perlu dilihat lagi di gate berikutnya.
- `s1_02` K1c/K1e lulus di gate ini.
- **Langkah merge berikutnya:** setelah keputusan q22 (commit `test(shot): ...` terpisah bila Kyoushvi OK), jalankan
  ulang gate yang sama di HEAD `ky/L-dance`; bila tidak ada merah selain `r5_copy_motion` dan `s1_20` C1 (atau yang
  sudah diperbaiki/didaftarkan L-fix82), fast-forward `kyoushvi/main` (`git merge --ff-only ky/L-dance`) dan tambahkan
  hasil gate di baris Riwayat L-dance. Bila main bergerak dulu, merge main ke lane lagi dan ulangi gate.

## 9. Integrasi (27 Nov 2026, 04:47-06:05, integrator)

**Hasil: di-merge.** `kyoushvi/main` di-fast-forward dari `a439427` ke `cf9afee` (`git merge --ff-only ky/L-dance`),
lalu commit `docs(status)` dengan hasil gate. Worktree `wt/L-dance` dan branch `ky/L-dance` dihapus setelahnya.

- `cf9afee` merge `kyoushvi/main` `a439427` (L-alpha, Q-25) ke `ky/L-dance`. Konflik hanya di dokumen, kedua sisi
  disimpan: STATUS.md Riwayat (baris L-alpha lalu baris L-dance), UNTUK-KYOUSHVI.md (bagian Q-25 lalu bagian Q-02).
  `Jumlah:` 72 → 73 baris (R8, Q-25, Q-02), `built` 57 → 58, `accepted` 2 dari 70 → 2 dari 71; `p0_12_status_test`
  10/10. Bagian Q-02 di UNTUK-KYOUSHVI.md mendapat dua catatan dari hasil lane (key user setelah Make tetap saat Clear;
  keputusan q22 Blend In/Out 0 dan cara membatalkannya). CLAUDE.md, kode, dan `expected_red.json` di-merge otomatis;
  `expected_red.json` = main tanpa baris PRODUCT-04 (JSON valid).
- Wiring UI dicek, tidak ada yang kurang: `animate_sections._dance_removal` memakai `bounce.kept_pose_keys(rig)`,
  `animate_sections.draw_motion` memanggil `bounce.draw_dance` (Phrasing, Blend In / Out).
- Gate di HEAD `cf9afee` (fast tier dengan harness, `--jobs 1`, `--require-lint`, opsi sama di semua panggilan):
  - render, di bawah GPU lock (lock diambil 04:50, dilepas 04:52): 9/9 lulus (`f1_2`, `f1_3_shorts_ready`,
    `f1_3_shot_extras`, `f3_4`, `p0_journey` 19, `q_20_look` 35, `q_25_alpha` 30, `s1_80_song_sound` 50, `s1_90` 48).
  - 110 item lain termasuk ruff (04:52-06:00, 4052 dtk): 108 lulus, 2 merah, 60 cek expected red dalam 9 temuan, 0 XPASS.
    `q_02_dance` 51/51, `q22_shot_camera` 61/61, `p0_invariants` 1112, `r5_copy_motion` 43/43, `s1_02_keyops` 49/49,
    `s1_20` 26/26 (C1 XFAIL PERF-01).
  - Merah: ruff, 2 temuan sama persis dengan main `a439427` (`rig_settings.py:195` E501, `sway_spring.py:1160` S112;
    file yang tidak diubah lane). `s1_60_ragdoll_clear` C limp@60 152,4 vs 136,7 cm (flake B-30, ragdoll `cut`; lane
    tidak mengubah ragdoll): dijalankan ulang sendirian 86/86.
  - Tidak ada merah baru dibanding main (aturan gerbang 26 Nov 17:35). `pre_merge.ps1 -Merge` tidak dipakai karena
    gate-nya merah oleh ruff (juga merah di main); fast-forward dengan tangan seperti merge sebelumnya.
- Log dan ringkasan JSON: `E:/Keshii/Dev/wt/_logs/L-dance-gate/` (`gate_render.json`, `gate_other.json`,
  `gate_rerun_s160.json`).
- Asumsi integrator: permintaan "jika sudah 75" dibaca sebagai syarat mulai run ini, bukan perubahan isi tugas.
- Masih terbuka (tidak berubah oleh merge): penilaian Kyoushvi ≥ 7/10, playblast A/B 3 detik di Blender berjendela,
  deteksi downbeat di lagu asli; ruff 2 temuan R8 milik pemilik R8/L-spring2.

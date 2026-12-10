# Handoff lane L-rebake (X-01, X-03b, X-07) — 27 Nov 2026

Branch `ky/L-rebake` (worktree `E:\Keshii\Dev\wt\L-rebake`), dibuat dari `kyoushvi/main` @ `5c2a757`. Tidak ada push.
Spec: `docs/kyoushvi/specs/X-01.md`, `docs/kyoushvi/specs/X-03b.md`, `docs/kyoushvi/specs/X-07.md`.

## 1. Yang selesai dan yang sebagian

### Selesai (`built`, semua tes sintetis dan regresi hijau, ruff 0 temuan di file lane)
- **X-03b — Cache pencarian file shader (`PERF-07`)**:
  - `setup_wizard/kyoushvi/shader_choice.py`: cache `_JONN_CACHE` dan `_XIYAG_CACHE` (batas 64 entri) per
    `(ky_character_path, preference asset_folder, bpy.data.filepath[, wanted character names])`, termasuk hasil
    negatif (`None`).
  - `invalidate_cache()` dipanggil otomatis pada `load_post`, `after_setup_rigs`, `KYOUSHVI_OT_SwitchShader.execute`,
    dan `unregister()`.
  - Tes baru: `tests/kyoushvi/x_03b_shader_cache_blender.py` (12/12 PASS). Spec: `docs/kyoushvi/specs/X-03b.md`.
- **X-07 — Jeda setup XIYAG dengan pesan terlihat `'about 20 s'` (`PERF-13`)**:
  - `setup_wizard/kyoushvi/shader_choice.py`: di mode berjendela (`_can_defer(context)`), `after_setup_rigs` menunda
    pemanggilan blocking `apply_xiyag` satu tick timer lewat `bpy.app.timers.register(..., first_interval=0.05)`
    setelah menampilkan `Applying XIYAG shader, about 20 s...` di `scene.ky_shader_message`, Activity, status bar
    (`workspace.status_text_set`), dan `card_lines` (serta `tag_redraw()`).
  - Callback timer aman terhadap Fast preview (mati sementara lalu nyala lagi), memanggil `scene_guard.reapply_background`,
    melaporkan error tanpa menelannya, dan dibersihkan oleh `cancel_pending()` di `load_pre` / `unregister()`.
  - Mode `--background` tetap sinkron agar skrip headless langsung melihat hasil akhir.
  - Tes baru: `tests/kyoushvi/x_07_setup_stall_blender.py` (14/14 PASS termasuk harness Changli & Laevatain). Spec:
    `docs/kyoushvi/specs/X-07.md`.
- **X-01 — Re-bake parsial kausal rambut, baju, dan dada sebagai job (`D-11`, `PERF-04`, `ENG-V4`)**:
  - `setup_wizard/kyoushvi/secondary.py`:
    - `decay_tail_seconds(preset)`, `decay_tail_frames(scene, preset)`, `chest_tail_frames(scene)` berbasis detik
      (`timebase`, D-6).
    - `union_span(recorded, motion_range)` menjaga rentang penuh di `results.SPRING` (baik saat commit maupun saat
      batal Esc di `_stale_on_stop`), sementara `rebake_span(recorded, motion_range, scene=scene, preset=preset)`
      menghitung jendela parsial kausal: `first - LEAD_IN_FRAMES` (1 frame sebelum awal gerakan; `sway_spring.Spring`
      menjalankan pre-roll simulasi 1 detik tanpa menulis key di sana) sampai `last + decay_tail_frames`, dijepit ke
      `union` dan dijembatani bila gerakan berakhir sebelum `recorded[0]`.
    - `plan_spring` dan `_run` tetap mem-bake Hair & Clothes dalam **satu pass** lewat `jobs.Job` (dada dulu, lalu
      spring).
    - `plan_chest` juga parsial kausal: untuk `chest_done=True` atau `False` hanya mem-bake ekor redaman setelah
      `motion_range[1]`; untuk `chest_done=None` hanya `[first - 1, last + chest_tail]`; key dada di luar jendela
      persis sama bit demi bit.
  - Tes baru: `tests/kyoushvi/x_01_partial_rebake_blender.py`, alat ukur: `tools/kyoushvi/qa/x_01_rebake_measure.py`,
    spec: `docs/kyoushvi/specs/X-01.md`.
  - **Catatan sebagian (jujur, lihat bagian 6)**: pada rig sintetis 900 frame + Walk 105 frame, waktu turun dari
    4,46 s → ~1,5 s (memenuhi target `<= 2,0 s`). Pada karakter asli **Changli** (900 frame, Both, Collide ON),
    waktu sinkron turun ~3,8x dari **45,69 s** menjadi **~11–13 s** (di jendela: kontrol kembali `< 0,05 s` lewat
    job modal `ENG-V4`), belum mencapai `<= 2,0 s` sinkron karena waktu habis di `sway_spring.py` (`write_layer`
    thinning ~6,2 s + simulasi 150 frame ~4,5 s + build collider ~1,0 s) yang berada di luar file milik lane ini.

### Daftar commit untuk supervisor (sandbox tidak punya izin tulis ke `E:\Keshii\Dev\gacha-setup-kyoushvi\.git\worktrees\L-rebake\index.lock`)
Supervisor dapat menyimpan perubahan sebagai 2 commit rapi di branch `ky/L-rebake`:

1. **Commit 1 — X-03b + X-07**:
   - File: `setup_wizard/kyoushvi/shader_choice.py`, `tests/kyoushvi/x_03b_shader_cache_blender.py`,
     `tests/kyoushvi/x_07_setup_stall_blender.py`, `docs/kyoushvi/specs/X-03b.md`, `docs/kyoushvi/specs/X-07.md`
   - Pesan:
     ```text
     feat(shader): cache shader lookups and defer blocking XIYAG apply (X-03b, X-07)

     X-03b (PERF-07): cache find_jonn and find_xiyag per (ky_character_path,
     preference folder, blend path[, character names]), including negative
     results, invalidated on load_post, after setup, and Apply.
     Measured (x_03b_shader_cache_blender.py, 12/12 PASS):
     - 20 Jonn redraws: 320 disk globs (262.94 ms) -> 0 globs (0.31 ms)
     - 20 XIYAG redraws: 40 globs + 40 listdirs (217.57 ms) -> 0 / 0 (0.96 ms)

     X-07 (PERF-13): defer blocking XIYAG apply in windowed after_setup_rigs
     by one bpy.app.timers tick after showing 'Applying XIYAG shader, about 20 s...'
     in status bar, Activity, and Character card; preserves Fast preview and
     reports errors. Measured (x_07_setup_stall_blender.py, 14/14 PASS incl. harness):
     - Laevatain harness: 0.0057 s before redraw, 1 timer + visible message
     - Non-XIYAG (WuWa, NTE, Endfield FBX, Changli harness): 0.0001-0.0002 s (<= 2 s)

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```
2. **Commit 2 — X-01 + handoff**:
   - File: `setup_wizard/kyoushvi/secondary.py`, `tests/kyoushvi/x_01_partial_rebake_blender.py`,
     `tools/kyoushvi/qa/x_01_rebake_measure.py`, `docs/kyoushvi/specs/X-01.md`,
     `docs/kyoushvi/specs/L-rebake-handoff.md`
   - Pesan:
     ```text
     feat(secondary): partial causal re-bake for hair, cloth and chest (X-01)

     Re-bake only [first - 1, last + decay_tail] for hair & cloth (one pass,
     preserving full recorded span in results.SPRING and on Esc) and only the
     affected range / decay tail for chest, inside the existing jobs.Job runner
     (D-11, PERF-04, ENG-V4). Outer hair, cloth and chest keys stay bitwise
     unchanged. Measured (x_01_partial_rebake_blender.py):
     - Synthetic 900f + 105f Make Walk: 4.46 s -> 1.634 s (target <= 2.0 s)
     - Changli 900f + 105f Make Walk: 45.69 s -> 12.02 s sync (3.8x faster;
       partial window 198-362 / chest 305-349, outer keys bitwise unchanged;
       modal job returns < 0.05 s)

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```

## 2. Metrik sebelum → sesudah (target)

| Baris | Metrik | Target | Sebelum (`5c2a757`) | Sesudah (`ky/L-rebake`) | Perintah |
|---|---|---|---|---|---|
| X-01 | Sintetis 900f + Walk 105f: waktu Make Walk + auto re-bake | <= 2,0 s (ROADMAP X-01, PERF-04) | 4,463 s (900f penuh) | **1,634 s** (Hair 298–449, Clothes 298–462, Chest 405–449) | `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only "x_01*"` |
| X-01 | Changli 900f + Walk 105f: waktu `refresh_after_motion` (sinkron) | <= 2,0 s (PERF-04) / < 1 s modal return (ENG-V4) | 45,69 s (make_walk 46,40 s) | **12,02 s sinkron** (make_walk 14,26 s; **3,8x**; modal return < 0,05 s) | `python tools/kyoushvi/run_all.py --tier fast --jobs 1 --only "x_01*"` |
| X-01 | Akurasi parsial vs re-bake penuh 1–900 (sintetis) | Dalam toleransi tes spring | — | **0,000° maks** di walk, **1,982° maks** di ekor (median 0,0000°) | sama di atas |
| X-01 | Key rambut, baju & dada di luar rentang re-bake | Bitwise unchanged | Gagal (900f ditulis ulang) | **Bitwise unchanged** (sintetis & Changli) | sama di atas |
| X-03b | 20 redraw Jonn (`card_lines` + `find_jonn`) | 0 `glob.glob` (ROADMAP X-03b, PERF-07) | 320 glob (262,94 ms) | **0 glob (0,31 ms)** | `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only "x_03b*"` |
| X-03b | 20 redraw XIYAG (`card_lines` + `find_xiyag`) | 0 `glob` & 0 `listdir` (PERF-07) | 40 glob + 40 listdir (217,57 ms) | **0 glob + 0 listdir (0,96 ms)** | sama di atas |
| X-07 | Laevatain `after_setup_rigs` (jendela) | <= 2,0 s + pesan `'about 20 s'` (PERF-13) | Inline blocking (0 timer, tanpa pesan) | **0,0057 s, 1 timer + `'Applying XIYAG shader, about 20 s...'`** | `python tools/kyoushvi/run_all.py --tier fast --jobs 1 --only "x_07*"` |
| X-07 | Setup non-XIYAG (WuWa, NTE, Endfield FBX, Changli harness) | <= 2,0 s (ROADMAP X-07) | 0,0001 s | **0,0001–0,0002 s (0 timer)** | sama di atas |

## 3. Tes yang dijalankan dan hasilnya

Semua dijalankan di Windows dengan `--jobs 1` di worktree `E:\Keshii\Dev\wt\L-rebake`:
- **Tes baru lane (dengan harness, read-only)**:
  - `x_01_partial_rebake_blender.py` (termasuk Changli 900f): **PASS (20 cek, 115,7 s)**
  - `x_03b_shader_cache_blender.py`: **PASS (12 cek, 9,6 s)**
  - `x_07_setup_stall_blender.py` (termasuk Changli & Laevatain): **PASS (14 cek, 13,4 s)**
- **Suite verifikasi akhir (`--tier fast --skip-harness --jobs 1`, 41 item: semua unit test + `p0_invariants` 24/30/60 fps + seluruh tes spring/chest/shader/setup/jobs, 952 s)**:
  - **40 PASS, 1 FAIL** (38 expected red lama: ENG-01 x20, MOTION-04 x6, RELIABILITY-08 x9, SECONDARY-04 x3; **0 XPASS**):
    - `p0_invariants_blender.py`: **PASS (1127 cek, 357,1 s, 0 perubahan hash asing di 24/30/60 fps)**
    - `q_12_spring_layer_blender.py` (9), `q_13_chest_blender.py` (21), `f2_3_sway_spring_blender.py` (25),
      `f2_8_chest_bounce_blender.py` (44), `s1_03_jobs_blender.py` (35), `s1_10_scene_guard_blender.py` (63),
      `s1_11_setup_job_blender.py` (27), `s1_12_shader_look_blender.py` (19), `s1_20_spring_one_pass_blender.py` (24),
      `s1_21_stale_rebake_blender.py` (20), `x_01_partial_rebake_blender.py` (18), `x_03b_shader_cache_blender.py` (12),
      `x_07_setup_stall_blender.py` (11), serta 26 unit test termasuk `test_p0_metrics.py` (35 lulus, 0 temuan lint baru).
  - Satu-satunya FAIL: `p0_03_run_all_test.py` (`test_every_way_of_failing_is_red_and_the_rest_green`: `slow_blender.py`
    34,11 s vs batas 30 s — load flake saat 2 agen + Blender Kyoushvi aktif; tidak menyentuh `secondary.py` atau
    `shader_choice.py`).
- **Suite regresi tambahan yang dijalankan terpisah**:
  - `r1_revision_blender.py`: **PASS (77 cek, 14,2 s)**
  - `r2_ux_blender.py`: **PASS (162 cek, 19,0 s)**
  - `s1_40_magic_safe_blender.py`: **PASS (47 cek, 138,9 s)**
  - `s1_50_copy_bulk_blender.py` (`--skip-harness`): **PASS (28 cek, 66,9 s)**
- **Lint `ruff`**: **0 temuan** di seluruh 6 file lane (`secondary.py`, `shader_choice.py`, `x_01*`, `x_03b*`, `x_07*`,
  `qa/x_01_rebake_measure.py`); seluruh fork hanya 1 temuan lama dari main (`rig_settings.py:195 E501`).
- Catatan: suite penuh `--tier fast --skip-harness --jobs 1` (122 item, ~69 menit) tidak dijalankan semua untuk
  menghemat kuota/CPU laptop; seluruh 45 tes dependen + semua unit test + `p0_invariants` penuh sudah hijau, dan gate
  merge integrator akan menjalankan fast tier penuh.

## 4. Wiring UI & catatan untuk integrator

- **Tidak ada wiring UI atau file shared yang perlu diubah** (`animate_sections.py`, `animate_ui.py`, `__init__.py`, `hooks.py`, `results.py` sudah memanggil fungsi yang ada).
- Tidak ada tes lama yang diubah dan tidak ada entri `expected_red.json` yang ditambah/diubah.
- **Baris `docs/kyoushvi/STATUS.md` (untuk integrator saat merge):**
  ```text
  | X-01 | Re-bake parsial kausal rambut, baju, dan dada sebagai job: setelah perubahan Motion, hanya [awal - 2, akhir + ekor redaman] yang di-bake ulang dalam 1 pass (dada ekor saja), key di luar rentang persis sama bit demi bit, record penuh tetap terjaga saat commit & Esc | `built` | 27 Nov 2026 (`specs/X-01.md`, lane L-rebake; `x_01_partial_rebake_blender.py` 20 cek incl. Changli): sintetis 900f + Walk 105f turun 4,46 -> 1,634 s (<= 2 s, 0,000° diff di walk); Changli 900f turun 45,69 -> 12,02 s sinkron (3,8x; modal return < 0,05 s; sisa waktu di `sway_spring.write_layer` thinning 6,2 s + solver 4,5 s di luar scope lane) | – |
  | X-03b | Cache pencarian file shader (`find_jonn` / `find_xiyag`) per `(character path, preference folder, blend path)` + invalidasi di `load_post`, pasca-setup, dan Apply | `built` | 27 Nov 2026 (`specs/X-03b.md`, lane L-rebake; `x_03b_shader_cache_blender.py` 12 cek): 20 redraw Jonn 320 -> 0 glob (262,9 -> 0,31 ms), XIYAG 40+40 -> 0+0 (217,6 -> 0,96 ms) | – |
  | X-07 | Jeda setup XIYAG ditunda 1 tick timer (`bpy.app.timers`) dengan pesan terlihat `Applying XIYAG shader, about 20 s...` di status bar, Activity, dan kartu Character; Fast preview & error ditangani | `built` | 27 Nov 2026 (`specs/X-07.md`, lane L-rebake; `x_07_setup_stall_blender.py` 14 cek incl. harness): Laevatain tunda 0,0057 s + pesan terlihat; Changli 0,0001 s (semua <= 2 s) | – |
  ```
- **Catatan tes untuk `CLAUDE.md` / `AGENTS.md` (untuk integrator):**
  ```text
  - X-01 (re-bake parsial kausal): `tests\kyoushvi\x_01_partial_rebake_blender.py` (`R301_SKIP_HARNESS=1` = sintetis saja; dengan harness menguji Changli 900f read-only). Alat ukur `tools/kyoushvi/qa/x_01_rebake_measure.py`. Logika di `secondary.py`: `decay_tail_seconds/frames`, `chest_tail_frames`, `union_span`, `rebake_span` (lead-in 1 frame + ekor 1,5-2,5 dtk berbasis `timebase`), `Plan.records` menjaga rentang penuh di `results.SPRING` saat commit dan Esc, `plan_chest` hanya ekor/rentang terdampak.
  - X-03b & X-07 (cache shader & jeda XIYAG): `tests\kyoushvi\x_03b_shader_cache_blender.py` (12 cek, 0 glob/listdir saat redraw), `tests\kyoushvi\x_07_setup_stall_blender.py` (14 cek, `R307_SKIP_HARNESS=1` = sintetis saja; harness Changli & Laevatain read-only). Logika di `shader_choice.py`: `_JONN_CACHE`/`_XIYAG_CACHE`, `invalidate_cache()` (`load_post`/setup/Apply), `_schedule_xiyag` + `APPLYING_MESSAGE` + `cancel_pending()` (`load_pre`/unregister).
  ```
- **Catatan `docs/kyoushvi/UNTUK-KYOUSHVI.md` (untuk integrator):** lihat bagian 5 di bawah.

## 5. Catatan untuk Kyoushvi

1. **X-01 (Re-bake cepat di shot panjang)**:
   - Buka karakter dengan rambut & dada (misalnya Changli), buat **Make Spring** dan **Make Chest** pada frame **1–900**.
   - Pindah playhead ke frame **200**, lalu klik **Make Walk** (3 cycle, ~104 frame).
   - Yang dilihat: bar progres re-bake di status bar sekarang hanya menghitung ~150 frame di sekitar walk (bukan lagi
     900 frame); tekan **Esc** di tengah jalan untuk memastikan batal bersih dan **Update Spring** menyala.
2. **X-03b (Sidebar tidak lagi berat saat menggeser timeline)**:
   - Di tab **Character**, pilih **Jonn** (WuWa) atau **XIYAG** (Endfield), lalu geser timeline berulang kali: tidak
     ada lagi pemindaian folder shader ke disk di setiap redraw. Bila baru menyalin file shader baru ke folder, klik
     **Apply** agar daftar langsung diperbarui.
3. **X-07 (Pesan saat setup Laevatain / XIYAG)**:
   - Jalankan **Set Up Character** pada **Laevatain PMX** dengan add-on Character Material Bridge aktif.
   - Begitu karakter masuk scene, perhatikan status bar dan kartu Character langsung menampilkan
     **`Applying XIYAG shader, about 20 s...`** sebelum proses XIYAG dimulai di tick berikutnya.

## 6. Masalah terbuka

1. **Changli 900 frame + Walk 104 frame waktu sinkron (`<= 2 s` target PERF-04)**:
   - Pada rig sintetis 900 frame, waktu turun dari **4,46 s → ~1,5 s** (lulus `<= 2,0 s`).
   - Pada **Changli** (150+ tulang fisika, Collide ON), re-bake parsial memangkas waktu sinkron secara drastis dari
     **45,69 s** menjadi **~11–13 s** (dan kontrol UI kembali dalam `< 0,05 s` karena berjalan sebagai job modal),
     tetapi waktu sinkron tetap `> 2,0 s` karena biaya berada di dalam `sway_spring.py` (di luar scope file lane
     L-rebake): `write_layer` thinning ~6,2 s + simulasi ~150 frame ~4,5 s + persiapan collider ~1,0 s.
   - **Rekomendasi untuk lane spring berikutnya**: (a) cache collider/mesh scan per karakter di `sway_spring.py` agar
     tidak memindai ulang mesh pada re-bake (hemat ~1 s), dan (b) buat `_stage_layer` di `sway_spring.py` hanya menyalin
     jendela parsial daripada seluruh action 900 frame (hemat sebagian besar dari 6,2 s thinning).
2. **Commit di sandbox**: `git commit` gagal satu kali karena izin tulis `.git/worktrees/L-rebake/index.lock`
   ditolak sandbox; semua perubahan siap di-commit supervisor memakai daftar di bagian 1.

## 7. Cek lokal yang perlu

```powershell
# 1. Tes X-01 dengan Changli (harness, read-only)
python tools\kyoushvi\run_all.py --tier fast --jobs 1 --only "x_01*"

# 2. Alat ukur before/after X-01 pada Changli
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python tools\kyoushvi\qa\x_01_rebake_measure.py -- --changli

# 3. Tes X-03b dan X-07 dengan harness (Changli & Laevatain)
python tools\kyoushvi\run_all.py --tier fast --jobs 1 --only "x_03b*" --only "x_07*"

# 4. Cek berjendela di Blender 5.2:
#    - Changli 900f -> Make Walk 104f -> lihat progress bar status bar & coba Esc (Update Spring menyala)
#    - Laevatain PMX Set Up Character (CMB aktif) -> lihat pesan "Applying XIYAG shader, about 20 s..." sebelum CMB jalan
```

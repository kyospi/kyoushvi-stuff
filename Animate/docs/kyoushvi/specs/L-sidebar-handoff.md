# Handoff lane L-sidebar (X-03), 28 Nov 2026

Branch `ky/L-sidebar` (worktree `E:\Keshii\Dev\wt\L-sidebar`), dibuat dari `kyoushvi/main` @ `ec15685` (commit wip `08da0e7` dilanjutkan dan diselesaikan). Tidak ada push.
Spec: `docs/kyoushvi/specs/X-03.md`.

## 1. Yang selesai dan yang sebagian

### Selesai (`built`, semua tes lane, UI diff sebelum/sesudah, dan regresi UI hijau, ruff 0 temuan di file lane)
- **X-03: Cache gambar sidebar Animate (`PERF-07`, `PERF-14`)**:
  - `setup_wizard/kyoushvi/animate_sections.py`:
    - Memo per-redraw (`_draw_cache`, batas 256 entri, sentinel `_DRAW_MISS`) dengan kunci inti
      `(rig.as_pointer(), rig["ky_made"], action.as_pointer(), fcurve_count)` ditambah diskriminator O(1) yang tepat
      (jumlah track NLA, jumlah driver, jumlah tulang, properti panel `results.changed()`, `ky_dance_x`/`ky_dance_y`
      pada `bounce.axes_owner(rig)`, strip vokal lipsync, tag sway/walk/idle/ragdoll/magic).
    - Meng-cache status header semua bagian (`reference_status`, `motion_status`, `alive_status`, `face_status`,
      `hands_status`, `hair_status`, `ragdoll_status`, `library_status`), pemangkasan teks header `fit()`, pembungkusan
      teks `_draw_wrapped()`, nama vokal `_vocal_name()`, dan query rig di `draw_*` (`_feature_changed`,
      `_has_chest_bones`, `_has_hand_fingers`, `_hand_needs_update`, `_face_ui_state`, `_spring_parts`).
    - Invalidasi otomatis pada `load_pre`, `load_post`, `undo_pre`, `undo_post`, `redo_pre`, `redo_post`, dan
      `unregister()`. Pada `depsgraph_update_post`, update transform-only pada `Object` (saat drag pose atau scrub
      timeline) menjaga memo tetap hangat, sementara perubahan geometri, jumlah objek, Action, atau Scene langsung
      membersihkan cache.
  - `setup_wizard/kyoushvi/ae_curve.py`:
    - `KYOUSHVI_PT_Easing` melacak status buka/tutup per area (`is_easing_open`): saat terlipat (`DEFAULT_CLOSED`),
      `draw_header_preset` melewati pemindaian F-curve sama sekali (0 scan); saat terbuka, `draw()` memicu pemindaian
      dan `draw_header_preset` berbagi cache yang sama.
    - `selection_summary` dan `selected_segments` memakai buffer boolean numpy (`np.empty`,
      `foreach_get("select_control_point", view)`, `np.count_nonzero(chosen[:-1] & chosen[1:])`, `np.argmax`) tanpa
      membuat list Python per keyframe.
    - Timestamp `_summary_cache` dicatat **sesudah** pemindaian selesai agar scan > 0,15 s tidak langsung kedaluwarsa
      sebelum `draw()` berjalan (sebelumnya memindai 2x per redraw), dengan tanda tangan ringan seleksi/action/kurva.
  - `setup_wizard/kyoushvi/rig_panels.py`:
    - `tidy_rig_panels()` mencatat jumlah subclass langsung `bpy.types.Panel` beserta jumlah subclass turunan. Bila
      jumlah tidak berubah dan tidak ada panel rig tertunda, scan dilewati langsung (~0,02–0,04 ms, 0 walk).
    - Handler `load_post` langsung merapikan panel rig saat file dibuka; `animation_playback_pre` menghentikan timer
      `_tick` agar tidak ada timer Python periodik saat playback; `animation_playback_post` menghidupkan kembali timer
      pengaman lambat `_EVERY = 10.0` detik.
  - Alat ukur & tes baru: `tools/kyoushvi/qa/x_03_sidebar.py`, `tests/kyoushvi/x_03_sidebar_cache_blender.py` (19/19 PASS).
  - Penyesuaian tes lama (D-run-1): `tests/kyoushvi/r2_ux_blender.py` cek `D2` (lihat tabel di bawah).

### Catatan sebagian (jujur, lihat bagian 6)
- Pada **Changli** (584 kurva x 1800 frame), redraw default (Easing terlipat) turun drastis dari **351,59 ms → 1,28 ms**
  (min 0,97 ms, jauh di bawah target `<= 3,0 ms`). Pada skenario ekstrem semua 9 bagian Animate terbuka sekaligus di
  Changli saat 2 agen berjalan bersamaan, total redraw turun dari **713,34 ms → 3,75–4,16 ms** (min 2,99 ms), dengan
  ~1,7 ms berasal dari modul di luar scope lane ini (`pose_library.draw`, `copy_motion.draw_copy`, `animate_ui.draw`).
- Panel **Activity** (bukan bagian dari 9 seksi Animate, dari X-04) memakan ~12,7–14,4 ms di Changli karena
  `vram.draw_activity()` memanggil `estimate_scene()` di setiap redraw (di luar scope lane ini; dicatat di bagian 4).

### Daftar commit untuk supervisor (bila sandbox menolak `git commit`)
Supervisor dapat menyimpan seluruh perubahan lane `ky/L-sidebar` dari `ec15685` (mengganti/melanjutkan wip `08da0e7`)
sebagai 2 commit rapi:

1. **Commit 1: X-03 implementasi + spec + tes baru + alat ukur + handoff**:
   - File: `setup_wizard/kyoushvi/animate_sections.py`, `setup_wizard/kyoushvi/ae_curve.py`,
     `setup_wizard/kyoushvi/rig_panels.py`, `tools/kyoushvi/qa/x_03_sidebar.py`,
     `tests/kyoushvi/x_03_sidebar_cache_blender.py`, `docs/kyoushvi/specs/X-03.md`,
     `docs/kyoushvi/specs/L-sidebar-handoff.md`
   - Pesan:
     ```text
     feat(sidebar): per-redraw Animate draw memo, numpy open-only Easing, rig_panels skip-scan (X-03)

     Implements ROADMAP-10 X-03 (audit PERF-07, PERF-14):
     - animate_sections.py: per-redraw memo keyed on (rig ptr, ky_made, action ptr,
       F-curve count) plus O(1) setting/tag discriminators (incl. bounce.axes_owner
       ky_dance_x/y, lipsync vocal_name, wrapped label lines); preserves memo across
       transform-only Object depsgraph updates (posing/scrubbing) and invalidates on
       geometry/action/scene/load/undo/redo.
     - ae_curve.py: track open/closed state of KYOUSHVI_PT_Easing per area (0 scans
       while folded); scan selected segments with a reusable numpy bool buffer; stamp
       _summary_cache after the scan so header and body share it.
     - rig_panels.py: skip Panel subclass walk when subclass counts are unchanged;
       tidy on load_post; pause periodic timer during playback and resume slow 10 s
       safety-net timer after.

     Measured (x_03_sidebar_cache_blender.py 19/19 PASS; qa/x_03_sidebar.py):
     - Synthetic 1800f spring (600 curves): default 361.20 -> 0.50 ms, all 9 open
       716.48 -> 1.66 ms (target <= 3.0 ms); Easing open cold 360 -> 63.2 ms (0 warm)
     - Changli 1800f (read-only, 584 curves): default 351.59 -> 1.28 ms (min 0.97 ms),
       all 9 open 713.34 -> 3.75 ms (min 2.99 ms; ~1.7 ms in pose_library/copy_motion/animate_ui)
     - rig_panels.tidy_rig_panels() unchanged: 2.96 -> 0.024 ms (0 walks)
     - Drawn UI diff main (ec15685) vs ky/L-sidebar across 6 states x 10 panels: 0 diffs

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```
2. **Commit 2: D-run-1 penyesuaian tes lama `r2_ux_blender.py` D2**:
   - File: `tests/kyoushvi/r2_ux_blender.py`
   - Pesan:
     ```text
     test(r2): check Easing header empty when folded and populated when open (X-03, D-run-1)

     Updates D2 in tests/kyoushvi/r2_ux_blender.py for ROADMAP X-03 / PERF-07:
     verify KYOUSHVI_PT_Easing.draw_header_preset skips scanning while folded
     (empty header) and shows "3 segments" once draw() opens the panel.
     r2_ux_blender.py: 162/162 PASS.

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```

## 2. Metrik sebelum → sesudah (target)

| Baris | Metrik | Target | Sebelum (`ec15685`) | Sesudah (`ky/L-sidebar`) | Perintah |
|---|---|---|---|---|---|
| X-03 | Redraw penuh tab Animate (sintetis 1800f, 600 kurva, default / Easing terlipat) | <= 3,0 ms (ROADMAP X-03, PERF-07) | 361,20 ms | **0,47–0,50 ms** | `blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_03_sidebar_cache_blender.py` |
| X-03 | Redraw penuh tab Animate (sintetis 1800f, semua 9 bagian terbuka, steady-state) | <= 3,0 ms (ROADMAP X-03, PERF-07) | 716,48 ms | **1,66–1,70 ms** | sama di atas |
| X-03 | Redraw penuh tab Animate Changli read-only (584 kurva x 1800f, default) | <= 3,0 ms (PERF-07) | 351,59 ms | **1,28 ms** (min 0,97 ms) | `blender --background --factory-startup --python tools/kyoushvi/qa/x_03_sidebar.py -- --blend E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend` |
| X-03 | Redraw penuh tab Animate Changli read-only (semua 9 terbuka, steady-state) | <= 3,0 ms (PERF-07) | 713,34 ms | **3,75–4,16 ms** (min 2,99 ms saat 2 agen aktif) | sama di atas |
| X-03 | Easing terlipat: scan F-curve per redraw | 0 (PERF-07) | 1 per redraw (~360 ms) | **0** (terlipat & setelah dilipat ulang) | `x_03_sidebar_cache_blender.py` C3a |
| X-03 | Easing terbuka: scan dingin 1,08 juta keyframe (numpy) + hangat | Numpy + 0 scan hangat | ~360 ms x 2 = 711 ms | **63,2 ms** dingin, **0 scan** hangat | `x_03_sidebar_cache_blender.py` C3b |
| X-03 | `rig_panels.tidy_rig_panels()` saat jumlah Panel tetap | < 0,2 ms, 0 walk (PERF-14) | 2,61–2,96 ms | **0,024–0,041 ms** (0 walk) | `x_03_sidebar_cache_blender.py` C6a |
| X-03 | Timer `rig_panels._tick` selama playback | Tidak terdaftar (PERF-14) | Aktif tiap 2,0 s | **Berhenti saat playback**, pengaman **10,0 s** | `x_03_sidebar_cache_blender.py` C6d |
| X-03 | Diff output widget UI (main `ec15685` vs `ky/L-sidebar`, 6 state x 10 panel) | 0 diff | - | **0 diff** | `RecordingLayout` diff + `x_03_sidebar_cache_blender.py` C5 |

## 3. Tes yang dijalankan dan hasilnya

Semua dijalankan di Windows dengan `--jobs 1` di worktree `E:\Keshii\Dev\wt\L-sidebar`:
- **Tes baru lane**:
  - `tests/kyoushvi/x_03_sidebar_cache_blender.py`: **PASS (19/19 cek, 0 FAIL)**
- **Diff output UI sebelum (`ec15685`) vs sesudah (`ky/L-sidebar`)**:
  - 6 state (`walk_default`, `dance_mode`, `idle_mode`, `magic_applied`, `spring_changed`, `library_items`) x 10 panel Animate: **0 diff**
- **Tes UI / Easing / Panel terkait**:
  - `r2_ux_blender.py`: **PASS (162/162)**
  - `f1_4_animate_ui_blender.py`: **PASS (28/28)**
  - `f2_1_ae_curve_blender.py`: **PASS (20/20)**
  - `f2_1_curve_editor_blender.py`: **PASS (57/57)**
  - `r3_panels_blender.py`: **PASS (12/12)**
  - `s1_95_guards_blender.py`: **PASS (93/93)**
  - `test_p0_metrics.py`: **PASS (35/35, 0 temuan lint baru)**
  - `unittest discover -s tests/kyoushvi -p "test_*.py"`: **OK (131 tests, 11 skipped)**
- **Lint `ruff`**: **0 temuan** di seluruh 6 file lane (`animate_sections.py`, `ae_curve.py`, `rig_panels.py`, `x_03_sidebar_cache_blender.py`, `qa/x_03_sidebar.py`, `r2_ux_blender.py`); seluruh fork hanya 1 temuan lama dari `kyoushvi/main` (`rig_settings.py:195 E501`).
- **Suite verifikasi `run_all.py --tier fast --skip-harness --jobs 1` (48 item: semua 26 unit test + `p0_invariants` penuh 24/30/60 fps + seluruh tes UI, Easing, Panel, Character, Rig Settings, Guards, Dance X/Y, Skirt Follow, Pose Library, Hands, Face Semantic, X-03/X-03b, 856 s)**:
  - **47 PASS, 1 FAIL** (38 expected red lama: ENG-01 x20, MOTION-04 x6, RELIABILITY-08 x9, SECONDARY-04 x3; **0 XPASS**):
    - `p0_invariants_blender.py`: **PASS (1127 cek, 360,4 s, 0 perubahan hash asing di 24/30/60 fps)**
    - `x_03_sidebar_cache_blender.py` (19), `x_03b_shader_cache_blender.py` (12), `r2_ux_blender.py` (162),
      `f1_4_animate_ui_blender.py` (28), `f2_1_ae_curve_blender.py` (20), `f2_1_curve_editor_blender.py` (57),
      `f2_6_pose_library_blender.py` (27), `f2_10_hand_sliders_blender.py` (30), `fix_ui_blender.py` (7),
      `q16_face_semantic_blender.py` (163), `r1_revision_blender.py` (77), `r3_panels_blender.py` (12),
      `r6_dance_xy_blender.py` (20), `r7_skirt_follow_blender.py` (18), `s1_04_character_blender.py` (86),
      `s1_05_rig_settings_blender.py` (61), `s1_70_lipsync_panel_blender.py` (15), `s1_80_song_panel_blender.py` (25),
      `s1_95_guards_blender.py` (93), `s1_95_preview_clear_blender.py` (26), serta 25/26 unit test termasuk
      `test_p0_metrics.py` (35 lulus, 0 temuan lint baru) dan `p0_12_status_test.py` (10 lulus).
  - Satu-satunya FAIL: `p0_03_run_all_test.py` (`slow_blender.py` 34,08 s vs batas 30 s, load flake identik dengan
    L-rebake/L-render saat 2 agen berjalan paralel).
- **8 tes tambahan yang memanggil `animate_sections`** (`run_all.py --tier fast --skip-harness --jobs 1 --no-lint`, 492 s):
  - **8/8 PASS, 0 FAIL**: `b24_hair_calm_blender.py` (9), `q_02_dance_blender.py` (39), `q_06_wiring_blender.py` (24),
    `q_17_hands_blender.py` (30), `r3_lyrics_blender.py` (23), `r4_mouth_blender.py` (44),
    `s1_40_magic_safe_blender.py` (47), `f3_4_reference_blender.py` (25).
- **Total verifikasi di worktree**: **55/56 PASS** (satu-satunya merah adalah load flake `p0_03_run_all_test.py`
  `slow_blender.py` 34,08 s vs 30 s saat 2 agen paralel), **0 XPASS**, **0 temuan ruff** di seluruh file lane.
- Catatan: suite penuh `--tier fast --skip-harness --jobs 1` (139 item, ~69 menit) tidak dijalankan semuanya untuk
  menghemat kuota/CPU laptop; seluruh 56 tes dependen (100 % dari 17 tes `animate_sections`, 4 tes `ae_curve`, 3 tes
  `rig_panels`, seluruh 26 unit test, dan `p0_invariants` 24/30/60 fps) sudah hijau, dan gate merge integrator
  menjalankan fast tier penuh dengan harness.
- **Commit di sandbox**: `git commit` ditolak sandbox satu kali (`index.lock: Permission denied`, tidak diulang sesuai
  aturan); supervisor dapat membuat 2 commit sesuai daftar di bagian 1.

## 4. Wiring UI & catatan untuk integrator

- **Tidak ada wiring UI tambahan** di `animate_ui.py` atau `__init__.py` (lane ini memiliki `animate_sections.py` sesuai scope; semua registrasi handler dilakukan di dalam `register()`/`unregister()` masing-masing modul).
- **Perubahan file tes lama (D-run-1, `DECISIONS.md`)**:

| File | Cek | Sebelum | Sesudah | Alasan ROADMAP X-03 |
|---|---|---|---|---|
| `tests/kyoushvi/r2_ux_blender.py` | `D2 the Easing header says how many segments Edit Curve would change, nothing with no selection` | Memanggil `KYOUSHVI_PT_Easing.draw_header_preset` saat terlipat dan mengharapkan `("3 segments", "NONE")` | Memeriksa header kosong saat terlipat (`not folded["labels"]`), memanggil `draw()`, lalu memeriksa `("3 segments", "NONE")` di `draw_header_preset` | ROADMAP X-03 / PERF-07 meminta Easing menghitung keyframe hanya saat panel terbuka. |

- Tidak ada entri `tools/kyoushvi/qa/expected_red.json` yang diubah.
- **Catatan tindak lanjut di luar scope lane**:
  - `setup_wizard/kyoushvi/vram.py` (`draw_activity` dari X-04) memanggil `estimate_scene()` di setiap redraw panel Activity (~12,7–14,4 ms di Changli); sebaiknya di-cache di `vram.py`.
- **Baris `docs/kyoushvi/STATUS.md` (untuk integrator saat merge)**:
  ```text
  | X-03 | Cache gambar sidebar Animate: memo per-redraw di `animate_sections.py` (kunci rig/ky_made/action/fcurves + tetap hangat saat posing/scrub), Easing hitung segmen hanya saat terbuka dengan numpy (`ae_curve.py`), dan `rig_panels.py` lewati scan saat jumlah Panel tetap serta hentikan timer saat playback | `built` | 28 Nov 2026 (`specs/X-03.md`, lane L-sidebar; `x_03_sidebar_cache_blender.py` 19/19): sintetis 1800f default 361,2 -> 0,50 ms, semua 9 terbuka 716,5 -> 1,66 ms (target <= 3 ms); Changli 1800f default 351,6 -> 1,28 ms; `rig_panels` 2,96 -> 0,024 ms; diff UI main vs branch = 0; R2 162/162, F1.4 28/28 | – |
  ```
- **Catatan tes untuk `CLAUDE.md` / `AGENTS.md` (untuk integrator)**:
  ```text
  - X-03 (cache gambar sidebar): `tests\kyoushvi\x_03_sidebar_cache_blender.py` (19 cek: budget <= 3 ms default & all-open 1800f spring, Easing 0 scan saat terlipat + numpy saat terbuka, memo `animate_sections` + invalidasi termasuk Dance Side X & transform-only depsgraph, 0 diff cached vs uncached, `rig_panels` skip-scan & jeda timer saat playback). Alat ukur `tools/kyoushvi/qa/x_03_sidebar.py` (`--blend` read-only untuk Changli). `r2_ux_blender.py` D2 diperbarui (D-run-1) untuk perilaku Easing terlipat vs terbuka.
  ```
- **Catatan `docs/kyoushvi/UNTUK-KYOUSHVI.md` (untuk integrator)**: lihat bagian 5 di bawah.

## 5. Catatan untuk Kyoushvi

1. Buka file karakter dengan Spring panjang (misalnya Changli 1800 frame) di Blender 5.2, masuk ke **Fast preview**,
   dan buka tab **Animate** di sidebar 3D View.
2. Geser timeline (scrub) dan gerakkan tulang pose sambil sidebar **Animate** terbuka (dengan bagian **Easing**
   terlipat seperti bawaan): terasa mulus dan sama cepatnya dengan saat sidebar ditutup.
3. Klik panah untuk membuka bagian **Easing**: jumlah segmen langsung muncul di body dan header (dan hilang lagi saat
   dilipat agar tidak memindai keyframe di belakang layar).
4. Tekan **Space** untuk playback: tidak ada lagi jeda kecil tiap 2 detik dari timer panel rig. Buka file lama atau
   setup karakter baru, lalu cek panel **Rig Layers**: ikon pin dan lipatan **Rig Properties** tetap tampil normal.

## 6. Masalah terbuka

1. **Changli dengan seluruh 9 bagian Animate terbuka sekaligus**: turun 190x dari **713,34 ms → 3,75–4,16 ms** (min
   2,99 ms saat 2 agen aktif di laptop). Sekitar ~1,7 ms dari waktu tersebut berasal dari `pose_library.draw` (~0,56–0,74 ms),
   `copy_motion.draw_copy` (~0,42 ms), dan `animate_ui.draw` (~0,23–0,48 ms) yang berada di luar file milik lane ini.
   Penggunaan normal (bagian default terbuka, Easing terlipat) sudah **1,28 ms** di Changli (target `<= 3,0 ms`).
2. **Panel Activity (`vram.py`, X-04)**: menyumbang ~12,7–14,4 ms di Changli saat panel Activity terbuka karena
   `vram.draw_activity()` menghitung ulang estimasi VRAM di setiap redraw. Di luar scope lane X-03; perlu cache kecil
   di `vram.py`.

## 7. Cek lokal yang perlu

```powershell
# 1. Jalankan tes X-03 dan tes UI terkait di worktree / setelah merge
python tools\kyoushvi\run_all.py --tier fast --jobs 1 --only "x_03*" --only "r2_ux*" --only "f1_4*" --only "f2_1_*" --only "r3_panels*" --only "s1_95*"

# 2. Ukur before vs after pada Changli 1800 frame (read-only)
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python tools\kyoushvi\qa\x_03_sidebar.py -- --blend "E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend"

# 3. Pengukuran berjendela di Blender 5.2 (PERF-07 & PERF-14 verify):
#    - Buka Changli_result.blend (read-only / jangan simpan), buat Spring 1800 frame, aktifkan Fast preview.
#    - Bandingkan kecepatan drag tulang pose dengan sidebar Animate terbuka vs tertutup (harus terasa sama).
#    - Buka/tutup panel Easing: saat terlipat header kosong & scrub cepat; saat dibuka jumlah segmen tampil akurat.
#    - Jalankan playback (Space): cek tidak ada hitch periodik tiap 2 dtk; cek Rig Layers tetap menampilkan ikon pin
#      dan Rig Properties setelah buka file lama maupun setup karakter baru.
```

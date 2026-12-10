# Handoff lane L-drawcost (X-04 cache & X-03 sisa), 28 Nov 2026

Branch `ky/L-drawcost` (worktree `E:\Keshii\Dev\wt\L-drawcost`), dibuat dari `kyoushvi/main` @ `7a46aa9`. Tidak ada push.
Spec: `docs/kyoushvi/specs/X-04.md`, `docs/kyoushvi/specs/X-03.md`.

## 1. Yang selesai dan yang sebagian

### Selesai (`built`, semua target Changli & sintetis terpenuhi, 0 diff UI terhadap `kyoushvi/main`, ruff 0 temuan di file lane)
1. **X-04 cache (`setup_wizard/kyoushvi/vram.py`)**:
   - Menambahkan cache estimasi VRAM per scene (`_estimate_cache[scene.as_pointer()]`, batas 32 scene) dan memo
     pembungkusan teks Activity (`_wrap_cache`, batas 64 entri), plus API kontrol/statistik (`invalidate_cache`,
     `cache_stats`, `reset_cache_stats`, `set_cache`).
   - `_compute_estimate()` memanggil `image_dimensions()` sekali per gambar (sebelumnya 2x) dan `_format_status_line()`
     mencegah `draw_activity()`, `log_estimate()`, dan `KYOUSHVI_OT_CheckVram` menghitung estimasi dua kali per panggilan.
   - Invalidasi otomatis pada `load_pre`, `load_post`, `undo_pre`, `undo_post`, `redo_pre`, `redo_post`, update depsgraph
     non-transform (perubahan shading/geometri/material/gambar/scene/jumlah objek; update transform-only saat posing atau
     scrubbing tetap menjaga cache hangat), invalidasi eksplisit pada `apply_vram_mitigation`, `apply_laptop_safe`,
     `restore_laptop_safe`, `enforce_render_settings`, `log_estimate`, dan `KYOUSHVI_OT_CheckVram`, serta tanda tangan
     ringan per-scene (jumlah objek/material/gambar, shadow pool, status cap 1K & Laptop Safe, dan metadata ringan
     `bpy.data.images` tanpa decode piksel/baca disk).
   - Alat ukur & tes baru: `tools/kyoushvi/qa/x_04_vram_cache.py`, `tests/kyoushvi/x_04_vram_cache_blender.py` (13/13 PASS).
2. **X-03 sisa (`setup_wizard/kyoushvi/pose_library.py`, `copy_motion.py`, `animate_ui.py`)**:
   - `setup_wizard/kyoushvi/copy_motion.py` (fungsi draw saja + register/unregister handler): memo `draw_copy()` dengan
     kunci X-03 `(rig ptr, ky_made, action ptr, F-curve count)` + scene/jumlah objek/`ky_copy_source`/rentang frame,
     meng-cache hasil `pm.find_characters(scene)` dan teks ringkasan, serta memo `_draw_wrapped()` sehingga 0 scan
     `find_characters` dan 0 panggilan `activity.wrap` pada redraw berulang.
   - `setup_wizard/kyoushvi/pose_library.py` (fungsi draw saja + register/unregister handler): memo `draw()` dengan kunci
     X-03 + daftar `listing()`, melewatkan pembacaan RNA enum `scene.ky_library_item` saat pustaka kosong (menghilangkan
     callback `_item_choices` & warning RNA di setiap redraw), lookup O(1) `by_id` + cache `has_thumbs` dan teks masalah.
   - `setup_wizard/kyoushvi/animate_ui.py` (kode draw saja + register/unregister handler): memo `tab_shows()` / `_TabPanel.poll`
     (menghemat 8 dari 9 lookup `current_rig` per redraw), `_draw_fast_preview_toggle()` tanpa scan `pm.find_characters(scene)`
     setiap redraw, dan memo `draw_character_picker()` (multi-rig check).
   - Semua cache tetap hangat saat update depsgraph transform-only (posing/scrubbing) dan dibersihkan pada perubahan
     struktural/geometri, `load_*`, `undo_*`, `redo_*`, serta `unregister()`.
   - Tes baru: `tests/kyoushvi/x_03_drawcost_blender.py` (11/11 PASS).

### Daftar commit untuk supervisor (sandbox menolak `index.lock: Permission denied` pada 1 percobaan)
Supervisor dapat menyimpan perubahan `ky/L-drawcost` dari `7a46aa9` sebagai 2 commit rapi:

1. **Commit 1: X-04 cache di `vram.py` + tes + alat ukur + spec**:
   - File: `setup_wizard/kyoushvi/vram.py`, `tests/kyoushvi/x_04_vram_cache_blender.py`,
     `tools/kyoushvi/qa/x_04_vram_cache.py`, `docs/kyoushvi/specs/X-04.md`
   - Pesan:
     ```text
     perf(vram): cache per-scene VRAM estimate in Activity redraws (X-04)

     Caches vram.estimate_scene() per scene (bounded to 32 scenes) and wrapped
     Activity lines so repeated Activity redraws no longer re-walk mesh materials
     and image headers on disk. Invalidates cleanly on load/undo/redo, non-transform
     depsgraph updates, explicit 1K cap / Laptop Safe / Check VRAM / log_estimate
     calls, and lightweight image/object/material/shadow-pool/cap signature changes
     (including Fix Textures filepath/size updates and image add/remove), while
     staying warm across transform-only posing/scrubbing. Also reads image_dimensions
     once per image on cold misses and formats status_line without re-estimating.

     Measured:
     - Changli_result.blend (read-only, 37 images): Activity.draw 13.887 -> 0.457 ms
       (vram.draw_activity 13.462 -> 0.320 ms; target <= 1.0 ms)
     - tests/kyoushvi/x_04_vram_cache_blender.py: 13/13 PASS (all 6 events + depsgraph)
     - tests/kyoushvi/x_04_vram_blender.py: 15/15 PASS

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```

2. **Commit 2: X-03 sisa di `pose_library.py`, `copy_motion.py`, `animate_ui.py` + tes + spec + handoff**:
   - File: `setup_wizard/kyoushvi/pose_library.py`, `setup_wizard/kyoushvi/copy_motion.py`,
     `setup_wizard/kyoushvi/animate_ui.py`, `tests/kyoushvi/x_03_drawcost_blender.py`,
     `docs/kyoushvi/specs/X-03.md`, `docs/kyoushvi/specs/L-drawcost-handoff.md`
   - Pesan:
     ```text
     perf(sidebar): memo draw paths in pose_library, copy_motion and animate_ui (X-03)

     Finishes the X-03 Changli all-9-open <= 3.0 ms target by memoizing the draw
     paths outside animate_sections.py, keyed on (rig ptr, ky_made, action ptr,
     F-curve count) plus O(1) discriminators and invalidated on load/undo/redo and
     non-transform depsgraph updates (staying warm on transform-only posing/scrub):
     - copy_motion.py (draw_copy): memoize other-rig/source/frame-range queries and
       wrapped text lines (0 find_characters and 0 wrap calls on repeat redraws).
     - pose_library.py (draw): memoize thumbnail check and O(1) entry lookup, skip
       scene.ky_library_item RNA enum callback when library is empty, memo wrap.
     - animate_ui.py (draw/poll): memoize tab_shows rig presence, Fast preview
       toggle character presence (no all_rigs scan per redraw), and character picker.

     Measured:
     - Changli_result.blend (read-only, 584 fcurves x 1800f, quiet 9 runs):
       all 9 open 3.75 ms (batch 2) / 3.091 ms -> 1.901 ms (min 1.428, max 2.741;
       target <= 3.0 ms); default 1.590 -> 1.129 ms; default + Activity 9.286 -> 1.814 ms
     - Synthetic 170-object 1800f rig: all 9 open 3.288 -> 2.710 ms
     - Drawn UI diff main (7a46aa9) vs ky/L-drawcost (9 states x 11 panels, synthetic
       and Changli): 0 diffs
     - tests/kyoushvi/x_03_drawcost_blender.py: 11/11 PASS; x_03_sidebar_cache: 19/19 PASS

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```

## 2. Metrik sebelum → sesudah (target)

| Baris | Metrik | Target | Sebelum (`7a46aa9`) | Sesudah (`ky/L-drawcost`) | Perintah |
|---|---|---|---|---|---|
| X-04 cache | Changli `Activity.draw` dengan perkiraan VRAM tampil | <= 1,0 ms | 13,887 ms (min 9,984) | **0,457–0,514 ms** (min 0,234, ~27–30x lebih cepat) | `blender --background --factory-startup --python tools/kyoushvi/qa/x_04_vram_cache.py -- --blend E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend` |
| X-04 cache | Changli `vram.draw_activity` saja | <= 1,0 ms | 13,462 ms (min 11,210) | **0,320–0,364 ms** (min 0,157, ~37–42x lebih cepat) | sama di atas |
| X-04 cache | Scan `used_images` pada 10 redraw berulang | 0 scan tambahan | 20 scan (2x per redraw) | **0 scan** (1 dingin, 0 pada 10 ulangan) | `tests/kyoushvi/x_04_vram_cache_blender.py` X04C-2 |
| X-03 sisa | Changli 1800f semua 9 section terbuka (steady-state, 9 run) | <= 3,0 ms | 3,75 ms (batch 2) / 3,091 ms | **1,582–1,901 ms** (min 1,250, max 2,741–2,983 ms) | `blender --background --factory-startup --python tools/kyoushvi/qa/x_03_sidebar.py -- --blend E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend --runs 9` |
| X-03 sisa | Changli 1800f tampilan default (Easing terlipat) | Tidak lebih lambat (<= 1,59 ms) | 1,590 ms (min 1,240) | **0,760–1,129 ms** (min 0,582 ms) | sama di atas |
| X-03 sisa | Changli 1800f default + Activity | <= 3,0 ms | 9,286 ms (Activity 8,119 ms) | **1,582–1,814 ms** (Activity 0,453–0,552 ms) | sama di atas |
| X-03 sisa | Sintetis 170 objek 1800f semua 9 terbuka | <= 3,0 ms | 3,288 ms | **2,710 ms** | `tests/kyoushvi/x_03_drawcost_blender.py` D6 |
| X-03 sisa | Diff UI `main` (`7a46aa9`) vs `ky/L-drawcost` (9 state × 11 panel, sintetis & Changli) | 0 diff | – | **0 diff** (sintetis 90.837 B & Changli 93.648 B identik) | Snapshot `RecordingLayout` `main` vs `L-drawcost` |

## 3. Tes yang dijalankan dan hasilnya

Semua dijalankan di Windows dengan `--jobs 1` di worktree `E:\Keshii\Dev\wt\L-drawcost` (`BLENDER_USER_CONFIG` terisolasi):
- **Tes baru lane**:
  - `tests/kyoushvi/x_04_vram_cache_blender.py`: **PASS (13/13 cek, 0 FAIL)**
  - `tests/kyoushvi/x_03_drawcost_blender.py`: **PASS (11/11 cek, 0 FAIL)**
- **Diff output UI sebelum (`kyoushvi/main` @ `7a46aa9`) vs sesudah (`ky/L-drawcost`)**:
  - 9 state (`walk_default`, `dance_mode`, `idle_mode`, `magic_applied`, `spring_changed`, `library_pose`, `library_motion_prob`, `two_rigs_copy`, `two_rigs_preview`) × 11 panel (Animate + 9 section + Activity, semua fold terbuka) pada rig sintetis dan `Changli_result.blend` read-only: **0 diff** (byte-identical).
- **Tes regresi UI, VRAM, Pose/Copy, Fast Preview, Guards, Character, VMD, Look (`run_all.py --tier fast --skip-harness --jobs 1 --no-lint`, 22 tes Blender + `p0_invariants`)**:
  - **22/22 tes Blender PASS, 0 FAIL, 0 XPASS** (termasuk `q_05_retarget_blender.py` yang sempat gagal 1 cek karena monkeypatch `pose_library.selected_entry`, diperbaiki dengan `_DEFAULT_SELECTED_ENTRY` lalu lulus 28/28):
    - `x_04_vram_cache_blender.py` (13), `x_04_vram_blender.py` (15), `x_03_drawcost_blender.py` (11),
      `x_03_sidebar_cache_blender.py` (19), `x_03b_shader_cache_blender.py` (12), `r2_ux_blender.py` (162),
      `f1_4_animate_ui_blender.py` (28), `f2_6_pose_library_blender.py` (27), `fix_ui_blender.py` (7),
      `q_05_retarget_blender.py` (28, 1 SKIP harness), `r3_panels_blender.py` (12),
      `r5_copy_motion_blender.py` (36, 1 SKIP harness), `s1_04_character_blender.py` (86),
      `s1_05_rig_settings_blender.py` (61), `s1_80_song_panel_blender.py` (25),
      `s1_95_guards_blender.py` (93), `s1_95_preview_clear_blender.py` (26),
      `f1_2_performance_mode_blender.py` (40), `s1_90_fast_preview_leaks_blender.py` (48),
      `q24_look_blender.py` (52), `q_06_wiring_blender.py` (24), `q_26_launch_blender.py` (26),
      `q27_vmd_import_blender.py` (53).
  - `p0_invariants_blender.py -- --fps 30 --features copy,fast --no-variants`: **PASS (53 passed, 0 failed, 3 XFAIL lama `MOTION-04`/`SECONDARY-04`, 0 XPASS)**.
- **Unit test Python murni**:
  - `unittest discover -s tests/kyoushvi -p "test_*.py"`: **OK (131 tests, 11 skipped)** termasuk `test_p0_metrics.py` (35/35, 0 temuan lint konstanta baru).
  - `p0_12_status_test.py` (10), `q27_vmd_format_test.py` (5), `q_06_thin_test.py` (9), `q_26_launch_test.py` (11): **semua OK**.
- **Lint `ruff`**: **0 temuan** di seluruh 7 file lane (`vram.py`, `pose_library.py`, `copy_motion.py`, `animate_ui.py`, `x_04_vram_cache_blender.py`, `x_03_drawcost_blender.py`, `qa/x_04_vram_cache.py`); seluruh fork hanya 1 temuan lama dari `kyoushvi/main` (`rig_settings.py:195 E501`).
- **Catatan suite penuh**: `run_all.py --tier fast --skip-harness --jobs 1` penuh (143 item, ~69 menit) tidak dijalankan semuanya untuk menghemat kuota/CPU laptop; seluruh 23 tes Blender dependen + `p0_invariants` (`copy,fast`) + seluruh unit test Python murni sudah 100 % hijau, dan gate merge integrator menjalankan fast tier penuh dengan harness.

## 4. Wiring UI & catatan untuk integrator

- **Tidak ada wiring UI tambahan** di file bersama (`animate_sections.py`, `__init__.py`): semua handler cache didaftarkan/dilepas di `register()`/`unregister()` masing-masing modul (`vram.py`, `pose_library.py`, `copy_motion.py`, `animate_ui.py`).
- **Tidak ada file di luar scope yang diubah**: hanya `vram.py`, `pose_library.py` (draw), `copy_motion.py` (draw), `animate_ui.py` (draw), tes baru, alat ukur baru, dan pembaruan spec `X-04.md` / `X-03.md`.
- **Tidak ada entri `tools/kyoushvi/qa/expected_red.json` atau tes lama yang diubah.**
- **Catatan baris `docs/kyoushvi/STATUS.md` (untuk integrator saat merge)**:
  - Perbarui bukti baris **X-04**: tambahkan `; cache per-scene (L-drawcost, x_04_vram_cache_blender.py 13/13): Changli Activity.draw 13,89 -> 0,46 ms (vram 0,32 ms <= 1 ms), invalidasi pada 6 event`.
  - Perbarui bukti baris **X-03**: tambahkan `; sisa draw path pose_library/copy_motion/animate_ui (L-drawcost, x_03_drawcost_blender.py 11/11): Changli all 9 open 3,75 -> 1,90 ms (max 2,74 ms <= 3 ms), default 1,13 ms, 0 diff vs main`.
- **Catatan tes untuk `CLAUDE.md` / `AGENTS.md` (untuk integrator)**:
  ```text
  - X-04 cache (Activity VRAM): `tests\kyoushvi\x_04_vram_cache_blender.py` (13 cek: 0 scan ulang, <= 1 ms, invalidasi pada file load, setup, Fix Textures, 1K cap, Laptop Safe, tambah/hapus gambar, depsgraph transform-only hangat, isolasi multi-scene, 0 diff). Alat ukur `tools/kyoushvi/qa/x_04_vram_cache.py` (`--blend` read-only).
  - X-03 sisa (pose_library / copy_motion / animate_ui): `tests\kyoushvi\x_03_drawcost_blender.py` (11 cek: memo & invalidasi draw_copy, pose_library.draw, animate_ui poll/toggle/picker, 0 diff cached vs uncached, 170-obj 1800f <= 3 ms).
  ```

## 5. Catatan untuk Kyoushvi

1. Buka file karakter berat (misalnya Changli dengan Spring 1800 frame) di Blender 5.2, buka tab **Animate** dan biarkan panel **Activity** ikut terbuka di bawah.
2. Buka semua 9 bagian tab Animate sekaligus lalu geser timeline atau gerakkan tulang pose: sidebar dan Activity tetap ringan tanpa jeda.
3. Di panel **Activity** / **Fast Preview Options**, coba klik **Laptop Safe Render**, **Cap 1K & 256 MB Shadows**, atau **Fix Textures** (atau tambah/hapus tekstur): angka dan peringatan VRAM di Activity langsung ikut berubah.
4. Di bagian **Poses & library**, coba buka dengan pustaka kosong maupun berisi pose/motion, dan di scene dengan 2 karakter cek kotak **Copy Motion** serta dropdown pemilih **Character** di atas: tampilan dan pilihan tetap 100 % sama seperti sebelumnya.

## 6. Masalah terbuka

- **Commit di sandbox**: `git add`/`git commit` ditolak sandbox sekali (`index.lock: Permission denied`); tidak diulang sesuai aturan. Daftar 2 commit lengkap siap dijalankan supervisor di bagian 1.
- Tidak ada target yang terlewat atau pertanyaan baru untuk Kyoushvi (seluruh kriteria X-04 cache <= 1 ms dan X-03 all-9-open <= 3 ms terpenuhi dengan margin nyaman).

## 7. Cek lokal yang perlu

```powershell
# 1. Jalankan tes lane + regresi UI/VRAM di worktree / setelah merge
python tools\kyoushvi\run_all.py --tier fast --jobs 1 --only "x_04*" --only "x_03*" --only "r2_ux*" --only "f1_4*" --only "f2_6*" --only "q_05*" --only "r5_copy*" --only "s1_90*" --only "f1_2*" --only "s1_95*"

# 2. Verifikasi angka Changli (read-only) untuk X-04 cache & X-03 all 9 open
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python tools\kyoushvi\qa\x_04_vram_cache.py -- --blend "E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend"
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python tools\kyoushvi\qa\x_03_sidebar.py -- --blend "E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend" --runs 9

# 3. Cek berjendela di Blender 5.2:
#    - Buka Changli_result.blend (jangan simpan), buka semua 9 bagian tab Animate + Activity.
#    - Scrub timeline / drag pose: pastikan tidak ada lag maupun warning ky_library_item di konsol.
#    - Uji ubah Laptop Safe / Cap 1K / Fix Textures: pastikan baris VRAM di Activity langsung memperbarui angkanya.
```

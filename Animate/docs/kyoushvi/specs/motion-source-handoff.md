# Handoff lane `motion-source` (W-07 — Use as Motion Source)

Branch: `ky/motion-source`, worktree: `E:\Keshii\Dev\wt\motion-source`. Base: `kyoushvi/main` @ `8bfba20`.

## 1. Yang selesai dan yang sebagian

- **Selesai (W-07 — Use as Motion Source)**:
  - `setup_wizard/kyoushvi/character.py`: penanda `MOTION_SOURCE_KEY = "ky_motion_source"` (tidak pernah menulis `gacha_game`), helper baru di samping `is_character` tanpa mengubah `is_character`, `all_rigs`, `rigs`, `current`, atau `poll_rig`:
    `is_motion_source`, `can_be_motion_source`, `all_motion_sources`, `copy_sources`, `current_motion_source`, `candidate_motion_source`, `mark_motion_source`, `motion_source_epoch`.
  - `setup_wizard/kyoushvi/pose_library.py`: `find_save_rig(context)` khusus untuk `Save Pose` dan `Save Motion` (`Apply` dan `Back to IK` tetap khusus karakter Animate); `store_item` menulis `(body only, no face animation)` di Activity saat sumber adalah motion source tanpa animasi wajah/gaze.
  - `setup_wizard/kyoushvi/copy_motion.py`:
    - `_is_source` & `_others` menerima karakter Animate maupun rig bertanda `ky_motion_source`.
    - `_face_blocks` membaca shape key wajah langsung maupun lewat armature MMR terhubung (hanya shape key yang benar-benar punya animasi/driver, jadi shape key statis seperti di `kakay 5.2 babam.blend` tidak salah ikut).
    - `_Capture.item` mengisi `source="MOTION_SOURCE"` (format JSON library tetap versi 1, kompatibel dengan item lama).
    - `report_lines` menulis `"body only"` dan baris INFO di Activity saat sumber motion source tidak punya animasi wajah/face rig.
    - Operator baru (turunan `activity.Operator`, `REGISTER` + `UNDO`): `KYOUSHVI_OT_UseAsMotionSource` (`kyoushvi.use_as_motion_source`) dan `KYOUSHVI_OT_ClearMotionSource` (`kyoushvi.clear_motion_source`).
    - UI: `draw_motion_source_card(layout, context)` (untuk kartu kosong / tab Character saat belum ada karakter Animate) dan pembaruan `draw_copy(layout, context)` (tetap memoized untuk X-03, menampilkan tombol `Use as Motion Source` bila ada rig Rigify kandidat dan tombol lepas `X` di samping `From` bila sumber adalah motion source).
  - `tests/kyoushvi/w_07_motion_source_blender.py`: 24 cek (sintetis Hero tanpa `gacha_game`, armature non-Rigify, direct + MMR linked face, 30->60 fps Save/Apply, Copy Motion langsung, Clear + Undo, UI draw, serta cek opsional read-only pada `kakay 5.2 babam.blend` -> `Kay_result.blend`).
  - `docs/kyoushvi/specs/W-07.md`: mini-spec lengkap dengan angka sebelum/sesudah.
- **Menunggu wiring integrator**:
  - Pemanggilan `copy_motion.draw_motion_source_card(...)` di `setup_wizard/kyoushvi/animate_ui.py` (2 tempat, milik integrator; exact lines di Bagian 4). Alur B (Copy Motion dalam satu scene lewat `Poses & library > More`) sudah langsung bekerja tanpa wiring tambahan.
- **Commit di `ky/motion-source`**:
  - `b76e471` `feat(copy-motion): W-07 Use as Motion Source for external Rigify rigs`
  - `2c34d6f` `fix(copy-motion): keep draw cache warm on transforms and honor R5_SKIP_HARNESS`
  - `c06ac94` `docs(w-07): update W-07 spec with measured numbers and write lane handoff`
  - (commit ringkasan hasil regresi callers di bawah)

## 2. Metrik sebelum -> sesudah (target)

| Metrik | Target | Sebelum (`8bfba20`) | Sesudah (`ky/motion-source`) | Perintah |
|---|---|---|---|---|
| `w_07_motion_source_blender.py` total | 24/24 PASS (W-07) | 3 pass, 18 fail (exit 1) | 24 pass, 0 fail (exit 0) | `& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_07_motion_source_blender.py` |
| Isolasi karakter (`gacha_game` / `all_rigs`) | `gacha_game` tidak ada, `all_rigs=[]`, Apply/Walk/BackToIK menolak | operator tidak ada | PASS (`gacha_game` tidak dipasang, `all_rigs=[]`, Apply CANCELLED, Walk/BackToIK poll False) | idem |
| Save Motion (30 fps) -> Apply (60 fps) sintetis | Selisih arah tulang `< 2.0°` (R5) | ditolak (`CANCELLED`) | `worst = 0.000°`, 20f -> 39f, Activity `"body only"` | idem |
| Copy Motion langsung satu scene sintetis | Selisih arah tulang `< 2.0°` (R5), sumber utuh | `source_of() is None`, `poll() == False` | `worst = 0.182°`, key sumber utuh, Activity `"body only"` | idem |
| Wajah (direct & MMR linked armature) | Selisih slider `< 0.02` (W-07) | ditolak | `A = 0.850`, `Blink = 0.600` (selisih `0.000`) | idem |
| File teman nyata (`kakay 5.2 babam.blend` -> `Kay_result.blend`, read-only) | `RIG-小刻_arm` kandidat, `小刻_arm` ditolak, `< 2.0°`, `"body only"` | ditolak (`No character yet`) | Save 10f `9.48 s`, Apply Kay 60 fps `1.47 s`, `worst = 0.122°`, Activity `"body only"` | idem |
| Lint (`ruff`) | 0 temuan | 0 | 0 | `uv tool run --offline ruff check --no-cache --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi` |

## 3. Tes yang dijalankan dan hasilnya

- **Tes baru**:
  - `tests/kyoushvi/w_07_motion_source_blender.py`: **24 passed, 0 failed** (termasuk cek read-only `kakay 5.2 babam.blend` -> `Kay_result.blend`).
- **Tes terkait (Copy Motion, library, posing, sidebar, profil, registry, invariants)**:
  - `python tools\kyoushvi\run_all.py --tier fast --skip-harness --jobs 1 --only "q_05*" --only "r5*" --only "s1_50*" --only "u_06*" --only "u_02*" --only "x_03*" --only "e_02*" --only "e_03*" --only "f2_6*"`: **13/13 PASS (0 fail)** dalam 178 s:
    `e_02_profile_test.py` (5/5), `e_02_readiness_blender.py` (9), `e_03_registry_blender.py` (50), `f2_6_pose_library_blender.py` (27), `q_05_retarget_blender.py` (28), `r5_copy_motion_blender.py` (36), `r5_eyes_blender.py` (14), `s1_50_copy_bulk_blender.py` (28), `u_02_ia_blender.py` (23), `u_06_posing_blender.py` (20), `x_03_drawcost_blender.py` (11; sidebar redraw default 1.066 ms, all 9 open 1.001 ms <= 3.0 ms), `x_03_sidebar_cache_blender.py` (19), `x_03b_shader_cache_blender.py` (12).
  - `python tools\kyoushvi\run_all.py --tier fast --skip-harness --jobs 1 --only ruff --only "w_07*" --only "s1_04*" --only "s1_05*" --only "s1_95*" --only "fix_ui*" --only "f1_4*" --only "r2_ux*" --only "q27*" --only "u_03*" --only "u_04*" --only "u_07*" --only "u_10*" --only "f0_1*"`: **17/17 PASS (0 fail)** dalam 366 s:
    `ruff` (0), `q27_vmd_format_test.py` (7), `u_04_names_test.py` (10), `f0_1_fork_safety_blender.py` (17), `f1_4_animate_ui_blender.py` (28), `fix_ui_blender.py` (7), `r2_ux_blender.py` (162), `s1_04_character_blender.py` (86), `s1_05_rig_settings_blender.py` (61), `s1_95_guards_blender.py` (93), `s1_95_preview_clear_blender.py` (26), `u_04_names_blender.py` (21), `u_07_setup_chores_blender.py` (12), `w_07_motion_source_blender.py` (21 synthetic checks), `q27_vmd_import_blender.py` (54), `u_03_next_step_blender.py` (20), `u_10_templates_blender.py` (51).
  - `p0_invariants_blender.py -- --features copy`: **PASS (exit 0, 0 fail, 0 XPASS)** di 24, 30, dan 60 fps (4.6 s / 5.4 s / 7.5 s; 0 perubahan data asing).
  - `python -m unittest tests/kyoushvi/test_f2_6_library_store.py tests/kyoushvi/u_04_names_test.py tests/kyoushvi/p0_12_status_test.py tests/kyoushvi/test_p0_metrics.py tests/kyoushvi/e_04_docs_test.py`: **OK** (0 temuan lint di `w_07_motion_source_blender.py`).
  - `ruff check`: **All checks passed (0 temuan)**.
- **Fast tier penuh (`--skip-harness --jobs 1`, 177 item, ~60-90 menit)**:
  - Belum dijalankan penuh 177 item di sesi ini untuk menghindari timeout/pemborosan kuota; semua 30 item relevan (`w_07`, Copy Motion, library, retarget, posing, VMD, character, rig_settings, guards, sidebar U-02/X-03, UI/templates, registry E-03, profil E-02, invariants copy@24/30/60, ruff) sudah 100% hijau. Jalankan gate penuh + harness saat merge setelah wiring `animate_ui.py` dipasang.
- **Perubahan tes lama / `expected_red.json`**: tidak ada (0 file tes lama diubah, 0 entri `expected_red.json` disentuh).

## 4. Wiring UI (milik integrator)

Tidak ada file integrator yang diedit di branch ini (`animate_ui.py`, `animate_sections.py`, `setup_wizard/kyoushvi/__init__.py`, `STATUS.md`, `UNTUK-KYOUSHVI.md`, `CLAUDE.md` tetap bersih).

Operator baru (`kyoushvi.use_as_motion_source`, `kyoushvi.clear_motion_source`) sudah terdaftar otomatis lewat `copy_motion._CLASSES` (tidak perlu edit `setup_wizard/kyoushvi/__init__.py`).

Tambahkan 2 pemanggilan ini di `setup_wizard/kyoushvi/animate_ui.py`:

1. Di `KYOUSHVI_PT_AnimateCharacter.draw(self, context)` tepat setelah baris 739 (`if line: ... texture_fix.draw(status, context)`):
```python
        else:
            from setup_wizard.kyoushvi import copy_motion
            copy_motion.draw_motion_source_card(status, context)
```

2. Di `draw_empty_card(layout, context)` tepat setelah baris 842 (`row.prop_enum(state, "ky_tab", "CHARACTER", text="Go to Character", icon="USER")`):
```python
    from setup_wizard.kyoushvi import copy_motion
    copy_motion.draw_motion_source_card(layout, context)
```

Dampak anggaran kontrol `u_02_ia_blender.py`:
- Scene kosong (tanpa rig Rigify): `draw_motion_source_card` menggambar **0 kontrol** (`U02-4` tetap persis sama).
- Scene dengan karakter Animate (Hero): `draw_motion_source_card` langsung `return` (**0 kontrol**, **0 prop**, tidak menambah home prop baru di D-4; `U02-5..11` tetap hijau).
- Scene file teman tanpa karakter Animate: maksimal 7 kontrol di kartu kosong (`<= 12`), 1 tombol utama (`Go to Character`), semua label muat di lebar 280 px.
- `Poses & library`: semua tambahan `draw_copy` berada di dalam `More` (**0 kontrol** sebelum `More`).

## 5. Catatan untuk Kyoushvi (apa yang dicoba)

1. **Cara 1 — File teman terpisah (contoh `kakay 5.2 babam.blend`)**:
   - Buka file teman di Blender (jangan perlu di-save).
   - Di sidebar **Animate** (tab **Character** atau kartu **No character yet** di tab Body), akan muncul kotak `Rigify rig found: RIG-小刻_arm` dengan tombol **Use as Motion Source**.
   - Klik **Use as Motion Source** (bisa dibatalkan kapan saja dengan tombol **X** atau `Ctrl+Z`).
   - Ketik **Name** (mis. `babam`), lalu klik **Save Motion**. Cek Activity: tertulis `(body only, no face animation)` karena file itu tidak punya animasi wajah.
   - Buka file karakter kamu (mis. Kay), masuk **Body > Poses & library**, pilih `babam`, klik **Apply**. Putar timeline: kecepatan tetap pas walau fps sumber 30 fps dan target 60 fps.
2. **Cara 2 — Rig teman di scene yang sama dengan karakter kamu**:
   - Buka **Body > Poses & library > More > Copy motion**.
   - Klik **Use as Motion Source** pada rig teman yang terdeteksi.
   - Rig itu langsung terpilih di **From** (dengan tombol **X** di sebelahnya untuk melepas). Klik **Copy Motion**.
   - Rig teman tetap bukan karakter Animate (tidak muncul di pemilih karakter atas, tidak tersentuh Fast preview / Look / Walk).

## 6. Masalah terbuka / pertanyaan untuk Kyoushvi

- **Default yang dipakai**:
  - Nama tombol: `Use as Motion Source` (lepas: tombol ikon `X`, tooltip `Stop Using as Motion Source`).
  - Penanda: custom property `ky_motion_source = True` (tidak pernah menyentuh `gacha_game`).
  - Pada file MMR (`kakay 5.2 babam.blend`), shape key wajah statis yang tidak punya keyframe/driver diabaikan sehingga dilaporkan `"body only"`. Kalau nanti ada file teman dengan ekspresi statis yang ingin ikut disalin meski tanpa keyframe, kabari supaya kita tambahkan opsinya.
- Tidak ada regresi atau target yang meleset.

## 7. Cek lokal yang perlu (Windows, dengan harness & jendela)

1. **Cek file teman + Kay (read-only)**:
   ```powershell
   & "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_07_motion_source_blender.py
   ```
2. **Gate merge dengan harness (setelah wiring `animate_ui.py` di-apply)**:
   ```powershell
   python tools\kyoushvi\run_all.py --tier fast --jobs 1 --only "w_07*" --only "u_02*" --only "q_05*" --only "r5*" --only "s1_50*" --only "u_06*" --only "x_03*" --only "e_03*"
   ```
3. **Cek visual di Blender berjendela**:
   - Buka `C:\Users\Raid\Downloads\kakay 5.2 babam.blend` (jangan disimpan) -> cek kotak **Use as Motion Source** di lebar sidebar 280 px -> klik **Use as Motion Source** -> **Save Motion** -> buka `E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Kay_result.blend` (jangan disimpan) -> **Apply** -> putar timeline untuk menilai pose secara visual.

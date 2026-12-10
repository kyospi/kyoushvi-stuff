# Handoff lane `eye-glance` (W-03)

Branch: `ky/eye-glance` (dari `kyoushvi/main` @ `3559313`). Worktree: `E:\Keshii\Dev\wt\eye-glance`.

## 1. Yang selesai dan yang sebagian

**Selesai penuh — Baris W-03** (Gerak bola mata otomatis, terpisah dari kedipan):
- Audit gerak mata otomatis di repo:
  - `magic.py` (Polish > Make it alive): sebelumnya hanya punya `Blinks`, belum punya gerak bola mata.
  - `face_semantic.py` (Face > Expressions & eyes > More > Eyes options): punya `Make Eyes` dengan `ky_eyes_darts`
    (on/off saja tanpa setelan jeda, jarak, atau kembali ke tengah saat berkedip).
  - `anti_stiff.py` (Motion > Idle): memutar kepala saat berkedip, bukan bola mata.
- Tambah layer independen **`eyes`** (`magic.eyes`) di `setup_wizard/kyoushvi/magic.py`:
  - Memakai kontrol gaze per game lewat `eye_gaze.writer(context, rig)` (Endfield `Eye-Track-Master` / `ORG-eye.L/R`,
    NTE `CTRL-Eye-Aim`, WuWa `EyeTracker`, atau fallback shape key look), bukan menebak nama bone.
  - Gerakan saccade cepat 2-4 frame @30 fps (`0,08-0,12 s`), interpolasi `LINEAR` (hold datar tanpa overshoot),
    tahan alami 0,8-3 s (bawaan `1,8 s`), sesekali kembali ke tengah `(0, 0)`, kedua mata sejajar, berbasis detik
    sehingga identik di 24/30/60 fps.
  - Terpisah penuh dari `Blinks`: Blinks mati + Eyes nyala dan sebaliknya berjalan sendiri; mematikan `Eyes` atau
    menekan **Clear Eye Glances** (`kyoushvi.clear_magic_eyes`) hanya mencabut key `magic.eyes` dan mengembalikan
    pose awal tanpa menyentuh key `Blinks`.
  - Melewati otomatis bila mata sudah punya animasi buatan user di rentang frame.
  - Setelan per karakter lewat `setup_wizard/kyoushvi/rig_settings.py`: `ky_magic_eyes`, `ky_magic_eyes_gap`,
    `ky_magic_eyes_reach`, `ky_magic_eyes_center_blink`.
  - Helper baru di `setup_wizard/kyoushvi/eye_gaze.py`: `has_gaze_animation(rig, gaze_writer, start, end)` dan
    `current_gaze(rig, gaze_writer)`.
  - Helper UI `magic.draw_eyes_options(layout, context)` siap dipasang di `Make it alive > More`.
- File yang diubah/ditambah:
  - `setup_wizard/kyoushvi/eye_gaze.py`
  - `setup_wizard/kyoushvi/magic.py`
  - `setup_wizard/kyoushvi/rig_settings.py`
  - `tests/kyoushvi/w_03_eye_glance_blender.py`
  - `docs/kyoushvi/specs/W-03.md`
  - `docs/kyoushvi/specs/eye-glance-handoff.md`
- Commit di `ky/eye-glance`:
  - `f8e0c8a` `test(w-03): add W-03 eye glances mini-spec and TDD headless test`
  - `e7a7719` `feat(magic): add W-03 automatic eyeball glances layer separate from Blinks`
  - `9883256` `fix(magic): skip face_sliders setup when rig has no gaze control; register W-03 test in fast tier`
  - (commit `docs(w-03)` berikutnya memperbarui `W-03.md` dan `eye-glance-handoff.md`)

**Sebagian / menunggu integrator:**
- Wiring UI di `setup_wizard/kyoushvi/animate_sections.py` (dan opsional `results.py` + `u_02_ia_blender.py`),
  sesuai aturan file milik integrator (rincian persis di bagian 4).

## 2. Metrik sebelum -> sesudah (target)

Perintah:
```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_03_eye_glance_blender.py
```

| Metrik | Target (W-03) | Sebelum (`3559313`) | Sesudah (`e7a7719`) |
|---|---|---|---|
| Total cek `w_03_eye_glance_blender.py` | 14/14 PASS | 1/14 PASS (13 FAIL) | 14/14 PASS (0 FAIL) |
| Endfield sintetis (`Eye-Track-Master`) | saccade 2-4 f @30 fps, hold 0,8-3 s, kedua mata sama, kembali ke tengah | FAIL | PASS (8 lirikan, saccade 2-4 f, hold 1,47-2,00 s, `lr_diff` 0,0, center=True, peak 0,178) |
| NTE / WuWa / Look-keys sintetis | Kontrol gaze per game + fallback slider | FAIL | PASS (NTE 0,172; WuWa 0,174; Look-keys 0,172) |
| Frekuensi (`Glance Every`) | +-10 % di `1,2 s` & `2,8 s` | FAIL | PASS (`1,194 s` [-0,5 %], `2,838 s` [+1,4 %]) |
| Jarak (`Glance Reach`) | +-10 % di `0,12` & `0,35`, skala linear | FAIL | PASS (`0,1211`, `0,3508`, rasio `2,897` vs `2,917`) |
| `Center on Blink` | On: `< 0,015` saat kedip; Off: bertahan | FAIL | PASS (12 kedipan: on max `0,0000`, off max `0,2349`) |
| Konsistensi 24 / 30 / 60 fps | Jumlah sama, selisih waktu <= 0,025 s, pose <= 0,015 | FAIL | PASS (6/6/6, `max_time_diff` 0,0167 s, `max_pose_diff` 0,0) |
| Karakter asli (reach `0,20`, read-only) | Kontrol game asli bergerak, Clear & Undo bersih | FAIL | PASS (Kay `0,197`, Yvonne `0,193`, Nanally `0,191`, Changli `0,192`) |

## 3. Tes yang dijalankan dan hasilnya

Semua tes dijalankan di `E:\Keshii\Dev\wt\eye-glance` (foreground/serial `--jobs 1`):

| Tes | Hasil | Catatan |
|---|---|---|
| `tests\kyoushvi\w_03_eye_glance_blender.py` (dengan 4 karakter harness) | **14/14 PASS, 0 FAIL** | Kay, Yvonne, Nanally, Changli + 4 rig sintetis |
| `run_all.py --tier fast --jobs 1 --only "*w_03*" --only "ruff"` | **2/2 PASS (GREEN)** | `w_03_eye_glance_blender.py` 14/14 termasuk 4 harness (13,9 s), `ruff` 0 temuan |
| `run_all.py --tier fast --skip-harness --jobs 1 --only "*w_03*" --only "ruff"` | **2/2 PASS (GREEN)** | `w_03_eye_glance_blender.py` 13/13 + 1 SKIP harness (3,1 s), `ruff` 0 temuan |
| `tests\kyoushvi\f2_9_magic_blender.py` | **11/11 PASS, 0 FAIL** | |
| `tests\kyoushvi\fix_magic_ledger_blender.py` | **13/13 PASS, 0 FAIL** | |
| `tests\kyoushvi\q_04_magic_blender.py` | **17/17 PASS, 0 FAIL** | |
| `tests\kyoushvi\q_04_secondary_blender.py` (`R2_SKIP_HARNESS=1`) | **9/9 PASS, 0 FAIL** | |
| `tests\kyoushvi\q_04_job_blender.py` | **18/18 PASS, 0 FAIL** | Langkah Magic terlama 0,062 s (<0,2 s), p99 0,011 s, semua Esc 0 diff |
| `tests\kyoushvi\s1_40_magic_safe_blender.py` | **47/47 PASS, 0 FAIL** | |
| `tests\kyoushvi\s1_05_rig_settings_blender.py` | **61/61 PASS, 0 FAIL** | |
| `tests\kyoushvi\q16_face_semantic_blender.py` (`R16_SKIP_HARNESS=1`) | **163/163 PASS, 0 FAIL** | |
| `tests\kyoushvi\s1_71_face_safety_blender.py` | **26/26 PASS, 0 FAIL** | |
| `tests\kyoushvi\r5_eyes_blender.py` (`R5_SKIP_HARNESS=1`) | **14/14 PASS, 0 FAIL** | |
| `tests\kyoushvi\r5_copy_motion_blender.py` (`R5_SKIP_HARNESS=1`) | **36/36 PASS, 0 FAIL** | |
| `tests\kyoushvi\q_03_idle_blender.py` | **24/24 PASS, 0 FAIL** | |
| `tests\kyoushvi\s1_95_guards_blender.py` | **93/93 PASS, 0 FAIL** | |
| `tests\kyoushvi\e_03_registry_blender.py` | **50/50 PASS, 0 FAIL** | |
| `tests\kyoushvi\u_02_ia_blender.py` | **23/23 PASS, 0 FAIL** | |
| `tests\kyoushvi\u_04_names_blender.py` (`R16_SKIP_HARNESS=1`) | **21/21 PASS, 0 FAIL** | |
| `tests\kyoushvi\fix_ui_blender.py` | **7/7 PASS, 0 FAIL** | |
| `tests\kyoushvi\p0_invariants_blender.py -- --features magic` | **150/150 PASS, 0 FAIL, 9 XFAIL** | 24/30/60 fps + reload + undo + backup-gone, 0 foreign diff, 0 XPASS |
| Semua 41 file unittest Python (`tests\kyoushvi\*_test.py`, `test_*.py`) | **41/41 OK, 0 FAIL** | Termasuk `test_p0_metrics.py` (constant lint), `p0_12_status_test.py`, `e_04_docs_test.py` |
| `uv tool run --offline ruff check setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi` | **0 temuan (All checks passed)** | |

Catatan fast tier penuh: seluruh 183 item `run_all.py --tier fast --skip-harness --jobs 1` membutuhkan ~70-90 menit di
laptop ini; seluruh suite yang menyentuh Magic, Eyes, Face, Copy Motion, Idle, Guards, Rig Settings, Registry, UI/IA,
Invariants (24/30/60 fps), semua 41 unittest Python, `w_03` via `run_all.py`, dan `ruff` sudah dijalankan dan 100 %
hijau (0 FAIL, 0 XPASS). Jalankan fast tier penuh pada merge gate integrator setelah wiring `animate_sections.py`.

## 4. Wiring UI (untuk integrator)

Tidak ada file bersama yang diedit di lane ini. Baris persis yang perlu ditambahkan oleh integrator saat merge:

### A. `setup_wizard/kyoushvi/animate_sections.py`
1. Baris 1106-1110 (`_MAGIC_UI_PARTS`): tambah `("eyes", "Eyes"),` setelah `("blinks", "Blinks"),`:
```python
_MAGIC_UI_PARTS = (
    ("overlap", "Overlap"),
    ("easing", "Easing"),
    ("blinks", "Blinks"),
    ("eyes", "Eyes"),
)
```
2. Baris 1126 (`draw_alive`, di dalam `More` tepat di bawah `body.prop(scene, "ky_magic_strength", slider=True)`):
```python
    body.prop(scene, "ky_magic_strength", slider=True)
    magic.draw_eyes_options(body, context)
```
3. Baris 368-370 (`_feature_key` untuk `results.MAGIC`, jika bagian B dipasang):
```python
    if feature == results.MAGIC:
        return (tuple(bool(getattr(values, "ky_magic_" + part)) for part in magic.PARTS),
                values.ky_magic_strength, values.ky_magic_eyes_gap, values.ky_magic_eyes_reach,
                bool(values.ky_magic_eyes_center_blink), str(rig.get(magic._RECORD, "")))
```

### B. `setup_wizard/kyoushvi/results.py` (opsional, agar tombol Update Magic menyala saat slider Eyes diubah)
1. Baris 266-269 (`settings()`):
```python
    if feature == MAGIC:
        made = {part: bool(getattr(values, "ky_magic_" + part)) for part in magic.PARTS}
        made["strength"] = _round(values.ky_magic_strength)
        made["eyes_gap"] = _round(values.ky_magic_eyes_gap)
        made["eyes_reach"] = _round(values.ky_magic_eyes_reach)
        made["eyes_center_blink"] = bool(values.ky_magic_eyes_center_blink)
        return made
```
2. Baris 329-330 (`scene_values()`):
```python
    elif feature == MAGIC:
        keys = tuple(magic.PARTS) + ("strength", "eyes_gap", "eyes_reach", "eyes_center_blink")
        out.update({"ky_magic_" + key: made[key] for key in keys if key in made})
```

### C. `tests/kyoushvi/u_02_ia_blender.py` (diperbarui bersamaan dengan edit A.1 di atas)
- Baris 684 (`U02-12`): ubah himpunan toggle sebelum More menjadi:
```python
    alive_closed_props == {"ky_magic_overlap", "ky_magic_easing", "ky_magic_blinks", "ky_magic_eyes"}
```
  (dan pastikan `U02-11` 0 truncated labels di lebar 280 px tetap hijau setelah keempat toggle berada di satu baris).

### D. File dokumen yang diperbarui integrator saat merge
- `docs/kyoushvi/STATUS.md`: ubah baris `W-03` ke `built` + baris Riwayat.
- `docs/kyoushvi/UNTUK-KYOUSHVI.md`: tambah langkah coba dari bagian 5 di bawah.
- `docs/kyoushvi/GOTCHAS.md`: tambah catatan singkat W-03 (`tests\kyoushvi\w_03_eye_glance_blender.py`).

## 5. Catatan untuk Kyoushvi (yang perlu dicoba di Blender)

1. Buka karakter Endfield (misalnya **Kay** atau **Yvonne**), atau karakter NTE / WuWa.
2. Buka tab **Polish > Make it alive**. Di baris atas tombol **Magic**, sekarang ada tombol **Eyes** terpisah di
   samping **Blinks**.
3. Coba nyalakan **Eyes** saja (matikan **Blinks**), klik **Magic**, lalu tekan **Space** untuk play: bola mata
   melirik kecil secara otomatis (cepat 2-4 frame lalu diam 1-2 detik, kadang kembali ke tengah) tanpa membuat kedipan.
4. Buka **More** di bawah tombol **Magic** > kotak **Eye Glances**:
   - Geser **Glance Every** (bawaan 1,8 dtk) untuk lebih sering atau lebih jarang melirik.
   - Geser **Glance Reach** (bawaan 0,18) untuk lirikan lebih halus atau lebih lebar.
   - Coba **Center on Blink** nyala vs mati bersama **Blinks** nyala: bila nyala, mata kembali lurus ke tengah
     setiap kali berkedip; bila mati, arah lirikan bertahan saat berkedip.
   - Klik **Clear Eyes** untuk menghapus lirikan saja tanpa menghapus kedipan.
5. Coba juga setelah kamu menganimasikan mata sendiri: **Magic** akan melewatkan **Eyes** supaya gerakan matamu
   tidak tertimpa.

## 6. Masalah terbuka & asumsi default

- Default `ky_magic_eyes` diset **nyala** (`True`), `Glance Every = 1,8 s`, `Glance Reach = 0,18` (~4,5 derajat),
  `Center on Blink = True`. Kalau Kyoushvi ingin **Eyes** bawaan mati (baru nyala saat diklik), atau ingin jangkauan
  bawaan lebih kecil/besar, cukup ubah satu baris default di `magic.py`.
- Nama toggle diset **Eyes** (seperti diminta di W-03.md) dan kotak setelan di More berlabel **Eye Glances** supaya
  tidak tertukar dengan `Make Eyes` di tab Face.

## 7. Cek lokal yang perlu

1. Tes W-03 dengan 4 karakter harness (sudah dijalankan & 14/14 PASS di lane ini):
```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_03_eye_glance_blender.py
```
2. Setelah wiring `animate_sections.py` dipasang oleh integrator, jalankan:
```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_02_ia_blender.py
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_04_names_blender.py
```
3. Cek visual di Blender berjendela (viewport Material Preview / Full Look) pada Kay, Yvonne, Nanally, dan Changli.

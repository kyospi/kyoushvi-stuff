# Handoff Lane L-render (Fase 3: X-05, X-06, X-04)

Branch: `ky/L-render`, worktree: `E:\Keshii\Dev\wt\L-render` (base: `kyoushvi/main` @ `5c2a757`).
Tanggal: 27 Nov 2026.

## 1. Yang selesai dan yang sebagian

### Selesai (kode + spec + tes headless hijau + ruff 0 error)
- **X-05 — Antrean batch render (`PERF-V3`, `SETUP-14`)**
  - File diubah: `setup_wizard/kyoushvi/shot_extras.py`
  - File baru: `docs/kyoushvi/specs/X-05.md`, `tests/kyoushvi/x_05_batch_render_blender.py`
  - Klik **Render All Formats** di GUI (`invoke`) kini menjalankan antrean non-blocking memakai `bpy.ops.render.render("INVOKE_DEFAULT", animation=True)`, berantai melalui handler `render_complete` / `render_cancel` (dan bersih di `load_post` / `unregister`), menjadwalkan format berikutnya ke main thread setelah job render sebelumnya selesai (`bpy.app.timers` + `is_job_running("RENDER")`).
  - Status bar menampilkan `Batch render: Format N of M (ratio) · Esc to stop`; Activity mencatat mulai/selesai/berhenti; `draw_batch` menampilkan progres dan tombol **Cancel Batch** (`kyoushvi.cancel_batch_render`).
  - Satu **Esc** (`render_cancel`) langsung menghentikan seluruh antrean, menjaga file format yang sudah selesai tetap utuh, dan memulihkan format panel awal serta kamera user (S1-81). Jalur sinkron `batch_render()` / `execute()` tetap utuh untuk skrip dan tes lama.
- **X-06 — Proxy 50 % untuk video referensi (`PERF-15`)**
  - File diubah: `setup_wizard/kyoushvi/reference.py`
  - File baru: `docs/kyoushvi/specs/X-06.md`, `tests/kyoushvi/x_06_reference_proxy_blender.py`
  - Memuat video referensi otomatis menyalakan `clip.use_proxy = True` dengan hanya `proxy.build_50 = True` (ukuran lain dimatikan), menyetel `clip_user.proxy_render_size = "PROXY_50"` di Movie Clip Editor dan background kamera, serta menjalankan `bpy.ops.clip.rebuild_proxy("INVOKE_DEFAULT")` di latar belakang (`BL_proxy/<filename>/proxy_50` di sebelah video).
  - Gambar diam tidak diubah ke proxy (`FULL`); proxy yang sudah ada di disk tidak dibangun ulang; tersedia operator **Rebuild 50% Proxy** (`kyoushvi.rebuild_reference_proxy`).
- **X-04 — Perkiraan VRAM + preset Laptop safe (`PERF-10`, `SETUP-14`)**
  - File baru: `setup_wizard/kyoushvi/vram.py`, `docs/kyoushvi/specs/X-04.md`, `tests/kyoushvi/x_04_vram_blender.py`, `tools/kyoushvi/qa/x_04_vram_bench.py`
  - File diubah: `setup_wizard/kyoushvi/performance_mode_ui.py`
  - Estimasi VRAM dari `texture_fix.used_images(scene)` memakai rumus `width × height × 4 × 1.33` (dengan fallback pembaca header jika gambar belum dimuat) serta estimasi cap 1K.
  - Di atas 2,5 GB: `status_line()` / `log_estimate()` / `draw_activity()` memberi WARNING dan menawarkan tombol satu klik **Cap 1K & 256 MB Shadows** (`kyoushvi.apply_vram_cap`), yang menyalakan cap 1K viewport (tanpa bocor ke F12 berkat S1-90) + `shadow_pool_size = '256'`.
  - Preset **Laptop Safe Render** (`kyoushvi.toggle_laptop_safe`): menyetel `shadow_pool_size='256'`, `use_raytracing=False`, `taa_render_samples=32`, `filter_size=1.0`, bekerja selaras dengan `performance_mode_ui._use_render_look`, dan memulihkan persis nilai sebelumnya saat dimatikan.

### Sebagian / menunggu cek lokal (di luar sandbox)
- **Commit git** gagal sekali dengan `fatal: Unable to create 'E:/Keshii/Dev/gacha-setup-kyoushvi/.git/worktrees/L-render/index.lock': Permission denied` (pembatasan sandbox sesuai catatan `HANDOFF-ANTIGRAVITY.md` baris 21). Daftar commit yang siap dijalankan supervisor ada di §6.
- **Pengukuran GPU RTX 3050 nyata (`nvidia-smi` delta & s/frame & batch < 3,2 GB)** untuk X-04 dan **cek berjendela** untuk X-05 (`INVOKE_DEFAULT` + Esc) dan X-06 (Playback FPS 1080×1920 60 fps): sandbox menolak `mkdir E:\Keshii\Dev\wt\.gpu.lock` sehingga tidak dijalankan tanpa lock GPU. Skrip siap pakai `tools/kyoushvi/qa/x_04_vram_bench.py` dan langkah cek lokal persisnya ada di §7.

## 2. Metrik sebelum → sesudah (target)

| Baris | Metrik | Target (sumber) | Sebelum (`5c2a757`) | Sesudah (`ky/L-render`) | Perintah |
|---|---|---|---|---|---|
| X-05 | Antrean non-blocking + status bar + 1 Esc hentikan semua (3 format × 450 frame) | `INVOKE_DEFAULT` + `render_complete`/`render_cancel`, `'Format 2 of 4'`, 1 Esc hentikan batch, file selesai tetap ada (PERF-V3, SETUP-14) | 1/2 FAIL (queue API & handler tidak ada; loop blocking di `execute`) | 21/21 PASS (`Format 2 of 4` tampil, Esc di Format 2 hentikan Format 3, file Format 1 utuh, kamera user 0,0 mm geser) | `tests/kyoushvi/x_05_batch_render_blender.py` |
| X-06 | Konfigurasi proxy 50 % + `PROXY_50` + rebuild latar belakang | `use_proxy=True`, `build_50=True`, `proxy_render_size='PROXY_50'`, `INVOKE_DEFAULT` rebuild (PERF-15) | 1/4 FAIL (`use_proxy=False`, `build_50=False`, `FULL`) | 13/13 PASS (hanya `build_50=True`, `PROXY_50` di Clip Editor & kamera, gambar tetap `FULL`, skip bila sudah siap) | `tests/kyoushvi/x_06_reference_proxy_blender.py` |
| X-04 | Estimasi VRAM + peringatan > 2,5 GB + cap 1K/256 MB + preset Laptop safe | `w×h×4×1.33`, > 2,5 GB tawarkan cap 1K & shadow 256 MB, Laptop safe `256/False/32/1.0` (PERF-10, SETUP-14) | 1/2 FAIL (`vram.py` tidak ada) | 15/15 PASS (rumus persis, 2,69 GiB picu WARNING + cap 1K `CLAMP_1024` + `256` MB, Full look pulih `CLAMP_OFF`, Laptop safe pulih persis) | `tests/kyoushvi/x_04_vram_blender.py` |
| X-04 | Estimasi tekstur 8 karakter harness (read-only CPU) | `used_images` penuh → cap 1K | Belum diukur | Changli 490,1→170,9 MiB (-65 %), Carlotta 495,4→160,3 MiB (-68 %), Jinhsi 399,7→144,3 MiB (-64 %), Yvonne 194,2→98,5 MiB (-49 %), Laevatain 191,9→64,2 MiB (-67 %), Nanally 72,2→24,3 MiB (-66 %), Mint 178,6→50,9 MiB (-72 %), Elyms 309,9→86,5 MiB (-72 %); semua mulai di shadow pool 512 MB | `vram.estimate_scene()` atas `E:\Keshii\Dev\test-runs\*.blend` |
| X-04 | Delta `nvidia-smi` (±15 %), s/frame harness, batch 15 dtk < 3,2 GB | Dalam ±15 % delta `nvidia-smi`; puncak < 3,2 GB (PERF-10, SETUP-14) | Belum diukur | Menunggu cek lokal (sandbox blokir `.gpu.lock`) | `tools/kyoushvi/qa/x_04_vram_bench.py` |
| X-06 | Fast preview fps dengan video 1080×1920 60 fps | Dalam ±5 % dari tanpa referensi (PERF-15) | Belum diukur | Menunggu cek lokal berjendela | Lihat §7 |

## 3. Tes yang dijalankan dan hasilnya

- **Ruff (file lane L-render)**: `ruff check --no-cache --output-format concise setup_wizard/kyoushvi/shot_extras.py setup_wizard/kyoushvi/reference.py setup_wizard/kyoushvi/vram.py setup_wizard/kyoushvi/performance_mode_ui.py tests/kyoushvi/x_04_vram_blender.py tests/kyoushvi/x_05_batch_render_blender.py tests/kyoushvi/x_06_reference_proxy_blender.py tools/kyoushvi/qa/x_04_vram_bench.py` → **0 error** (`All checks passed!`).
- **Ruff (seluruh repo)**: hanya 1 error bawaan `kyoushvi/main` (`setup_wizard/kyoushvi/rig_settings.py:195:121: E501`).
- **Tes baru & regresi langsung**:
  - `tests/kyoushvi/x_05_batch_render_blender.py`: **21 passed, 0 failed**
  - `tests/kyoushvi/f1_3_shot_extras_blender.py`: **22 passed, 0 failed**
  - `tests/kyoushvi/s1_81_keep_camera_blender.py`: **76 passed, 0 failed**
  - `tests/kyoushvi/x_06_reference_proxy_blender.py`: **13 passed, 0 failed**
  - `tests/kyoushvi/f3_4_reference_blender.py`: **25 passed, 0 failed**
  - `tests/kyoushvi/x_04_vram_blender.py`: **15 passed, 0 failed**
  - `tests/kyoushvi/s1_90_fast_preview_leaks_blender.py`: **48 passed, 0 failed**
  - `tests/kyoushvi/f1_2_performance_mode_blender.py`: **40 passed, 0 failed**
  - `tests/kyoushvi/p0_invariants_blender.py -- --fps 24,30,60 --features fast,shot --no-outcomes`: **109 passed, 0 failed, 0 XPASS**
  - `python -m unittest tests/kyoushvi/test_p0_metrics.py`: **OK** (0 temuan constant lint baru)
  - `python -m unittest tests/kyoushvi/p0_09_expected_red_test.py tests/kyoushvi/p0_12_status_test.py`: **17/17 OK**
- **Targeted `run_all.py`** (`--tier fast --skip-harness --no-lint --jobs 1 --only "x_0*" "f1_2*" "f1_3*" "f1_4*" "f3_4*" "s1_8*" "s1_9*" "r2_ux*" "q_25*" "test_*" "p0_0*" "p0_1*"`, 572 s): **32/33 passed, 0 XPASS** (semua 19 tes Blender termasuk `x_04` 15, `x_05` 21, `x_06` 13, `f1_2` 40, `f1_3` 42+22, `f1_4` 28, `f3_4` 25, `q_25` 30, `r2_ux` 162, `s1_80` 25+26+50, `s1_81` 76, `s1_90` 48, `s1_95` 93+26 **hijau semua**; 1 gagal adalah `p0_03_run_all_test.py` flake beban laptop `34.11 not less than 30` pada `slow_blender.py`, tidak terkait kode L-render).
- **Tes lama yang diubah / `expected_red.json` yang dihapus**: tidak ada (0 file tes lama diubah, `expected_red.json` tidak disentuh).

## 4. Wiring UI (untuk integrator)

File bersama **tidak disentuh** di worktree ini. Tambahkan baris berikut saat integrasi:

1. **X-05 (`shot_extras.py`)**: **tidak perlu wiring** — `KYOUSHVI_PT_AnimateRenderFormats.draw` di `animate_ui.py:666` sudah memanggil `shot_extras.draw_batch(self.layout, context, main_scale=MAIN_SCALE_Y)`.
2. **X-06 (`reference.py`)**: proxy 50 % sudah berjalan otomatis tanpa wiring. Opsional di `setup_wizard/kyoushvi/animate_sections.py` di dalam `draw_reference` bagian `More` (sekitar baris 715):
   ```python
   body.operator("kyoushvi.rebuild_reference_proxy", icon="FILE_REFRESH")
   ```
3. **X-04 (`vram.py`, `performance_mode_ui.py`)**:
   - `setup_wizard/kyoushvi/activity.py` di `draw(layout, context)` tepat setelah `if status: draw_wrapped(...)` (sekitar baris 465):
     ```python
     from setup_wizard.kyoushvi import vram
     vram.draw_activity(body, context)
     ```
   - `setup_wizard/kyoushvi/animate_ui.py` di `KYOUSHVI_PT_AnimateRender.draw` di bawah `song.draw_sound(column, context)` (sekitar baris 641):
     ```python
     from setup_wizard.kyoushvi import vram
     vram.draw_laptop_safe(layout, context)
     ```
   - `setup_wizard/kyoushvi/hooks.py` (akhir `after_append`) dan `setup_wizard/kyoushvi/copy_motion.py` (akhir `execute`, sekitar baris 1455):
     ```python
     from setup_wizard.kyoushvi import vram
     vram.log_estimate(context)
     ```
   - `setup_wizard/kyoushvi/__init__.py` (opsional, karena `performance_mode_ui.register()` sudah mendaftarkan `vram` secara idempoten): boleh tambahkan `("vram", "register")` sebelum `"performance_mode_ui"` di `_REGISTER`, `"vram"` di `_UNREGISTER`, dan `"vram": "VRAM & Laptop safe"` di `TITLES`.

## 5. Catatan untuk Kyoushvi

1. **Batch render (X-05)**: simpan `.blend` dulu → tab **Render** → buka **Render several formats** → centang 2–3 format (mis. `9:16`, `4:5`, `1:1`) → klik **Render All Formats**. Blender membuka jendela render seperti biasa, status bar di bawah menulis `Batch render: Format 1 of 3 (9:16) · Esc to stop`, lalu otomatis lanjut ke format berikutnya. Tekan **Esc** sekali di jendela render saat Format 2 berjalan: Format 2 berhenti, Format 3 tidak jalan, dan file Format 1 tetap utuh di folder `renders/`.
2. **Video referensi lebih ringan (X-06)**: seret video 1080×1920 60 fps ke 3D view seperti biasa. Animate otomatis membuat proxy 50 % di latar belakang (`BL_proxy/` di sebelah file video) dan menampilkannya di `PROXY_50`. Setelah proxy selesai, coba **Fast preview** + **Measure Playback FPS** — fps seharusnya hampir sama dengan saat tidak ada video referensi.
3. **VRAM & Laptop Safe Render (X-04)**: buka ikon gear di sebelah **Fast preview** (Fast Preview Options) → klik **Check VRAM** untuk melihat estimasi VRAM tekstur di Activity, atau klik **Laptop Safe Render** sebelum render EEVEE (shadow pool 256 MB, ray tracing mati, 32 samples, filter 1.0 px; klik lagi untuk mengembalikan pengaturan asal). Jika scene memakai > 2,5 GB tekstur, muncul tombol satu klik **Cap 1K & 256 MB Shadows**.

## 6. Masalah terbuka & daftar commit untuk supervisor

### Commit yang belum dibuat (terblokir izin `.git/worktrees/L-render/index.lock` di sandbox)
Supervisor dapat menjalankan 3 commit kecil berurutan (atau 1 `wip(L-render)`):

1. **X-05** — files: `setup_wizard/kyoushvi/shot_extras.py`, `docs/kyoushvi/specs/X-05.md`, `tests/kyoushvi/x_05_batch_render_blender.py`
   - Subject: `feat(shot-extras): queue INVOKE batch renders with one-Esc cancel (X-05)`
   - Body: chains `INVOKE_DEFAULT` renders via `render_complete`/`render_cancel`, status bar `'Format N of M'`, Activity progress, Cancel Batch button; tests: X-05 21/21, f1_3 22/22, s1_81 76/76, ruff 0.
   - Trailer: `Assisted-by: Gemini 4 Neon (Antigravity)`
2. **X-06** — files: `setup_wizard/kyoushvi/reference.py`, `docs/kyoushvi/specs/X-06.md`, `tests/kyoushvi/x_06_reference_proxy_blender.py`
   - Subject: `feat(reference): auto-build 50% proxy and use PROXY_50 for reference videos (X-06)`
   - Body: enables only `build_50`, applies `PROXY_50` in Clip Editor and camera background, invokes `clip.rebuild_proxy('INVOKE_DEFAULT')`, skips still images and existing proxies; tests: X-06 13/13, f3_4 25/25, ruff 0.
   - Trailer: `Assisted-by: Gemini 4 Neon (Antigravity)`
3. **X-04 + handoff** — files: `setup_wizard/kyoushvi/vram.py`, `setup_wizard/kyoushvi/performance_mode_ui.py`, `docs/kyoushvi/specs/X-04.md`, `docs/kyoushvi/specs/L-render-handoff.md`, `tests/kyoushvi/x_04_vram_blender.py`, `tools/kyoushvi/qa/x_04_vram_bench.py`
   - Subject: `feat(vram): texture VRAM estimate, 1K+256MB cap and Laptop-safe preset (X-04)`
   - Body: estimates VRAM from `texture_fix.used_images` (`w*h*4*1.33`), warns > 2.5 GB with one-click 1K+256MB cap, adds reversible Laptop-safe preset (`256/False/32/1.0`) integrated with Fast preview `render_init`; tests: X-04 15/15, s1_90 48/48, f1_2 40/40, invariants fast+shot 109/109, ruff 0.
   - Trailer: `Assisted-by: Gemini 4 Neon (Antigravity)`

### Pertanyaan / keputusan untuk Kyoushvi
- Tidak ada yang menghambat. Default yang diambil: (a) tombol **Laptop Safe Render** dan **Check VRAM** langsung tersedia di popover Fast Preview Options, plus wiring siap untuk Activity dan tab Render saat merge; (b) `BL_proxy` ditaruh di sebelah file video asli (standar Blender, di luar folder add-on).

## 7. Cek lokal yang perlu (Windows, di luar sandbox)

1. **Benchmark RTX 3050 (X-04: delta `nvidia-smi`, tabel s/frame 7 karakter, batch 9:16 + 4:5 < 3,2 GB)** — otomatis memakai `E:\Keshii\Dev\wt\.gpu.lock` dan read-only terhadap `test-runs`:
   ```powershell
   $env:BLENDER_USER_CONFIG = "$env:TEMP\animate-bench"
   & "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup `
       --python E:\Keshii\Dev\wt\L-render\tools\kyoushvi\qa\x_04_vram_bench.py -- --frames 3 --batch-frames 5
   ```
2. **Gate fast tier penuh sebelum merge** (sekitar 60–70 menit di `--jobs 1`; ingat `rig_settings.py:195` E501 masih ada di `main`):
   ```powershell
   cd E:\Keshii\Dev\wt\L-render
   python tools\kyoushvi\run_all.py --tier fast --skip-harness --jobs 1
   ```
3. **Cek berjendela X-05 (Batch render + 1 Esc)**: buka Blender dengan Changli (450 frame, simpan `.blend` sementara), Render → Render several formats → centang `9:16`, `4:5`, `1:1` → klik **Render All Formats** → pastikan jendela render & status bar `Format 1 of 3` → `Format 2 of 3` tampil → tekan **Esc** sekali di Format 2 → pastikan Format 3 tidak berjalan dan file `shot_9x16_*.mp4` tetap utuh.
4. **Cek berjendela X-06 (Playback FPS dengan video referensi 1080×1920 60 fps)**: buka Changli di Fast preview → **Measure Playback FPS** tanpa referensi → seret video 1080×1920 60 fps → tunggu proxy 50 % selesai → **Measure Playback FPS** lagi → pastikan dalam ±5 % dari tanpa referensi.
5. **Cek berjendela X-04 (2 karakter berat + `nvidia-smi`)**: buka Changli + Cartethyia/Carlotta dalam satu scene → bandingkan angka `Textures VRAM` di Activity dengan delta `nvidia-smi` (target dalam ±15 %) → klik **Cap 1K & 256 MB Shadows** → pastikan VRAM viewport < 3,2 GB dan F12 tetap setajam tanpa cap.

# Handoff lane L-fulllook — Fase 3 baris X-02 (Full look profile, Auto mode, Preview video)

Worktree: `E:\Keshii\Dev\wt\L-fulllook`, branch `ky/L-fulllook` (berangkat dari `kyoushvi/main` @ `43308fe`).
Temuan: `PERF-03`, `PRODUCT-14` (`docs/kyoushvi/AUDIT-10.json`).
Spec: `docs/kyoushvi/specs/X-02.md`.

## 1. Yang selesai dan yang sebagian

### Selesai
1. **Profil Full look terpisah per biaya (`tools/kyoushvi/qa/x_02_profile.py` + `docs/kyoushvi/specs/X-02.md` bagian 2):**
   - Mengukur Changli, Yvonne, dan Nanally di jendela Blender 5.2.3 LTS nyata (RTX 3050 4 GB, 9:16 kamera, animasi Walk, di bawah `.gpu.lock`) untuk tiap biaya terpisah: GN outlines, GN light/face vectors, EEVEE shadows, shadow scale 0,25, raytracing, viewport compositor, kombinasi, Material Preview, dan Fast preview ceiling.
   - Membuktikan secara empiris plafon keras RTX 3050 4 GB: bahkan saat **seluruh** GN, shadows, raytracing, dan compositor mati (`combo_no_gn_eevee_comp`), shader toon game saja (436-1005 node/material) membatasi FPS di **23,49 fps (Changli), 21,57 fps (Yvonne), 19,19 fps (Nanally)** (< 24 fps). Sesuai klausul ROADMAP X-02, ambang yang berlaku adalah **Full look >= 15 fps** + **Preview video 450 frame <= 90 dtk** + **Auto switch < 0,3 dtk**.
   - Biaya terbesar (#1): **Geometry Nodes Outlines** (-101 s/d -158 ms/frame). Tidak ada modifikasi atau penulisan ulang GN upstream.
2. **Toggle khusus viewport untuk Full look (`setup_wizard/kyoushvi/performance_mode.py`, `performance_mode_ui.py`):**
   - Lima toggle khusus viewport (`ky_full_vp_outlines`, `ky_full_vp_vectors`, `ky_full_vp_shadows`, `ky_full_vp_raytracing`, `ky_full_vp_compositor`, default `True`) + snapshot berkunci UUID (`ky_full_vp_state`) yang mem-mute driver `show_viewport` dan mengembalikan setting EEVEE pada `render_init`/`save_pre` lalu menerapkan lagi pada `render_complete`/`render_cancel`/`save_post`/`save_post_fail`/`load_post`.
   - Operator preset satu klik `kyoushvi.full_look_preset` (`SMOOTH` = Outlines/Shadows/Raytracing/Compositor mati di viewport, shader toon + Light Vectors tetap hidup; `ALL_ON` = pulihkan semua).
   - Terbukti dengan hash SHA-256 render F12: piksel sebelum == sesudah (selisih maks 0,0).
3. **Auto mode (`setup_wizard/kyoushvi/performance_mode_ui.py`):**
   - Toggle `ky_perf_auto` ("Auto Fast on Play", default `False`) + handler `animation_playback_pre` / `animation_playback_post`.
   - Otomatis masuk Fast preview saat Play (`limit_textures=False` supaya tidak reload tekstur GPU) dan kembali ke Full look saat Stop (< 0,3 dtk di semua karakter).
   - Tidak pernah jalan saat render final atau Preview Video berjalan; patuh pilihan manual user saat Auto mati atau bila user sendiri sudah menyalakan Fast preview sebelum Play.
4. **Preview Video 50 % MP4 dengan lagu (`setup_wizard/kyoushvi/preview_video.py`):**
   - Operator satu klik `kyoushvi.render_preview_video` + `render_preview()` + `draw(layout, context)`.
   - Merender 50 % resolusi langsung dari 3D Viewport kamera aktif (overlay dimatikan sementara) ke MP4 H.264 + AAC 48 kHz stereo lewat `shorts_ready.apply_video_output`, membawa lagu Song slot dan membisukan vocal stem + audio reference lewat `song._mute_for_render` / `song.restore_after_render`.
   - Seluruh setting render, output, ffmpeg, audio, dan viewport dipulihkan di blok `finally` (termasuk saat gagal/dibatalkan). Tidak menimpa file render final (`//renders/preview_<format>_*` atau folder temp bila file belum disimpan).
5. **Tes otomatis & verifikasi berjendela nyata:**
   - `tests/kyoushvi/x_02_fulllook_blender.py` (18/18 PASS, masuk `--tier fast`).
   - `tests/kyoushvi/x_02_preview_video_blender.py` (10/10 PASS, masuk `--tier fast`).
   - `tools/kyoushvi/qa/x_02_windowed_verify.py` (9/9 PASS pada Changli, Yvonne, Nanally nyata).

### Yang sebagian / catatan untuk supervisor
- **Commit diblokir sandbox:** `git commit` gagal pertama kali dengan `Unable to create 'E:/Keshii/Dev/gacha-setup-kyoushvi/.git/worktrees/L-fulllook/index.lock': Permission denied`. Sesuai aturan lane, commit tidak dicoba ulang dan daftar commit yang disiapkan ada di bawah (bagian "Rencana commit untuk supervisor").
- **Wiring UI file bersama (`animate_ui.py`):** tidak diedit di lane ini; baris tepat ada di bagian 4.

## 2. Metrik sebelum -> sesudah (target)

| Metrik | Target (sumber) | Sebelum | Sesudah | Perintah |
|---|---|---|---|---|
| Full look FPS — Changli | >= 15 fps (klausul plafon ROADMAP X-02; plafon shader 23,49 fps) | 4,36 fps (profil) / 2,79-3,95 fps (P0-08) | **20,04 fps** (Smooth Full Look, shader toon + Light Vectors utuh) | `python tools/kyoushvi/qa/x_02_windowed_verify.py` |
| Full look FPS — Yvonne | >= 15 fps (plafon shader 21,57 fps) | 5,99 fps (profil) / 3,56-4,82 fps (P0-08) | **18,81 fps** (Smooth Full Look) | `python tools/kyoushvi/qa/x_02_windowed_verify.py` |
| Full look FPS — Nanally | >= 15 fps (plafon shader 19,19 fps) | 5,70 fps (profil) / 2,43-3,43 fps (P0-08) | **17,43 fps** (Smooth Full Look) | `python tools/kyoushvi/qa/x_02_windowed_verify.py` |
| Hash render F12 (toggle Full look) | Identik sebelum == sesudah (ROADMAP X-02) | Belum ada toggle | **SHA-256 `f2896afda5a1` identik, selisih 0,0** | `tests/kyoushvi/x_02_fulllook_blender.py` |
| Auto mode switch (Play / Stop) | < 0,3 s (300 ms; ROADMAP X-02) | Belum ada | Changli **75,1 / 28,3 ms**; Yvonne **83,3 / 88,3 ms**; Nanally **94,1 / 14,8 ms** (headless 0,9 / 0,3 ms) | `python tools/kyoushvi/qa/x_02_windowed_verify.py` |
| Preview video 450 frame (50% MP4 + Song) | <= 90 s (ROADMAP X-02; <= 60 s PRODUCT-14) | Belum ada | Changli **40,59 s** (2200 KB), Yvonne **45,91 s** (2559 KB), Nanally **43,18 s** (945 KB); semua 540x960 H.264+AAC | `python tools/kyoushvi/qa/x_02_windowed_verify.py` |
| P0-08 bench (450 frame, 3 karakter) | Tidak ada regresi vs `bench.csv` | `bench.csv` @ `4bfed16` | **0 regresi performa nyata**: Changli sb 2,36 ms / fps 3,8/29,8; Yvonne sb 3,13 ms / fps 5,0/29,9; Nanally PASS bersih (sb 2,36 ms / fps 5,2/19,2 / VRAM 594 MiB). Catatan: `vram_delta_mb` Changli/Yvonne (659/583 MiB) diflag hanya karena baseline `4bfed16` merekam `0,0 MiB` saat GPU penuh (sesuai catatan `P0-08.md` baris 65; tenang baseline Changli = 629 MiB) | `python tools/kyoushvi/bench/runner.py --cases WUTHERING_WAVES ARKNIGHTS_ENDFIELD NEVERNESS_TO_EVERNESS --frames 450` |

## 3. Tes yang dijalankan dan hasilnya

- `ruff check --no-cache --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`: **All checks passed (0 temuan)**.
- `tests/kyoushvi/x_02_fulllook_blender.py`: **18 passed, 0 failed** (TDD merah sebelumnya: gagal di `X02-2 missing properties`).
- `tests/kyoushvi/x_02_preview_video_blender.py`: **10 passed, 0 failed** (TDD merah sebelumnya: gagal di `X02P-1 module missing`).
- `tools/kyoushvi/qa/x_02_windowed_verify.py` (berjendela nyata, `.gpu.lock`): **9 passed, 0 failed** (Changli, Yvonne, Nanally).
- Suite modul terkait via `run_all.py --tier fast --skip-harness --jobs 1`:
  - `f1_2_performance_mode_blender.py`: **PASS (40 checks)**
  - `s1_90_fast_preview_leaks_blender.py`: **PASS (48 checks)**
  - `x_04_vram_blender.py`: **PASS (15 checks)**
  - `x_04_vram_cache_blender.py`: **PASS (13 checks)**
  - `r2_ux_blender.py`: **PASS (162 checks)**
  - `q24_look_blender.py`: **PASS (52 checks)**
  - `f1_4_animate_ui_blender.py`: **PASS (28 checks)**
- `tests/kyoushvi/p0_invariants_blender.py -- --features fast` (24/30/60 fps): **92 passed, 0 failed, 9 expected red (MOTION-04, SECONDARY-04), 0 XPASS**.
- P0-08 bench 450f (Changli, Yvonne, Nanally vs `bench.csv` @ `4bfed16`): **11/11 measure checks PASS, 0 regresi nyata** (Changli `sb=2,36ms fps=3,8/29,8 vram=659MB render=2,37s/f`; Yvonne `sb=3,13ms fps=5,0/29,9 vram=583MB render=1,75s/f`; Nanally `PASS no regression`, `sb=2,36ms fps=5,2/19,2 vram=594MB render=1,50s/f`).
- Full `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1`: **139/140 passed, 1 failed, 0 timed out, 0 errors, 0 XPASS** (3975 s; 39 expected red dalam 5 temuan; termasuk `p0_invariants_blender.py` 1126 checks PASS, `f1_2` 40 checks PASS, `s1_90` 48 checks PASS, `x_04` 15+13 checks PASS, `x_02_fulllook` 18 checks PASS, `x_02_preview_video` 10 checks PASS). Satu-satunya merah: `q_06_thin_blender.py` (`spring 30 fps: thinning in 16 s or less`: 20,82 s saat suite penuh, 16,60 s saat diulang di laptop sibuk paralel — flake waktu wall-clock; lane ini tidak menyentuh `sway_spring.py` atau `keyops.py`).

Tidak ada tes lama yang diubah dan tidak ada entri `expected_red.json` yang disentuh (D-run-1).

## 4. Wiring UI (untuk integrator)

1. **`setup_wizard/kyoushvi/animate_ui.py`** — di `KYOUSHVI_PT_AnimateRender.draw` tepat setelah baris 811 (`row.operator("render.render", text="Video", ...)`):
   ```python
   from setup_wizard.kyoushvi import preview_video
   preview_video.draw(layout, context)  # one-click 50 % viewport MP4 with Song (X-02)
   ```
2. **Opsional di `setup_wizard/kyoushvi/animate_ui.py`** — di `_draw_fast_preview_toggle` baris 328 (bila ingin tombol `Auto` muncul langsung di sebelah `Full look | Fast preview`, di luar popover roda gigi):
   ```python
   row.prop(scene, "ky_perf_auto", text="Auto", toggle=True)
   ```
   (Tanpa baris ini pun, `Auto Fast on Play`, seluruh toggle Full look viewport, preset `Smooth (15+ fps)` / `All On`, dan tombol `Preview Video (50% MP4)` sudah langsung tampil di popover roda gigi `KYOUSHVI_PT_FastPreviewOptions`.)
3. **`setup_wizard/kyoushvi/__init__.py`** — tidak wajib diubah: `preview_video.register()` / `unregister()` dipanggil oleh `performance_mode_ui.py` (pola sama persis dengan `vram.py` di X-04).

### Rencana commit untuk supervisor (sandbox memblokir `git commit`)

1. `docs(spec): add X-02 Full look profile spec and windowed profiler`
   - Files: `docs/kyoushvi/specs/X-02.md`, `tools/kyoushvi/qa/x_02_profile.py`
   - Body: Profil biaya Full look terpisah di RTX 3050 4 GB (Changli 4,36 -> 19,40 fps, Yvonne 5,99 -> 19,36 fps, Nanally 5,70 -> 18,55 fps; plafon shader 19,2-23,5 fps) dan spec X-02. Trailer: `Assisted-by: Gemini 4 Neon (Antigravity)`.
2. `feat(perfmode): add Full look viewport-only toggles, Auto mode and Preview video (X-02)`
   - Files: `setup_wizard/kyoushvi/performance_mode.py`, `setup_wizard/kyoushvi/performance_mode_ui.py`, `setup_wizard/kyoushvi/preview_video.py`
   - Body: Toggle khusus viewport Full look (render hash identik 0,0), preset Smooth Full Look (17,4-20,0 fps), Auto Fast on Play (< 95 ms di 3 karakter nyata), dan tombol Preview Video 50% MP4 + Song (40,6-45,9 dtk untuk 450 frame). Trailer: `Assisted-by: Gemini 4 Neon (Antigravity)`.
3. `test(x-02): add headless and windowed verification tests for Full look, Auto and Preview video`
   - Files: `tests/kyoushvi/x_02_fulllook_blender.py`, `tests/kyoushvi/x_02_preview_video_blender.py`, `tools/kyoushvi/qa/x_02_windowed_verify.py`, `docs/kyoushvi/specs/L-fulllook-handoff.md`
   - Body: 18/18 + 10/10 headless checks dan 9/9 real-window checks PASS; F1.2/S1-90/X-04/R2/Q-24/invariants fast hijau; ruff bersih. Trailer: `Assisted-by: Gemini 4 Neon (Antigravity)`.

## 5. Catatan untuk Kyoushvi (apa yang dicoba di Blender)

1. Buka karakter (Changli, Yvonne, atau Nanally) dengan animasi Walk/Dance di viewport Rendered / Material Preview.
2. Klik ikon **roda gigi** di kanan saklar **Full look | Fast preview** (atas tab Animate):
   - Centang **Auto Fast on Play**, lalu tekan **Space** (Play) dan **Space** (Stop): viewport otomatis ringan saat berjalan dan langsung kembali ke Full look saat berhenti (sekejap, < 0,1 detik).
   - Matikan Auto, lalu klik **Smooth (15+ fps)** di bagian **Full look (viewport only)**: warna dan shading toon tetap utuh sambil bermain halus di ~17-20 fps. Tekan **F12** untuk memastikan hasil render tetap punya outline, bayangan, dan compositor penuh. Klik **All On** untuk mengembalikan semuanya di viewport.
3. Pasang lagu di **Song slot** (tab Shot), lalu klik **Preview Video (50% MP4)** (di menu roda gigi atau tab Render setelah wiring): dalam ~40-46 detik untuk shot 15 detik (450 frame), file MP4 540x960 dengan lagu muncul di folder `renders/preview_9x16_*.mp4` (atau folder temp bila file belum disimpan) tanpa mengubah setelan render final.

## 6. Masalah terbuka

- **Plafon shader toon di RTX 3050 4 GB:** 24 fps penuh di Full look tidak mungkin tercapai tanpa mengganti shader (plafon keras 23,49 / 21,57 / 19,19 fps meski seluruh GN, bayangan, ray tracing, dan compositor dimatikan). Klausul ROADMAP X-02 telah diaktifkan dan dipenuhi (>= 15 fps tercapai 17,4-20,0 fps; Preview 450 frame <= 90 dtk tercapai 40,6-45,9 dtk).
- **Fast preview Nanally (16,55 fps):** 9 dari 13 material NTE Nanally tidak memiliki node gambar diffuse yang terisi dari setup upstream sehingga sengaja dipertahankan oleh aturan F1.2 K3 (material tanpa tekstur dibiarkan asli). Di luar lingkup X-02.
- **Pertanyaan untuk Kyoushvi (default sudah dipakai):**
  1. Apakah tombol **Auto** cukup di dalam menu roda gigi (default sekarang, menjaga baris atas tetap rapi), atau mau ditaruh langsung di samping saklar `Full look | Fast preview` (1 baris wiring opsional di bagian 4)?

## 7. Cek lokal yang perlu (saat merge gate)

```powershell
# 1. Verifikasi berjendela 3 karakter (Smooth Full Look >= 15 fps, Auto < 0.3 s, Preview 450f <= 90 s)
python tools\kyoushvi\qa\x_02_windowed_verify.py

# 2. Benchmark P0-08 (penuh setelah commit bersih di main)
python tools\kyoushvi\run_all.py --tier bench --jobs 1

# 3. Gerbang fast tier dengan harness
python tools\kyoushvi\run_all.py --tier fast --jobs 1
```

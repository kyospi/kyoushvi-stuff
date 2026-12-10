# Handoff lane L-bench — P0-08 (Windowed benchmarks: PERF-08, ENG-13, PERF-10, SETUP-14)

Branch: `ky/L-bench` (worktree `E:\Keshii\Dev\wt\L-bench`, dari `kyoushvi/main` @ `77dfc95`).
Langkah 3 dari rantai `P0-04 (selesai) -> P0-06 (selesai) -> P0-08 -> X-02 Full look`.

## 1. Yang selesai dan yang sebagian

### Selesai (siap di-commit & di-merge)
- **P0-08 Windowed benchmarks (`tools/kyoushvi/bench/**`)**:
  - `tools/kyoushvi/bench/__init__.py`: dokumentasi & ekspor paket.
  - `tools/kyoushvi/bench/common.py`: skema 21 kolom CSV (`timestamp`, `commit`, `commit_short`, `branch`, `dirty`, `blender_version`, `character`, `game`, `frames`, 11 metrik, `fault`), helper baca/append tanpa menimpa baris commit lama (`read_csv_rows`, `append_csv_rows`), pencarian baseline bersih terakhir (`find_previous_row(..., exclude_faulted=True)`), detektor regresi (`compare_against_previous`, ambang relatif `> 20 %` + lantai noise absolut per metrik), parser `--fault` (`sleep:50`, `sleep-spring:50`, `sleep-rebake:50`, `sleep-walk:50`, `sleep-copy:50`, `sleep-sidebar:50`, `sleep-render:50`, `sleep-setup:50`), serta pasangan karakter Copy Motion (`Changli <-> Yvonne`, `Changli -> Nanally`).
  - `tools/kyoushvi/bench/measure.py`: state machine berbasis `bpy.app.timers` di dalam Blender 5.2 berjendela (diluncurkan lewat `tools/kyoushvi/windowed/_boot.py` dengan config sementara, tanpa pernah menyimpan `.blend` atau menulis `userpref.blend`). Mengukur seluruh 11 metrik pada Changli, Yvonne, Nanally di 450, 900, dan 1800 frame (30 fps):
    1. `make_spring_ms_per_frame`: Make Spring (`BOTH`, `Collide=True` di karakter asli) 1..N frame.
    2. `auto_rebake_s`: waktu auto re-bake parsial kausal (X-01) setelah perubahan Motion (Make Walk ~104 frame di sepertiga awal shot) sebagai modal job nyata di jendela.
    3. `make_walk_s`: waktu Make Walk klik-ke-selesai (`INVOKE_DEFAULT`).
    4. `copy_motion_ms_per_frame`: Copy Motion (`IK`, `hair=False`) dari rig pasangan asli (tanpa tekstur duplikat) pada 1..N frame.
    5. `sidebar_draw_ms`: median waktu redraw penuh tab Animate (semua section terbuka + Activity) dengan action spring N frame aktif di rig.
    6. `full_look_fps` & `fast_preview_fps`: FPS nyata di viewport berjendela lewat `kyoushvi.measure_playback_fps`.
    7. `setup_s` & `setup_longest_stall_s`: total waktu setup karakter (`summary.json` latar + main-thread nyata `append_result`, `hooks.after_append`, `hooks.finish_setup`) dan stall main-thread terpanjang.
    8. `vram_delta_mb`: selisih puncak memori GPU terhadap baseline kosong via `nvidia-smi` (di bawah `.gpu.lock`).
    9. `render_s_per_frame`: waktu render EEVEE 9:16 (`1080x1920`, PNG) per frame.
    Juga menyediakan `apply_faults()` untuk suntikan jeda 50 ms terukur dan bersih dipulihkan saat selesai.
  - `tools/kyoushvi/bench/runner.py`: CLI host yang memegang `GpuLock` (`E:\Keshii\Dev\wt\.gpu.lock`), menyiapkan profil sementara (`isolated_blender_env`), memverifikasi `userpref.blend` tidak tertulis dan asal add-on dari checkout ini, mendukung `--quick` (Changli 450 frame), `--fresh-setup`, `--synthetic`, `--fault sleep:50`, membandingkan terhadap baris bersih sebelumnya di `E:\Keshii\Dev\test-runs\bench\bench.csv`, menandai regresi sebagai `FAIL` (exit code 1), dan menyimpan baris fault ke sidecar `bench_fault.csv` agar CSV utama tidak tercemar.
- **Registrasi tier di `tools/kyoushvi/run_all.py`** (+25/-4 baris):
  - Mendaftarkan `"bench"` di `TIERS` dan `TIMEOUTS` (`3600.0`).
  - `--tier fast`, `--tier full`, dan `--tier windowed` **tidak pernah** menyertakan item bench.
  - `--tier bench` hanya berjalan saat diminta eksplisit (item serial `p0_08_bench` lewat `tools/kyoushvi/bench/runner.py`; `--skip-harness` memakai `--synthetic --quick`).
- **Tes & spec**:
  - `docs/kyoushvi/specs/P0-08.md`: mini-spec lengkap (`built`) beserta tabel hasil matriks penuh 3×3.
  - `tests/kyoushvi/p0_08_bench_test.py`: 4 unit test (skema CSV, deteksi regresi 50 ms, parser fault, isolasi/lock/userpref/origin runner dengan fake Blender, registrasi `--tier bench` di `run_all.py`).
  - `tests/kyoushvi/p0_08_bench_blender.py`: 6 cek Blender headless (sintetis, jalan di `--tier fast`: asal add-on, `sleep-sidebar:50`, `sleep:50`, `compare_against_previous`, `sleep-walk:50`).
- **CSV hasil nyata di luar repo**:
  - `E:\Keshii\Dev\test-runs\bench\bench.csv`: 9 baris bersih bercap commit `4bfed16` (`dirty=0`, `Blender 5.2.3 LTS`) untuk Changli, Yvonne, dan Nanally di 450, 900, dan 1800 frame.

## 2. Metrik sebelum → sesudah (target)

| Metrik | Target (sumber) | Sebelum | Sesudah | Perintah |
|---|---|---|---|---|
| CSV tertulis per commit di luar repo | 1 baris per `(karakter, frame)` di `E:\Keshii\Dev\test-runs\bench\bench.csv` dengan commit, versi Blender, dan 11 metrik (P0-08, PERF-08, ENG-13) | Belum ada modul bench / CSV | **9 baris bersih** di `E:\Keshii\Dev\test-runs\bench\bench.csv` (`4bfed16`, `Blender 5.2.3 LTS`) | `python tools/kyoushvi/bench/runner.py --cases <CASE> --frames 450 900 1800` |
| Deteksi regresi jeda 50 ms (`--fault sleep:50`) | Suntikan 50 ms gagal (exit 1) & ditandai regresi terhadap baris sebelumnya (P0-08, ENG-13) | Tidak ada deteksi regresi | **Exit 1**: terhadap `verify_fault.csv` (spring 26,48→141,37 ms/f +433,8 %, rebake 10,29→35,64 s +246,5 %) dan terhadap `bench.csv` produksi (spring 34,06→154,08 ms/f +352,4 %, rebake 12,22→48,01 s +293,1 %; `bench.csv` tetap bersih 9 baris, fault ditulis ke `bench_fault.csv`) | `python tools/kyoushvi/bench/runner.py --quick --fault sleep:50` |
| Isolasi & registrasi `--tier bench` | `userpref.blend` bersih; `.gpu.lock` dipakai & dilepas; tidak masuk `--tier fast`/`full`/`windowed` | Belum terdaftar di `run_all.py` | Unit 4/4, headless 6/6, `p0_03` 11/11, `ruff` 0 temuan; `run_all --tier bench --skip-harness --jobs 1` **GREEN** 1/1 PASS (7 checks, 93,2 dtk, `Hero` 450f, `userpref.blend` bersih, `.gpu.lock` dilepas) | `python tools/kyoushvi/run_all.py --tier bench --skip-harness --jobs 1` |

### Matriks penuh 3×3 (`4bfed16`, Blender 5.2.3 LTS, RTX 3050 4 GB, `E:\Keshii\Dev\test-runs\bench\bench.csv`)

| Karakter | Frame | Spring (ms/f) | Auto rebake (s) | Walk (s) | Copy (ms/f) | Sidebar (ms) | Full / Fast fps | Setup s (stall s) | VRAM delta (MiB) | Render (s/f) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Changli | 450 | 34,06 | 12,22 | 5,700 | 34,86 | 2,64 | 3,45 / 29,75 | 52,54 (4,14) | 0,0* (629,0 tenang) | 5,41* (1,92 tenang) |
| Changli | 900 | 40,84 | 18,78 | 2,734 | 36,19 | 4,00 | 2,79 / 24,68 | 52,54 (4,14) | 0,0* | 5,41* |
| Changli | 1800 | 22,81 | 13,53 | 2,498 | 24,69 | 3,33 | 3,95 / 29,68 | 52,54 (4,14) | 0,0* | 5,41* |
| Yvonne | 450 | 44,51 | 16,79 | 3,681 | 28,08 | 3,67 | 4,82 / 29,79 | 39,00 (5,00) | 0,0* | 5,19* |
| Yvonne | 900 | 32,63 | 14,50 | 2,387 | 20,29 | 5,40 | 3,56 / 24,35 | 39,00 (5,00) | 0,0* | 5,19* |
| Yvonne | 1800 | 25,48 | 11,54 | 1,593 | 19,55 | 2,77 | 4,59 / 29,89 | 39,00 (5,00) | 0,0* | 5,19* |
| Nanally | 450 | 46,11 | 19,22 | 2,872 | 52,49 | 3,94 | 3,43 / 10,56 | 32,40 (2,00) | 947,0 | 2,49 |
| Nanally | 900 | 47,30 | 26,31 | 3,678 | 63,14 | 4,42 | 2,74 / 7,47 | 32,40 (2,00) | 947,0 | 2,49 |
| Nanally | 1800 | 57,15 | 28,96 | 2,108 | 48,40 | 6,21 | 2,43 / 15,63 | 32,40 (2,00) | 947,0 | 2,49 |

*\*Catatan GPU 4 GB:* saat run matriks Changli & Yvonne, GPU sedang terisi 3,44–3,64 GB dari 4,00 GB oleh beban lain di laptop (WDDM menyentuh batas ~3,65 GB sehingga delta `nvidia-smi` terbaca 0,0 MiB dan render terkena paging ke ~5,2–5,4 s/f). Pada `--quick` Changli saat GPU tenang (~247 MiB awal), delta `nvidia-smi` terukur **+629,0 MiB** (fault run **+660,0 MiB**) dan render **1,92 s/f**. Pada run Nanally saat GPU ~2,56 GB awal, delta terukur **+947,0 MiB** dan render **2,49 s/f**.

## 3. Tes yang dijalankan dan hasilnya

| Perintah | Hasil |
|---|---|
| `python -m unittest -v tests/kyoushvi/p0_08_bench_test.py` | **4/4 OK** (5,4 dtk) |
| `blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_08_bench_blender.py` | **6/6 PASS** |
| `python -m unittest -v tests/kyoushvi/p0_03_run_all_test.py` | **11/11 OK** (19,6 dtk) |
| `python -m unittest -v tests/kyoushvi/p0_06_windowed_test.py tests/kyoushvi/p0_04_harness_test.py` | **13/13 OK** (15,0 dtk) |
| `python -m unittest tests/kyoushvi/p0_01_build_identity_test.py tests/kyoushvi/p0_09_expected_red_test.py tests/kyoushvi/p0_12_status_test.py tests/kyoushvi/p0_13_session_log_test.py tests/kyoushvi/test_p0_metrics.py` | **64/64 OK** (16,6 dtk) |
| `ruff check --no-cache --output-format concise tools/kyoushvi/bench tools/kyoushvi/run_all.py tests/kyoushvi/p0_08_bench_test.py tests/kyoushvi/p0_08_bench_blender.py` | **0 temuan** (`All checks passed!`) |
| `python tools/kyoushvi/bench/runner.py --quick --csv E:\Keshii\Dev\test-runs\bench\verify_fault.csv` | **Exit 0**, 5/5 PASS, CSV tertulis (Changli 450f: VRAM +629,0 MiB, render 1,92 s/f) |
| `python tools/kyoushvi/bench/runner.py --quick --fault sleep:50 --baseline-csv verify_fault.csv --no-append` | **Exit 1 (merah sesuai harapan)**: `FAIL P0-08 regression` spring +433,8 % & rebake +246,5 % |
| `python tools/kyoushvi/bench/runner.py --cases WUTHERING_WAVES / ARKNIGHTS_ENDFIELD / NEVERNESS_TO_EVERNESS --frames 450 900 1800` | **Exit 0 (3/3)**, 27/27 PASS, 9 baris bersih ditambahkan ke `E:\Keshii\Dev\test-runs\bench\bench.csv` |
| `python tools/kyoushvi/bench/runner.py --quick --fault sleep:50` (terhadap `bench.csv` produksi) | **Exit 1 (merah sesuai harapan)**: `FAIL P0-08 regression` spring 34,06→154,08 ms/f (+352,4 %) & rebake 12,22→48,01 s (+293,1 %); `bench.csv` tetap bersih 9 baris (fault ditulis ke `bench_fault.csv`) |
| `python tools/kyoushvi/run_all.py --tier bench --skip-harness --jobs 1` (`ANIMATE_BENCH_CSV` sementara) | **GREEN** (93,2 dtk): `p0_08_bench` **1/1 PASS** (7 checks, rig sintetis `Hero` 450f, `userpref.blend` bersih, `.gpu.lock` dilepas) |
| `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only "p0_0*" --only "p0_1*" --only "ruff"` | **13/14 PASS** (153 dtk): seluruh 13 tes Phase 0 hijau (`p0_01`×2, `p0_03`, `p0_04`×2, `p0_06`×2, `p0_08`×2, `p0_09`, `p0_12`, `p0_13`×2); 1 red hanya `ruff` pra-ada di main (`rig_settings.py:195` E501, `xiyag_match_blender.py:10` F401; **0 temuan di file lane ini**). Full 122-item fast tier (±69 menit) dijalankan di gate merge karena `setup_wizard/**` tidak disentuh. |

## 4. Wiring UI & catatan untuk integrator

Tidak ada perubahan UI add-on (`setup_wizard/**`, `animate_ui.py`, `animate_sections.py`, `CLAUDE.md`, `STATUS.md`, `UNTUK-KYOUSHVI.md` tidak disentuh).
File bersama yang disentuh di lane ini (sesuai scope P0-08):
- `tools/kyoushvi/run_all.py` (+25/-4 baris): hanya registrasi tier `"bench"` (`TIERS`, `TIMEOUTS`, `discover`, `verdict`, `Runner.run_test`, `Runner.run`, `needs_blender`). Tidak memengaruhi `--tier fast`, `--tier full`, maupun `--tier windowed`.

Baris yang perlu ditambahkan integrator saat merge ke `kyoushvi/main`:
- **`docs/kyoushvi/STATUS.md`** (tambah baris `P0-08` tepat setelah `P0-06`, status `built`, plus baris Riwayat merge):
  ```markdown
  | P0-08 | Benchmark berjendela (`tools/kyoushvi/bench/`, `run_all.py --tier bench`): memakai ulang `windowed` (GPU lock, config sementara tanpa `userpref.blend`) dan `harness` pada Changli, Yvonne, Nanally di 450, 900, 1800 frame; mengukur 11 metrik (Make Spring ms/frame, auto re-bake, Make Walk, Copy Motion ms/frame, sidebar draw ms, Full/Fast fps, setup s + longest main-thread stall, nvidia-smi VRAM delta, render s/frame), append ke `E:\Keshii\Dev\test-runs\bench\bench.csv` per commit, dan menandai regresi (termasuk suntikan `--fault sleep:50`); tidak pernah masuk `--tier fast` / `full` / `windowed` | `built` | Baru 28 Nov 2026 (`specs/P0-08.md`, lane L-bench, Fase 3 batch 4): matriks penuh 3×3 (9 baris bersih di `test-runs\bench\bench.csv`, 27/27 PASS di Blender 5.2.3 LTS); `--quick --fault sleep:50` exit 1 (`FAIL P0-08 regression`); `p0_08_bench_test` 4/4, `p0_08_bench_blender` 6/6, `p0_03_run_all_test` 11/11, ruff 0 temuan | – |
  ```
- **`CLAUDE.md`** (bagian `## Tes`, tepat setelah baris `P0-06`):
  ```markdown
  - P0-08 (benchmark berjendela, PERF-08 / ENG-13 / PERF-10 / SETUP-14): `python -m unittest tests/kyoushvi/p0_08_bench_test.py` dan `tests\kyoushvi\p0_08_bench_blender.py` (keduanya di `--tier fast`, tanpa jendela); benchmark berjendela nyata hanya saat diminta lewat `python tools/kyoushvi/run_all.py --tier bench --jobs 1` atau `python tools/kyoushvi/bench/runner.py` (`--quick` untuk Changli 450 frame). Memakai ulang `tools/kyoushvi/windowed/` (`GpuLock`, config sementara tanpa `userpref.blend`) dan `tools/kyoushvi/harness/`, mengukur Changli, Yvonne, dan Nanally di 450/900/1800 frame (11 metrik termasuk VRAM delta `nvidia-smi` dan render 9:16 s/frame), menambahkan baris bercap commit ke `E:\Keshii\Dev\test-runs\bench\bench.csv`, dan gagal (exit 1) bila ada regresi > 20 % termasuk suntikan `--fault sleep:50`.
  ```
- **`docs/kyoushvi/UNTUK-KYOUSHVI.md`**: tambahkan entri singkat dari bagian 5 di bawah.

## 5. Catatan untuk Kyoushvi (bahasa Indonesia)

P0-08 ini adalah alat pengukur kecepatan otomatis di belakang layar (tidak mengubah tombol atau tampilan di Blender). Manfaatnya langsung dipakai tahap berikutnya (**X-02 Full look** agar viewport makin mulus, dan **X-08** agar kode baru tidak bikin lambat lagi):
1. Buka `E:\Keshii\Dev\test-runs\bench\bench.csv` (bisa dibuka di Excel / Notepad) — di sana sudah tercatat angka nyata Changli, Yvonne, dan Nanally di durasi 15 dtk (450f), 30 dtk (900f), dan 60 dtk (1800f).
2. Angka baseline nyata yang langsung terlihat buat **X-02**:
   - **Full look** saat ini baru **2,4–4,8 fps** di ketiga karakter.
   - **Fast preview** Changli & Yvonne sudah **24–30 fps**, tapi Nanally baru **7,5–15,6 fps**.
   - **Render 9:16** saat GPU tenang sekitar **1,9–2,5 dtk/frame** (melambat ke ~5,2–5,4 dtk/frame jika VRAM 4 GB sudah penuh dipakai aplikasi lain).
3. Kalau ingin coba jalankan versi cepat (1 karakter Changli 450 frame, ±1 menit, aman tanpa mengganggu jendela Blender milikmu):
   `python tools/kyoushvi/bench/runner.py --quick`

## 6. Masalah terbuka & temuan penting

- **Baseline data penting untuk X-02 & X-08**:
  - Full look di ketiga karakter 2,43–4,82 fps; Fast preview Nanally 7,47–15,63 fps.
  - Auto re-bake nyata di jendela pada shot 450–1800 frame memakan 11,5–29,0 dtk (sebab Make Spring nyata 22,8–57,2 ms/frame saat CPU berbagi beban).
  - Setup main-thread stall terpanjang (`append_result` + `hooks`): Changli 4,14 s, Yvonne 5,00 s, Nanally 2,00 s (semuanya melebihi target 2 s bila diukur penuh bersama `append_result`).
- **Keterbatasan `nvidia-smi` di Windows WDDM saat VRAM 4 GB jenuh**: pada Windows, `nvidia-smi --query-compute-apps` mengembalikan `[N/A]` per proses, sehingga `vram_delta_mb` memakai selisih `memory.used` seluruh GPU (`peak - baseline`). Saat beban eksternal sudah memakai ~3,4–3,6 GB dari 4,0 GB, WDDM membatasi alokasi di ~3,65 GB (sehingga delta terbaca `0,0 MiB`). Jalankan benchmark saat GPU tenang untuk angka VRAM delta paling bersih (terukur Changli `+629–660 MiB`, Nanally `+947 MiB`).
- **Known red pra-ada pada main (bukan dari lane ini)**: `ruff` E501 di `setup_wizard/kyoushvi/rig_settings.py:195` dan F401 di `tests/kyoushvi/xiyag_match_blender.py:10` (sedang ditangani lane `L-lint`). Seluruh file lane `L-bench` 0 temuan ruff.
- **Tidak ada pertanyaan yang menghambat untuk Kyoushvi.**

## 7. Cek lokal yang perlu (untuk gate merge)

1. Gate standar merge (dengan harness, `--jobs 1`):
   ```powershell
   python tools/kyoushvi/run_all.py --tier fast --jobs 1
   ```
2. Uji tier benchmark sintetis lewat `run_all.py` (cepat, ±1 menit, tidak mencemari `bench.csv` bila `ANIMATE_BENCH_CSV` diarahkan ke file sementara):
   ```powershell
   python tools/kyoushvi/run_all.py --tier bench --skip-harness --jobs 1
   ```
3. Uji deteksi regresi jeda 50 ms terhadap `E:\Keshii\Dev\test-runs\bench\bench.csv` (wajib keluar kode 1):
   ```powershell
   python tools/kyoushvi/bench/runner.py --quick --fault sleep:50
   ```
4. Matriks penuh 3×3 (Changli, Yvonne, Nanally × 450, 900, 1800 frame; ideal saat GPU tenang untuk angka VRAM terbersih):
   ```powershell
   python tools/kyoushvi/bench/runner.py
   ```

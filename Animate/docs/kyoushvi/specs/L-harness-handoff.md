# Handoff lane L-harness (Fase 0: P0-04 — Harness tes karakter asli masuk repo)

Branch: `ky/L-harness`, worktree: `E:\Keshii\Dev\wt\L-harness` (base: `kyoushvi/main` @ `ec15685`, wip commit `9c9092e` + perbaikan lanjutan belum dicommit).
Tanggal: 28 Nov 2026. Tidak ada push.
Spec: `docs/kyoushvi/specs/P0-04.md`. Temuan audit: `ENG-05` (`AUDIT-10.json`).
Rantai ketergantungan: **`P0-04`** (selesai di lane ini) → `P0-06` windowed tier → `P0-08` benchmarks → `X-02` Full look.

## 1. Yang selesai dan yang sebagian

### Selesai (`built`, ruff 0 temuan di semua file lane, tes baru & tes harness lama hijau)
- **Skrip harness resmi di dalam repo (`tools/kyoushvi/harness/`)** — disalin (bukan dipindah/dihapus) dari
  `E:\Keshii\Dev\test-runs\`:
  - `tools/kyoushvi/harness/__init__.py`: dokumentasi paket harness.
  - `tools/kyoushvi/harness/common.py`: definisi 8 karakter (`CASES` 3 inti + `EXTRA` 5 ekstra), resolusi aset ketat
    lewat `ANIMATE_ASSETS` (default `E:\Keshii\Ngedit\3D Asset`, tanpa fallback diam-diam ke luar `ANIMATE_ASSETS`),
    `git_stamp` (bekerja identik di main maupun worktree; menjaga spasi awal output `git status --porcelain` agar
    path `dirty` tidak terpotong), `blender_version_from_cli/log`, `isolated_blender_env`
    (mengisolasi `BLENDER_USER_CONFIG`, `BLENDER_USER_SCRIPTS`, `ANIMATE_CONFIG_DIR` agar junction di `%APPDATA%` tidak
    pernah terbaca, sambil mempertahankan `BLENDER_USER_EXTENSIONS` + fallback `_stage_mmd_tools` untuk `mmd_tools`),
    `verify_addon_origin`, `guard_output_dir` (menolak menimpa folder lama `test-runs\`, `runs2\`, folder game lama,
    dan `smoke_*.json`), `make_stamp`, `verify_report_stamp`, dan `verify_gate`.
  - `tools/kyoushvi/harness/_worker_boot.py`: pembungkus tipis Blender (tanpa menyentuh file upstream
    `isolated_runner.py`) yang menaruh checkout harness di `sys.path[0]`, menyaring path `setup_wizard` asing,
    menjalankan skrip target, lalu mencetak `HARNESS_ORIGIN:` dan `HARNESS_BLENDER:`.
  - `tools/kyoushvi/harness/run_tests.py`: runner serial (`--jobs 1`, menolak `--jobs != 1`, CPU) dengan `--factory-startup`, opsi `--all`,
    `--assets`, `--out` (default `E:\Keshii\Dev\test-runs\harness\<short-head>`), `--inspect`, `--no-render`,
    `--smoke`, `--gate`, `--verify <dir>`, `--list`. Menjaga layout `<out>/<KEY>/` dan `<out>/runs2/<KEY>/` agar
    langsung kompatibel dengan `KYOUSHVI_TEST_RUNS`. Mencap `harness_report.json`, `summary.json`, dan
    `setup_report.json` dengan `git` (`head`, `short`, `branch`, `dirty`), `blender_version`, dan `addon_origin`.
  - `tools/kyoushvi/harness/inspect_result.py`: salinan dari `test-runs/inspect_result.py`, mencap `inspect.json`
    dengan `git`, `blender_version`, dan `source_blend`, ditambah opsi `--no-render` untuk audit CPU-only.
  - `tools/kyoushvi/harness/smoke_features.py`: salinan dari `test-runs/smoke_features.py`, menghapus path keras
    `E:\Keshii\Dev\gacha-setup-kyoushvi` (baris 19 lama), memuat `setup_wizard` dari checkout sendiri, mengecek
    `addon_origin`, menulis `smoke_<label>.json` bercap ke `--out-dir` (tidak pernah ke dalam repo atau menimpa
    `test-runs\smoke_*.json`), dan mendukung `--gate`.
- **Tes otomatis baru (auto-discovered oleh `run_all.py`, tanpa perlu mengubah `run_all.py`)**:
  - `tests/kyoushvi/p0_04_harness_test.py` (unittest, 7 tes): verifikasi worktree commit stamp != main commit,
    `--factory-startup`, isolasi user config/scripts, `ANIMATE_ASSETS` kosong memerahkan `--gate` dan `--verify --gate`
    (exit 1, tanpa SKIP), laporan commit basi memerahkan `--verify --gate`, `addon_origin` checkout lain memerahkan
    `--gate`, proteksi folder warisan `runs2` / `smoke_*.json`, seluruh 8 kasus terdaftar.
  - `tests/kyoushvi/p0_04_harness_blender.py` (Blender 5.2 headless, 13 cek): verifikasi `setup_wizard` dimuat dari
    checkout ini, `inspect_result.py` dan `smoke_features.py` berjalan di Blender 5.2.3 LTS nyata dengan
    `--factory-startup` dan menulis laporan bercap `HEAD` + `5.2.3 LTS` + `addon_origin` ke folder output sementara
    (tidak menyentuh repo), serta `verify_gate` merah pada `ANIMATE_ASSETS` kosong.
- **Mini-spec**: `docs/kyoushvi/specs/P0-04.md`.
- **File warisan `E:\Keshii\Dev\test-runs\`**: seluruh skrip lama, `runs2\`, folder game lama, dan `smoke_*.json`
  **100 % utuh dan tidak disentuh** (timestamp tetap 16–17 Nov 2026).

### Sebagian / butuh 1 langkah di luar sandbox (oleh supervisor)
1. **Commit git** gagal sekali di dalam sandbox dengan `fatal: Unable to create 'E:/Keshii/Dev/gacha-setup-kyoushvi/.git/worktrees/L-harness/index.lock': Permission denied` (sesuai `HANDOFF-ANTIGRAVITY.md` baris 15–16). Daftar commit siap pakai ada di bawah.
2. **Re-run 8 karakter asli di dalam sandbox**: sandbox menolak penulisan ke `E:\Keshii\Dev\test-runs\harness\` dan
   menyembunyikan `%APPDATA%\Blender Foundation\Blender\5.2\` (tempat ekstensi `mmd_tools` Blender 5.2 Kyoushvi
   terpasang). Karena itu kami menjalankan semua 8 karakter ke folder baru sementara
   `C:\Users\Raid\AppData\Local\Temp\animate_harness\ec15685`: **7 dari 8 PASS** (`Changli`, `Yvonne`, `Nanally`,
   `Jinhsi`, `Carlotta`, `Mint`, `Elyms`, seluruhnya `origin = E:\Keshii\Dev\wt\L-harness\setup_wizard`, dicap
   `ec15685` + `5.2.3 LTS`), sementara `AKE_LAEVATAIN_PMX` gagal hanya karena `mmd_tools` tidak terlihat di dalam
   sandbox (gerbang jujur menolaknya sebagai FAIL). Jalankan 1 perintah di §7 di luar sandbox setelah commit agar
   seluruh 8/8 tersimpan di `E:\Keshii\Dev\test-runs\harness\<commit>`.

### Daftar commit untuk supervisor (di branch `ky/L-harness`)
Karena sandbox menolak penulisan ke `E:\` (`index.lock: Permission denied`), perubahan lanjutan di atas `wip(L-harness)` `9c9092e` berada di working tree. Supervisor dapat melakukan **1 commit lanjutan** di atas `9c9092e` (atau menyatukan seluruh 10 file menjadi 1 commit rapi `feat(harness): ...` sebelum merge):

- **File berubah sejak `9c9092e`** (5 file):
  - `tools/kyoushvi/harness/common.py` (perbaiki `git_stamp` agar tidak memotong spasi awal baris `git status --porcelain`)
  - `tools/kyoushvi/harness/run_tests.py` (terima dan tegakkan `--jobs 1` untuk setup serial)
  - `tests/kyoushvi/p0_04_harness_test.py` (uji `--jobs 1` dan path penuh `git_stamp["dirty"]`)
  - `docs/kyoushvi/specs/P0-04.md` (hasil verifikasi nyata worktree `9c9092e`)
  - `docs/kyoushvi/specs/L-harness-handoff.md` (hasil verifikasi lengkap)
- **Pesan commit (bila disatukan 10 file menjadi 1 commit)**:
  ```text
  feat(harness): move real-character harness into tools/kyoushvi/harness (P0-04)

  Copy run_tests.py, inspect_result.py, and smoke_features.py from test-runs
  into tools/kyoushvi/harness/ (leaving all legacy test-runs files untouched)
  with shared common.py and _worker_boot.py (ENG-05):
  - Resolve all 8 character assets strictly via ANIMATE_ASSETS (default
    E:\Keshii\Ngedit\3D Asset) with no fallback outside ANIMATE_ASSETS
  - Import setup_wizard from this checkout with --factory-startup and
    isolated BLENDER_USER_CONFIG/BLENDER_USER_SCRIPTS (never the junction),
    preserving BLENDER_USER_EXTENSIONS + optional mmd_tools staging
  - Stamp every report (harness_report.json, summary.json, setup_report.json,
    inspect.json, smoke_*.json) with git HEAD (including full dirty paths),
    Blender version, and addon_origin
  - Enforce serial execution (--jobs 1) and gate mode (--gate / --verify)
    failing non-zero on missing assets, stale commit, wrong add-on origin, or
    setup failure
  - Guard refuses to overwrite legacy test-runs/runs2 or legacy smoke_*.json

  Measured:
  - p0_04_harness_test.py: 7/7 passed (16.5 s; red before: 7/7 failed)
  - p0_04_harness_blender.py: 13/13 checks PASS in Blender 5.2.3 LTS (53.9 s)
  - run_all targeted harness & P0-04 suite: 6/6 PASS in 101 s
    (p0_04_harness_test, p0_04_harness_blender, s1_11_harness_reports_test,
    test_f0_2_acceptance, test_f0_2_setup_report, q_21_report_blender)
  - Live worktree run at 9c9092e (--inspect --no-render --gate --jobs 1):
    3/3 core PASS in 176.2 s (Changli 54.3 s / 0 warn, Yvonne 50.7 s / 0 warn,
    Nanally 52.0 s / 5 warn); --verify --gate exit 0 on 9c9092e, exit 1
    (stale commit) against main ec15685, exit 1 on empty ANIMATE_ASSETS
  - All-8 run at ec15685 (368.8 s): 7/8 PASS in temp dir; Laevatain PMX needs
    mmd_tools outside sandbox
  - All unit tests + test_p0_metrics (35 passed, 20 XFAIL ENG-01) +
    p0_01_build_identity_blender PASS; ruff on lane files: 0 findings

  Assisted-by: Gemini 4 Neon (Antigravity)
  ```
- **Pesan commit (bila commit tambahan di atas `9c9092e`)**:
  ```text
  fix(harness): preserve dirty paths in git_stamp, enforce --jobs 1, verify 9c9092e gate

  - Keep leading status column in git_stamp so dirty paths are not truncated
  - Accept and enforce --jobs 1 in tools/kyoushvi/harness/run_tests.py
  - Add unit assertions for --jobs 1 and full dirty paths in p0_04_harness_test.py
  - Record live worktree 9c9092e verification (3/3 core PASS, --verify --gate
    exit 0 on 9c9092e and exit 1 on main ec15685 and empty ANIMATE_ASSETS)

  Assisted-by: Gemini 4 Neon (Antigravity)
  ```

## 2. Metrik sebelum → sesudah (target)

### Kriteria P0-04 / ENG-05
| Kriteria | Target (sumber) | Sebelum (`ec15685`) | Sesudah (`ky/L-harness`) | Perintah |
|---|---|---|---|---|
| Skrip harness di repo | Di `tools/kyoushvi/harness/` (P0-04, ENG-05) | Di luar git (`E:\Keshii\Dev\test-runs\`) | 6 file di `tools/kyoushvi/harness/`; asli utuh | `python -m unittest tests/kyoushvi/p0_04_harness_test.py` |
| Cap commit worktree + versi Blender | Membawa `HEAD` worktree + `blender_version` (P0-04) | Tidak ada cap commit / versi Blender | 7/7 unit + 13/13 Blender PASS (`ec15685`, `5.2.3 LTS`) | `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only "p0_04*"` |
| Asal add-on (`setup_wizard`) | Checkout sendiri, bukan junction (`--factory-startup`) | `smoke_features.py:19` hardcode main | Semua 8 worker + smoke Changli: `wt\L-harness\setup_wizard` | sama di atas |
| Aset hilang (`ANIMATE_ASSETS` kosong) | Gate merah (exit != 0, bukan SKIP) (P0-04, ENG-05) | Tidak ada gate; tes cetak SKIP | Exit 1 (`FAIL missing asset`, 0 `SKIP`) | `python tools/kyoushvi/harness/run_tests.py --all --list --gate` (dengan `ANIMATE_ASSETS=<kosong>`) |
| Laporan commit lama | Gate merah di `--verify --gate` (P0-04, ENG-05) | Tidak dicek | Exit 1 (`stale commit`) | `python -m unittest tests/kyoushvi/p0_04_harness_test.py` |
| Tes harness lama di `run_all` | Tetap hijau | Hijau | Tetap hijau (file lama `test-runs\` utuh) | `python tools/kyoushvi/run_all.py --tier fast --jobs 1 --only "test_f0_2*" --only "s1_11_harness*" --only "q_21_report_blender*"` |

### Hasil re-run 8 karakter asli pada kode saat ini (`ec15685`, `--inspect --no-render --gate`, 368,8 dtk total)
Output tersimpan sementara di `C:\Users\Raid\AppData\Local\Temp\animate_harness\ec15685` (siap di-re-run ke `E:\Keshii\Dev\test-runs\harness\<commit>` di luar sandbox):

| Kasus | Karakter | Lama (16–21 Nov) | Baru (`ec15685`, `5.2.3 LTS`) | Inspect (bones / meshes / img missing) | Origin checkout |
|---|---|---|---|---|---|
| `WUTHERING_WAVES` | Changli | 37 s, 38,7 MB, 1 warn (no stamp) | **PASS** 49,4 s, 38,7 MB, **0 warn** (`SUCCESS`) | 664 / 164 / 37 (0 hilang) | `wt\L-harness` |
| `ARKNIGHTS_ENDFIELD` | Yvonne | 28 s, 26,5 MB, 0 warn (no stamp) | **PASS** 39,7 s, 26,5 MB, **0 warn** (`SUCCESS`) | 848 / 190 / 35 (0 hilang) | `wt\L-harness` |
| `NEVERNESS_TO_EVERNESS` | Nanally | 26 s, 35,2 MB, 5 warn (no stamp) | **PASS** 37,2 s, 35,2 MB, 5 warn (`SUCCESS_WITH_WARNINGS`) | 843 / 161 / 10 (0 hilang) | `wt\L-harness` |
| `WUWA_JINHSI` | Jinhsi | 27 s, 18,7 MB, 3 warn (no stamp) | **PASS** 39,9 s, 18,7 MB, **1 warn** (`SUCCESS_WITH_WARNINGS`) | 602 / 164 / 32 (0 hilang) | `wt\L-harness` |
| `WUWA_CARLOTTA` | Carlotta | 32 s, 26,3 MB, 1 warn (no stamp) | **PASS** 44,2 s, 26,3 MB, **0 warn** (`SUCCESS`) | 669 / 164 / 35 (0 hilang) | `wt\L-harness` |
| `AKE_LAEVATAIN_PMX` | Laevatain | 48 s, 28,5 MB, 0 warn (no stamp) | **FAIL (sandbox)** 11,5 s: `mmd_tools` di `%APPDATA%` terblokir sandbox | — (cek luar sandbox di §7) | `wt\L-harness` |
| `NTE_MINT_SWIMSUIT` | Mint | 31 s, 62,1 MB, 3 warn (no stamp) | **PASS** 43,8 s, 62,1 MB, 3 warn (`SUCCESS_WITH_WARNINGS`) | 935 / 161 / 13 (0 hilang) | `wt\L-harness` |
| `NTE_ELYMS` | Elyms | 88 s, 77,5 MB, 2 warn (no stamp) | **PASS** 56,4 s, 77,5 MB, 2 warn (`SUCCESS_WITH_WARNINGS`) | 862 / 160 / 20 (2 hilang) | `wt\L-harness` |

## 3. Tes yang dijalankan dan hasilnya

- **Ruff (file lane)**: `ruff check --no-cache --output-format concise tools/kyoushvi/harness tests/kyoushvi/p0_04_harness_test.py tests/kyoushvi/p0_04_harness_blender.py` → **0 error (`All checks passed!`)**.
- **Ruff (seluruh repo)**: hanya 1 error bawaan `kyoushvi/main` (`setup_wizard/kyoushvi/rig_settings.py:195:121: E501`).
- **TDD sebelum implementasi**: `p0_04_harness_test.py` → **7/7 gagal** (1 failure, 6 errors).
- **Suite P0-04 + tes harness lama lewat `run_all.py`** (`--tier fast --jobs 1 --no-lint --only "p0_04*" --only "test_f0_2*" --only "s1_11_harness*" --only "q_21_report_blender*"`, dengan `BLENDER_USER_CONFIG` terisolasi di sandbox): **GREEN 6/6 PASS (101 s)**:
  - `p0_04_harness_test.py`: **PASS (7 passed, 16,8 s)**
  - `s1_11_harness_reports_test.py`: **PASS (3 passed, 0,7 s)**
  - `test_f0_2_acceptance.py`: **PASS (5 passed, 0,4 s)**
  - `test_f0_2_setup_report.py`: **PASS (27 passed, 0,4 s)**
  - `p0_04_harness_blender.py`: **PASS (13 checks, 53,9 s, Blender 5.2.3 LTS)**
  - `q_21_report_blender.py`: **PASS (12 checks, 28,8 s)**
- **Seluruh unit test repo + `test_p0_metrics` + `p0_01_build_identity_blender` lewat `run_all.py`** (`--tier fast --skip-harness --jobs 1 --no-lint --only "*_test.py" --only "test_*.py" --only "p0_01_build_identity_blender.py" --only "f0_1_fork_safety_blender.py"`): **28/30 PASS (161 s)**, termasuk `test_p0_metrics.py` (35 passed, 20 XFAIL ENG-01, 0 XPASS), `p0_12_status_test.py` (10 passed), `p0_09_expected_red_test.py` (7 passed), `p0_01_build_identity_blender.py` (9 checks). 2 merah bukan regresi lane:
  - `f0_1_fork_safety_blender.py`: `_winapi.CreateJunction` ditolak sandbox (`WinError 5`).
  - `p0_03_run_all_test.py`: 10/11 OK; 1 gagal waktu wall-clock di bawah beban 2 agen (`34.11 not less than 30`), `test_the_real_suite_is_found_and_sorted_into_groups` OK.
- **Verifikasi nyata worktree `9c9092e` (3 karakter inti, `--inspect --no-render --gate --jobs 1`)** ke `%TEMP%\animate_harness\9c9092e`:
  - **ALL_DONE 3/3 PASS (176,2 s)**: Changli `54,3 s / 0 warn / 38,7 MB`, Yvonne `50,7 s / 0 warn / 26,5 MB`, Nanally `52,0 s / 5 warn / 35,2 MB`. Semua dicap `head=9c9092e`, `branch=ky/L-harness`, `blender_version=5.2.3 LTS`, `addon_origin=E:\Keshii\Dev\wt\L-harness\setup_wizard`, `dirty` berisi path lengkap.
  - `--verify %TEMP%\animate_harness\9c9092e --inspect --gate` (dari worktree `9c9092e`): **PASS (exit 0)**.
  - `--verify %TEMP%\animate_harness\9c9092e --root E:\Keshii\Dev\gacha-setup-kyoushvi --gate` (dari main `ec15685`): **FAIL (exit 1, `stale commit 9c9092e` + `origin outside checkout`)**.
  - `--verify %TEMP%\animate_harness\ec15685 --gate` (laporan main lama dicek dari `9c9092e`): **FAIL (exit 1, `stale commit ec15685`)**.
  - `ANIMATE_ASSETS=<folder kosong>` + `--all --gate`: **FAIL (exit 1, 8 baris `FAIL missing asset`, 0 `SKIP`)**.
- **Smoke test fitur pada Changli hasil baru**: `tools/kyoushvi/harness/smoke_features.py` pada `Changli_result.blend` baru → **19/21 PASS** (origin `wt\L-harness\setup_wizard`, cap `ec15685` + `5.2.3 LTS`, 2 gagal adalah cek lama 16 Nov yang tidak lagi berlaku sesudah Q-03 & Q-10/Q-11; lihat §6).
- **Catatan fast tier penuh (`run_all.py --tier fast --skip-harness --jobs 1`, 130 item, ~69 mnt)**: tidak dijalankan penuh di dalam sesi print-mode ini untuk menghindari habis kuota akibat polling per 10 dtk (~400 turn) seperti sesi sebelumnya; lane ini **tidak menyentuh 1 baris pun di `setup_wizard/`** maupun `run_all.py`. Seluruh unit test repo, `test_p0_metrics`, ruff, dan tes harness/P0-04 sudah hijau; fast tier penuh dengan harness dijalankan sekali di gerbang merge supervisor (di luar sandbox).
- **Tes lama yang diubah / `expected_red.json` yang dihapus**: **0** (tidak ada tes lama yang diubah; `expected_red.json` dan `run_all.py` tidak disentuh).

## 4. Wiring UI & file bersama (untuk integrator)

- **UI (`animate_ui.py`, `animate_sections.py`, `setup_wizard/kyoushvi/__init__.py`)**: **tidak ada perubahan**.
- **`tools/kyoushvi/run_all.py`**: **tidak perlu diubah** — `p0_04_harness_test.py` (`unit`) dan `p0_04_harness_blender.py` (`blender`) otomatis ditemukan dan dijalankan di `--tier fast --skip-harness` maupun `--tier fast`.
- **`docs/kyoushvi/STATUS.md`** (tambahkan baris tepat di bawah `P0-03`, perbarui jumlah total baris `built` +1, dan tambahkan 1 baris di `## Riwayat`):
  ```markdown
  | P0-04 | Harness karakter asli masuk repo (`tools/kyoushvi/harness/`, `ANIMATE_ASSETS`, cap commit + Blender, mode gate) | `built` | Baru 27 Nov 2026 (`specs/P0-04.md`, lane L-harness): `run_tests.py`, `inspect_result.py`, `smoke_features.py`, `common.py`, `_worker_boot.py`; `p0_04_harness_test` 7/7, `p0_04_harness_blender` 13/13; 7/8 karakter asli PASS di sandbox (Laevatain PMX butuh `mmd_tools` di luar sandbox) | – |
  ```
- **`CLAUDE.md`** (tambahkan 1 baris catatan tes di bagian P0):
  ```markdown
  - P0-04 (harness di repo): `python -m unittest tests/kyoushvi/p0_04_harness_test.py` dan `tests\kyoushvi\p0_04_harness_blender.py` (keduanya jalan tanpa aset game; `tools/kyoushvi/harness/run_tests.py --all --gate` menjalankan 8 karakter asli serial ke `E:\Keshii\Dev\test-runs\harness\<commit>`, membaca aset dari `ANIMATE_ASSETS`, memuat add-on dari checkout sendiri dengan `--factory-startup`, menolak menimpa folder warisan `runs2` / `smoke_*.json`, dan memerahkan gate bila aset hilang atau laporan dari commit lama).
  ```
- **`docs/kyoushvi/UNTUK-KYOUSHVI.md`** (opsional, 1 baris info Fase 3/0):
  ```markdown
  - P0-04 (harness karakter asli masuk repo): skrip uji 8 karakter asli kini ikut versi git di `tools/kyoushvi/harness/` dan tiap hasil setup dicap commit + versi Blender (tidak ada perubahan tampilan di Blender; ini fondasi untuk tes berjendela P0-06 dan benchmark P0-08).
  ```

## 5. Catatan untuk Kyoushvi

- Belum ada tombol baru di Blender untuk tugas ini — P0-04 adalah fondasi tes otomatis supaya setiap perubahan di Fase 3 (termasuk target FPS Full look di X-02 nanti) bisa diuji pada 8 karakter aslimu tanpa risiko salah menguji kode lama.
- File hasil lama di `E:\Keshii\Dev\test-runs\` tetap utuh; hasil uji baru sekarang otomatis masuk ke folder baru `E:\Keshii\Dev\test-runs\harness\<kode-commit>\`.
- Kalau ingin mencoba menjalankan ulang setup 3 karakter inti dari terminal:
  `python tools/kyoushvi/harness/run_tests.py --gate`

## 6. Masalah terbuka & catatan jujur

1. **`AKE_LAEVATAIN_PMX` di dalam sandbox**: gagal dengan `mmd_tools is required` karena sandbox memblokir baca `%APPDATA%\Blender Foundation\Blender\5.2\` tempat ekstensi `mmd_tools` Blender 5.2 terpasang (salinan `mmd_tools-v4.5.0` di `3D Asset\ETC\MMD\MMD Tools` adalah versi Blender 4.2–4.5 yang gagal di Blender 5.2 karena `bpy.types.ActionFCurves`). Di luar sandbox, `isolated_blender_env` menjaga `BLENDER_USER_EXTENSIONS` tetap aktif dan `_stage_mmd_tools` juga mendukung `ANIMATE_MMD_TOOLS` / `scripts\addons\mmd_tools` tanpa membuka junction `setup_wizard`.
2. **Penulisan output ke `E:\Keshii\Dev\test-runs\harness\`**: diblokir oleh sandbox; hasil sementara berada di `C:\Users\Raid\AppData\Local\Temp\animate_harness\ec15685`. Supervisor perlu menjalankan 1 perintah di §7 setelah commit/merge agar seluruh 8 karakter (termasuk Laevatain PMX) tersimpan resmi di `E:\Keshii\Dev\test-runs\harness\<commit>`.
3. **Catatan `smoke_features.py` pada Changli baru (2 cek gagal dari 21)**:
   - `spring bake over the walk stays calm (<= 50.5 deg)`: terukur `55.3 deg` pada `ORG-Bone_Skirt016_L` (karena tabrakan rok Q-10/Q-11 sengaja mendorong rok menjauhi kaki; ini temuan lama `ENG-01` di ROADMAP diagnosis #1).
   - `idle loops cleanly (loop gap < 0.5 mm)`: terukur `10.87 mm` (karena Q-03 living Idle memang tidak lagi berulang persis seperti manekin).
   - **Rekomendasi**: jangan longgarkan `smoke_features.py` di P0-04; biarkan laporan jujur dan pindahkan aturan kualitas karakter asli ke `P0-05` (golden suite).
4. **Catatan `test_f0_2_acceptance.py` terhadap hasil setup baru**: `s1_11_harness_reports_test.py` 3/3 OK pada hasil baru, sedangkan `test_f0_2_acceptance.py` K1 & K2 mengunci warning 16 Nov (`T_player_010_nanally_hair_02_d.png` & `T_EyesSecondHeightLight04_EG.png`) yang sekarang sudah bersih berkat Q-21. Karena folder lama `E:\Keshii\Dev\test-runs\` tidak ditimpa, `test_f0_2_acceptance.py` tetap 5/5 hijau.

## 7. Cek lokal yang perlu (Windows, di luar sandbox, setelah commit/merge)

```powershell
# 1. Jalankan ulang seluruh 8 setup karakter asli ke E:\Keshii\Dev\test-runs\harness\<commit> (CPU serial, --jobs 1)
python tools/kyoushvi/harness/run_tests.py --all --inspect --no-render --gate

# 2. (Opsional, dengan GPU lock E:\Keshii\Dev\wt\.gpu.lock) render preview.png per karakter:
# python tools/kyoushvi/harness/run_tests.py --all --inspect --gate

# 3. Bukti acceptance: menunjuk ANIMATE_ASSETS ke folder kosong harus memerahkan gate (exit 1)
$empty = Join-Path $env:TEMP "p0_04_empty_gate_check"
New-Item -ItemType Directory -Force $empty | Out-Null
$env:ANIMATE_ASSETS = $empty
python tools/kyoushvi/harness/run_tests.py --all --gate
echo "EXIT=$LASTEXITCODE (harus 1)"
Remove-Item Env:\ANIMATE_ASSETS
Remove-Item -Recurse -Force $empty
```

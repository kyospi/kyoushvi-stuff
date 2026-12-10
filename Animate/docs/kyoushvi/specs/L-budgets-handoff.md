# Handoff lane L-budgets — Fase 3 baris X-08 (Budgets become assertions, PERF-08)

Worktree: `E:\Keshii\Dev\wt\L-budgets`, branch `ky/L-budgets` (berangkat dari `kyoushvi/main` @ `56baca7`, dilanjutkan dari wip `c6cb105`).
Baris roadmap: `ROADMAP-10.md` Fase 3 baris `X-08` (baris terakhir Fase 3). Temuan: `PERF-08` (`docs/kyoushvi/AUDIT-10.json`).
Spec: `docs/kyoushvi/specs/X-08.md`.

## 1. Yang selesai dan yang sebagian

### Selesai
1. **Satu tabel batas performa (`tools/kyoushvi/bench/budgets.py`, baru):**
   - `BudgetSpec` (frozen dataclass) + tuple `BUDGETS` (13 batas dari scorecard `STATUS.md` dan Fase 3 `X-01`…`X-07`), lengkap dengan operator (`<=`, `<`, `>=`), angka literal, satuan, baris sumber (`ROADMAP X-03`, `STATUS X-04 / L-drawcost`, `ROADMAP X-01`, `ROADMAP X-02`, `STATUS Scorecard`, `ROADMAP X-07`, `ROADMAP X-04`), cakupan tier (`fast`, `bench`, `both`), karakter, dan panjang frame.
   - `check_row()`, `check_gate()` (menggabungkan asersi batas absolut X-08 dan gerbang regresi `> 20 %` P0-08), `apply_budget_faults()`, `parse_budget_fault_spec()`, `format_budget_table()`.
2. **Subset sintetis cepat di `--tier fast` (`tools/kyoushvi/bench/fast_check.py`, baru):**
   - Berjalan di Blender 5.2 headless tanpa jendela dan tanpa GPU (~7,5 detik bersih), otomatis ikut `--tier fast` lewat `tests/kyoushvi/x_08_budgets_blender.py`:
     - `sidebar_draw_ms <= 3,0 ms` (`ROADMAP X-03`)
     - `activity_draw_ms <= 1,0 ms` (`STATUS X-04 / L-drawcost`)
     - `rig_panels_no_change_ms <= 0,2 ms` (`ROADMAP X-03 / PERF-14`)
     - `shader_redraw_globs <= 0` pada 20 redraw (`ROADMAP X-03b`)
     - `auto_rebake_s <= 2,0 s` pada shot sintetis 900 frame + Walk ~104 frame (`ROADMAP X-01`)
     - `auto_switch_s < 0,3 s` (`ROADMAP X-02`)
     - `make_walk_s <= 60,0 s` (`STATUS Scorecard`)
     - `setup_non_xiyag_stall_s <= 2,0 s` (`ROADMAP X-07`)
   - Mendukung suntikan kesalahan nyata (`--fault sleep:50`, `sleep-sidebar:10`, `sleep-activity:5`, `sleep-auto:350`, `budget:<metrik>[=<nilai>]`).
3. **Integrasi penuh ke gerbang `--tier bench` (`tools/kyoushvi/bench/common.py`, `measure.py`, `runner.py`):**
   - `common.py`: menambah 4 kolom X-08 (`activity_draw_ms`, `smooth_full_look_fps`, `auto_switch_s`, `preview_450_s`) ke `CSV_COLUMNS` & `METRICS`; migrasi atomik header CSV lama 21 kolom P0-08 → 25 kolom X-08 tanpa kehilangan baris sejarah; mendukung `--fault sleep-activity:<ms>`, `sleep-auto:<ms>`, `budget:<metrik>[=<nilai>]` (alias `break-budget:`); dan melewati perbandingan persentase `vram_delta_mb` ketika baseline lama `0.0 MiB` akibat GPU 4 GB jenuh WDDM (batas absolut `< 3276.8 MiB` dan perbandingan untuk baseline positif seperti Nanally `947 MiB` tetap aktif penuh).
   - `measure.py`: memisahkan `sidebar_draw_ms` (`include_activity=False`, `open_all=True`) dari `activity_draw_ms` (`x_04_vram_cache.measure_activity_redraw`), menambah pengukuran `smooth_full_look_fps`, `auto_switch_s`, dan `preview_450_s` (mengikuti protokol X-02) di jendela nyata di bawah `.gpu.lock`, membersihkan `activity._entries` per frame-count agar jalur file temp internal benchmark dari `run_preview_video` tidak memengaruhi pengukuran redraw Activity tiap sel, dan menambah hook fault `sleep-activity` & `sleep-auto`.
   - `runner.py`: menjalankan `budgets.check_row` pada setiap baris selain `compare_against_previous` (`> 20 %`), mewajibkan metrik utama karakter nyata terisi (kecuali `--skip-preview`), menerapkan `--fault budget:...`, dan keluar dengan exit code 1 bila ada pelanggaran batas **atau** regresi `> 20 %`.
   - `tools/kyoushvi/run_all.py`: **tidak perlu diubah** — `--tier fast` otomatis menemukan `x_08_budgets_test.py` dan `x_08_budgets_blender.py`, dan `--tier bench` otomatis menjalankan `tools/kyoushvi/bench/runner.py`.
4. **Tes TDD & dokumentasi:**
   - `docs/kyoushvi/specs/X-08.md` (`built`)
   - `tests/kyoushvi/x_08_budgets_test.py` (5 unit test, pure Python)
   - `tests/kyoushvi/x_08_budgets_blender.py` (16 cek Blender headless di `--tier fast`)

### Yang sebagian / catatan untuk supervisor
- **Commit diblokir sandbox:** `git commit` gagal pertama kali dengan `fatal: Unable to create 'E:/Keshii/Dev/gacha-setup-kyoushvi/.git/worktrees/L-budgets/index.lock': Permission denied`. Sesuai aturan, commit tidak dicoba ulang; daftar rencana commit ada di bagian 4.
- **File bersama tidak disentuh:** `run_all.py`, `setup_wizard/**`, `CLAUDE.md`, `STATUS.md`, `UNTUK-KYOUSHVI.md` tidak diubah.

## 2. Metrik sebelum -> sesudah (target)

*(Diperbarui setelah uji fault berjendela dan fast tier selesai.)*

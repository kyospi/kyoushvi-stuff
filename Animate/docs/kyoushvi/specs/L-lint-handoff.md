# Handoff lane L-lint (merge gate green: ruff + s1_02 timing), 28 Nov 2026

Branch `ky/L-lint` (worktree `E:\Keshii\Dev\wt\L-lint`), dibuat dari `kyoushvi/main` @ `77dfc95`. Tidak ada push.
Sumber scope: hasil merge gate di `docs/kyoushvi/STATUS.md` Riwayat (27-28 Nov 2026) dan `E:\Keshii\Dev\HANDOFF-ANTIGRAVITY.md` bagian 3a.2-3a.3.

## 1. Yang selesai dan yang sebagian

### Selesai
1. **Ruff E501 (`setup_wizard/kyoushvi/rig_settings.py:195`)**:
   - Membungkus baris 195 di tuple `DEFAULTS` (136 > 120 karakter) menjadi dua baris (75 dan 64 karakter), urutan dan isi tuple persis sama, tanpa perubahan perilaku.
2. **Ruff F401 (`tests/kyoushvi/xiyag_match_blender.py:10`)**:
   - Menghapus `import os` yang tidak terpakai pada baris 10 saja; isi file lainnya tidak diubah sama sekali.
3. **Stabilitas cek waktu `tests/kyoushvi/s1_02_keyops_blender.py` (K1c dan K1e)**:
   - Hanya K1c dan K1e yang punya ambang waktu dinding (`< 1.0` dtk) di file tersebut (K1a dan K1g hanya mencetak angka informasi tanpa ambang gagal).
   - Keduanya diubah menjadi 5 kali percobaan (`TIMING_TRIALS = 5`) pada rig + armature + action + key awal segar (`make_bench_rig`, `write_bench`, lalu `drop_rig` untuk membersihkan memori rig sementara), lalu mengambil waktu tercepat (`min(...)`) dibanding batas `< 1.0` detik yang **tetap sama**.
   - Jumlah key terhapus (`584 * 1800`), hash seluruh kurva bench (`written_hash`), dan hash seluruh kurva asing (`foreign_before`) diverifikasi pada **semua 5 percobaan** (tidak hanya yang tercepat), dan komentar menjelaskan alasan tahan beban CPU paralel.
   - Dijalankan 5 kali berturut-turut: **5/5 PASS** (49/49 cek tiap run).

### Daftar commit untuk supervisor (sandbox menolak `index.lock: Permission denied` pada 1 percobaan; tidak diulang)
Catatan: saat fast tier berjalan, supervisor menyimpan snapshot `e6a8747` (`wip(L-lint): saved before the laptop sleeps`) yang memuat 3 file perubahan + draf awal handoff ini. Pembaruan hasil fast tier penuh ada di working tree pada `docs/kyoushvi/specs/L-lint-handoff.md`. Supervisor dapat merapikan `e6a8747` + pembaruan handoff menjadi 2 commit berikut (atau langsung commit pembaruan handoff di atasnya):

1. **Commit 1: perbaikan 2 temuan ruff**:
   - File: `setup_wizard/kyoushvi/rig_settings.py`, `tests/kyoushvi/xiyag_match_blender.py`
   - Pesan:
     ```text
     style(lint): fix ruff E501 in rig_settings and unused os import in xiyag_match

     Wraps DEFAULTS line 195 in setup_wizard/kyoushvi/rig_settings.py (136 > 120
     chars, no behaviour change) and removes the unused `import os` at line 10 of
     tests/kyoushvi/xiyag_match_blender.py so ruff passes cleanly in the merge gate.

     Measured:
     - ruff check (0.17.6): 2 findings -> 0 findings
     - s1_05_rig_settings_blender.py: 61/61 PASS (8.6 s)
     - xiyag_match_blender.py: 5/5 PASS (7.6 s)

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```

2. **Commit 2: stabilitas cek waktu K1c/K1e di `s1_02_keyops_blender.py` + handoff**:
   - File: `tests/kyoushvi/s1_02_keyops_blender.py`, `docs/kyoushvi/specs/L-lint-handoff.md`
   - Pesan:
     ```text
     test(keyops): take best of 5 fresh runs for K1c/K1e 1 s timing checks

     Under parallel CPU load on 6 cores, single-shot wall-clock runs of K1c
     (clear + rewrite 584 x 1800 keys) and K1e (Update replace=True) spiked to
     1.01-1.38 s against the 1.0 s S1-02 limit on both branches and main.
     Times 5 runs on fresh rigs/actions (cleaning up temporary rigs/actions
     after each trial) and takes the fastest run while keeping the 1.0 s limit
     unchanged and checking removed key counts, curve fingerprints and foreign
     fingerprints on every trial.

     Measured (5 consecutive runs of s1_02_keyops_blender.py):
     - Run 1 (34.9 s, 49/49): K1c best 0.699 s, K1e best 0.692 s
     - Run 2 (34.5 s, 49/49): K1c best 0.685 s, K1e best 0.693 s
     - Run 3 (34.4 s, 49/49): K1c best 0.681 s, K1e best 0.683 s
     - Run 4 (35.0 s, 49/49): K1c best 0.703 s, K1e best 0.689 s
     - Run 5 (34.8 s, 49/49): K1c best 0.681 s, K1e best 0.697 s
     - ruff check: 0 findings; test_p0_metrics.py: 35/35 OK

     Assisted-by: Gemini 4 Neon (Antigravity)
     ```

## 2. Metrik sebelum → sesudah (target)

| Baris | Metrik | Target | Sebelum (`77dfc95`) | Sesudah (`ky/L-lint`) | Perintah |
|---|---|---|---|---|---|
| ruff | Temuan `ruff check` seluruh fork | 0 temuan | 2 temuan (`rig_settings.py:195` E501, `xiyag_match_blender.py:10` F401) | **0 temuan** (`All checks passed!`) | `ruff check --no-cache --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi` |
| s1_02 | K1c clear + rewrite 584 × 1800 key | < 1,0 dtk (tetap) | 0,691 dtk sepi / 1,01 dtk di bawah beban (1 run) | **0,681–0,703 dtk** (best of 5 rig segar, 5/5 run hijau) | `python tools/kyoushvi/run_all.py --no-lint --only s1_02_keyops_blender --jobs 1` |
| s1_02 | K1e Update (`replace=True`) 584 × 1800 key | < 1,0 dtk (tetap) | 0,696 dtk sepi / 1,23–1,38 dtk di bawah beban (1 run) | **0,683–0,697 dtk** (best of 5 rig segar, 5/5 run hijau) | idem |

### Rincian 5 run berturut-turut `tests/kyoushvi/s1_02_keyops_blender.py`

| Run | Total waktu | Hasil | K1a (tulis pertama) | K1c best of 5 [semua 5 percobaan] | K1e best of 5 [semua 5 percobaan] |
|---|---|---|---|---|---|
| 1 | 34,9 s | 49/49 PASS | 0,636 s | **0,699 s** `[0.743, 0.713, 0.699, 0.741, 0.740]` | **0,692 s** `[0.720, 0.730, 0.709, 0.721, 0.692]` |
| 2 | 34,5 s | 49/49 PASS | 0,613 s | **0,685 s** `[0.740, 0.690, 0.703, 0.690, 0.685]` | **0,693 s** `[0.697, 0.697, 0.693, 0.718, 0.726]` |
| 3 | 34,4 s | 49/49 PASS | 0,627 s | **0,681 s** `[0.693, 0.681, 0.696, 0.705, 0.705]` | **0,683 s** `[0.709, 0.683, 0.693, 0.687, 0.704]` |
| 4 | 35,0 s | 49/49 PASS | 0,641 s | **0,703 s** `[0.703, 0.708, 0.706, 0.713, 0.793]` | **0,689 s** `[0.748, 0.692, 0.718, 0.689, 0.701]` |
| 5 | 34,8 s | 49/49 PASS | 0,626 s | **0,681 s** `[0.714, 0.685, 0.757, 0.681, 0.683]` | **0,697 s** `[0.698, 0.723, 0.735, 0.697, 0.699]` |

## 3. Tes yang dijalankan dan hasilnya

- `ruff check --no-cache --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi` (ruff 0.17.6): **PASS (0 findings)**.
- `python tools/kyoushvi/run_all.py --only ruff --only xiyag_match_blender --only s1_05_rig_settings_blender --jobs 1`: **GREEN** (`ruff` 0,1 s; `s1_05_rig_settings_blender.py` 61/61 dalam 8,6 s; `xiyag_match_blender.py` 5/5 dalam 7,6 s).
- `tests/kyoushvi/s1_02_keyops_blender.py` (5 run berturut-turut): **5/5 PASS**, 49/49 cek tiap run (34,4–35,0 dtk).
- `python -m unittest tests/kyoushvi/s1_02_keyops_test.py`: **24/24 OK** (5,83 s).
- `python -m unittest tests/kyoushvi/test_p0_metrics.py`: **35/35 OK** (2,51 s, 0 temuan lint konstanta baru).
- `python -m unittest tests/kyoushvi/p0_12_status_test.py`: **10/10 OK** (0,04 s).
- `python -m unittest tests/kyoushvi/p0_09_expected_red_test.py`: **7/7 OK** (1,52 s).
- **Fast tier penuh dengan harness (`python tools/kyoushvi/run_all.py --tier fast --jobs 1 --require-lint`, 138 item aktif + 8 dilewati `--tier full`, 12.398 dtk termasuk tidur laptop saat `p0_invariants`)**:
  - Ringkasan: **136 lulus, 2 gagal (keduanya murni blokir sandbox Windows, bukan regresi), 0 timeout, 0 error, 8 skipped**, `41 expected red` dalam 6 temuan (`ENG-01 x20, MOTION-04 x6, MOTION-15 x1, PERF-12 x2, RELIABILITY-08 x9, SECONDARY-04 x3`), **0 XPASS**, `2 SKIP` (`q_01_walk_key_poses_blender.py` Changli tanpa titik heel).
  - Item kunci di dalam fast tier: `ruff` **PASS (0,1 dtk, 0 temuan)**; `s1_02_keyops_blender.py` **PASS (31,2 dtk, 49/49 cek; K1c best 0,685 dtk `[0.711, 0.704, 0.685, 0.773, 0.706]`, K1e best 0,674 dtk `[0.732, 0.675, 0.674, 0.748, 0.754]`)**; `s1_05_rig_settings_blender.py` **PASS (61)**; `xiyag_match_blender.py` **PASS (5)**; `s1_20_spring_one_pass_blender.py` **PASS (27)**; `s1_60_ragdoll_clear_blender.py` **PASS (86)**; `p0_invariants_blender.py` **PASS (1127 cek, 18 expected red)**; seluruh item harness & render (`q_01`..`q_27`, `x_01`..`x_07`, `r2`/`r4`/`r5`, `f1_2`/`f1_3`/`f3_4`, `p0_journey`) **100 % PASS**.
  - **Rincian 2 baris merah (keduanya pembatasan sandbox Windows, harus diverifikasi ulang di luar sandbox saat `pre_merge.ps1`)**:
    1. `f0_1_fork_safety_blender.py` (3,9 dtk): `_winapi.CreateJunction(str(ADDON_SRC), str(temp_addon_link))` → `PermissionError: [WinError 5] Access is denied` (sandbox Windows melarang pembuatan junction).
    2. `p0_03_run_all_test.py` (52,6 dtk, 10/11 ok, 1 fail): `RunAllOnFakeCheckout.test_every_way_of_failing_is_red_and_the_rest_green` → `AssertionError: 34.08 not less than 30` (`taskkill` di dalam sandbox terblokir sehingga `process.wait(timeout=30)` menunggu 30 dtk penuh sebelum fallback `process.kill()`, sama dengan catatan di `L-windowed-handoff.md` baris 80).
  - Log & ringkasan: `C:\Users\Raid\.gemini\antigravity-cli\brain\04d4b083-2bb5-4dcc-8ade-2c7c9b334b0d\scratch\out_fast\summary.json`.

## 4. Wiring UI & catatan untuk integrator

- **Tidak ada wiring UI** dan tidak ada file bersama (`animate_sections.py`, `__init__.py`, `STATUS.md`, `CLAUDE.md`, `UNTUK-KYOUSHVI.md`, `expected_red.json`) yang diubah.
- **Tabel tes lama yang diubah (D-run-1)**:

| File | Cek | Sebelum | Sesudah | Alasan |
|---|---|---|---|---|
| `tests/kyoushvi/xiyag_match_blender.py` | (import baris 10) | `import os` tidak dipakai (ruff F401) | baris dihapus | Bersihkan temuan lint F401 dari sesi lain; logika & 5/5 cek tidak berubah |
| `tests/kyoushvi/s1_02_keyops_blender.py` | `K1c clear + rewrite of 584 x 1800 keys under 1 s` | 1 run waktu dinding `< 1.0` dtk | best of 5 run pada rig/action segar, `< 1.0` dtk tetap, jumlah key + hash dicek di semua 5 run | Hilangkan flake beban CPU (1,01–1,38 dtk di main/branch) tanpa melonggarkan ambang 1,0 dtk atau cek keamanan data |
| `tests/kyoushvi/s1_02_keyops_blender.py` | `K1e Update (replace=True) under 1 s and identical` | 1 run waktu dinding `< 1.0` dtk | best of 5 run pada rig/action segar, `< 1.0` dtk tetap, hash kurva + asing dicek di semua 5 run | Sama seperti K1c; K1d dan K1f juga memverifikasi seluruh 5 percobaan |

- **Catatan untuk `docs/kyoushvi/STATUS.md` (integrator saat merge)**:
  - Tidak ada baris fitur baru; cukup tambah baris Riwayat merge `L-lint`: perbaikan ruff E501 (`rig_settings.py:195`), ruff F401 (`xiyag_match_blender.py:10`), dan best-of-5 pada rig segar untuk cek waktu K1c/K1e di `s1_02_keyops_blender.py` (< 1 dtk tetap).
- **Catatan untuk `CLAUDE.md` (opsional, integrator)**:
  - Pada baris tes `s1_02_keyops_blender.py`, ubah catatan durasi dari ±40 dtk (atau ±15 dtk) menjadi ±35 dtk (K1c/K1e best of 5 pada rig segar, batas < 1 dtk tetap).

## 5. Catatan untuk Kyoushvi

Tidak ada perubahan tampilan atau cara pakai di Blender. Perbaikan di lane ini khusus merapikan kode dan tes otomatis supaya pemeriksaan sebelum penggabungan (`pre_merge.ps1`) bisa hijau penuh lagi tanpa gagal palsu saat laptop sedang sibuk.

## 6. Masalah terbuka

- **Commit di sandbox**: `git add`/`git commit` ditolak sandbox sekali (`index.lock: Permission denied`); tidak diulang sesuai aturan. Dua commit siap dijalankan supervisor di bagian 1.
- Tidak ada pertanyaan terbuka untuk Kyoushvi.

## 7. Cek lokal yang perlu

```powershell
# Setelah supervisor commit 2 commit di atas pada ky/L-lint, jalankan gate merge standar:
tools\kyoushvi\pre_merge.ps1 ky/L-lint --jobs 1 --require-lint
# Jika hijau, fast-forward ke kyoushvi/main:
tools\kyoushvi\pre_merge.ps1 ky/L-lint -Merge --jobs 1 --require-lint
```

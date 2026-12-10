# L-review handoff (P0-07 — Visual review pack)

Branch `ky/L-review` (worktree `E:\Keshii\Dev\wt\L-review`), based on `kyoushvi/main` @ `23425c8`.
No add-on code touched (`setup_wizard/` unchanged). Spec: `docs/kyoushvi/specs/P0-07.md`.
Findings: `SETUP-06`, `PRODUCT-07` (`AUDIT-10.json`).

## 1. Yang selesai dan yang sebagian

| Baris | File | Status |
|---|---|---|
| P0-07 | `tools/kyoushvi/review/__init__.py`, `metrics.py`, `baseline.py`, `decision.py`, `html_index.py`, `template.html`, `capture_worker.py`, `pack.py` | Selesai (`built`) |
| P0-07 (E-08 hook) | `tools/kyoushvi/nightly.ps1` (blok hook saja) | Selesai (`built`) |
| Tes & dokumen | `tests/kyoushvi/p0_07_review_test.py`, `tests/kyoushvi/p0_07_review_blender.py`, `docs/kyoushvi/specs/P0-07.md`, `docs/kyoushvi/GOTCHAS.md`, `docs/kyoushvi/specs/L-review-handoff.md` | Selesai |

Yang sebagian / menunggu Kyoushvi:
- Baseline di `E:\Keshii\Dev\test-runs\review\_baseline\` sudah dibuat otomatis dalam status **unsigned** dari run
  `p0_07_verify` (9 gambar view). Status `signed` dan status baris `accepted` menunggu tinjauan Kyoushvi.
- Membaca langsung hasil harness P0-04 (`E:\Keshii\Dev\test-runs\harness\e03e97b`) secara read-only; tidak bergantung
  pada `tools/kyoushvi/golden/` (lane paralel `L-golden` / P0-05).

## 2. Metrik sebelum → sesudah (target)

| Metrik | Target | Sebelum | Sesudah | Perintah |
|---|---|---|---|---|
| Paket lengkap 3 karakter (Changli, Yvonne, Nanally) | 1 perintah membangun contact sheet, turntable, playblast 3 dtk 540×960, metrik & `index.html` di luar repo (P0-07) | Belum ada | **260,8 dtk** di `E:\Keshii\Dev\test-runs\review\p0_07_verify\`: 3 contact sheet (`1092×640`), 9 frame, 3 turntable MP4, 3 playblast walk MP4, `index.html`, `review_metrics.json`, 0 capture error | `python tools\kyoushvi\review\pack.py --change p0_07_verify --features walk` |
| Kepadatan & estimasi waktu tinjau / fitur | ≤ 2 menit & ≤ 2 layar (P0-07, PRODUCT-07) | Manual di Blender | **9 media/fitur** (3 kolom × 1 baris), **0,95 layar** (800 px) / **0,70 layar** (1080 px), estimasi **39 dtk** | `python -m unittest -v tests\kyoushvi\p0_07_review_test.py` |
| Pixel gate: Changli (Gustling Waters) | PASS (SETUP-06) | Tidak ada | **PASS**: near-black **4,4 %**, magenta 0,0 %, 117.870 vertex dievaluasi | `python tools\kyoushvi\review\pack.py --change p0_07_verify --features walk` |
| Pixel gate: Yvonne (Endfield) | PASS (SETUP-06) | Tidak ada | **PASS**: near-black **5,0 %**, magenta 0,0 %, 105.544 vertex dievaluasi | `python tools\kyoushvi\review\pack.py --change p0_07_verify --features walk` |
| Pixel gate: Nanally mentah (NTE) | FAIL (SETUP-06, P0-07) | Tidak ada | **FAIL** (exit 1): near-black **89,1 %** (`front` 88,6 %, `three_quarter` 89,1 %, `face` 67,2 % > 35,0 %) | `python tools\kyoushvi\review\pack.py --change p0_07_verify --features walk` |
| Pixel gate: Changli forced Jonn shader | FAIL (SETUP-06, P0-07) | Tidak ada (lolos hitam) | **FAIL** (exit 1, 16,5 dtk): near-black **100,0 %**, **ΔE2000 = 45,99**, **SSIM = 0,4927** vs baseline | `python tools\kyoushvi\review\pack.py --change p0_07_jonn --cases WUTHERING_WAVES --force-jonn --skip-turntable --skip-playblasts` |
| Tes sintetis tanpa GPU (`p0_07_review_test.py`) | Lulus tanpa GPU (P0-07) | 0/9 (belum ada) | **9/9 OK** (termasuk 2 tes numpy di Python Blender), `p0_07_review_blender.py` **7/7 PASS**, `e_08_nightly_test.py` **4/4 OK**, ruff **0** | `python -m unittest -v tests\kyoushvi\p0_07_review_test.py tests\kyoushvi\e_08_nightly_test.py` |

## 3. Tes yang dijalankan dan hasilnya

- `python -m unittest -v tests\kyoushvi\p0_07_review_test.py tests\kyoushvi\e_08_nightly_test.py` -> **13 tests OK (2 skipped di Python sistem, dijalankan penuh di Python Blender via `WithBlenderPython`)**, exit 0.
- `& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_07_review_blender.py` -> **7 passed, 0 failed**, exit 0.
- `C:\Users\Raid\AppData\Local\Microsoft\WinGet\Links\uv.EXE tool run --offline ruff check --no-cache --output-format concise setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi` -> **All checks passed (0 errors)**.
- Real GPU verification:
  - `python tools\kyoushvi\review\pack.py --change p0_07_verify --features walk` -> exit 1 (diharapkan karena Nanally mentah 89,1 % hitam FAIL; Changli 4,4 % PASS, Yvonne 5,0 % PASS; 0 capture error; `userpref.blend` tidak ditulis; `.gpu.lock` dilepas).
  - `python tools\kyoushvi\review\pack.py --change p0_07_jonn --cases WUTHERING_WAVES --force-jonn --skip-turntable --skip-playblasts` -> exit 1 (diharapkan: Changli+Jonn 100,0 % hitam FAIL, ΔE2000 45,99, SSIM 0,4927).
- Full fast tier (`python tools\kyoushvi\run_all.py --tier fast --skip-harness --jobs 1`): **161/164 passed** dalam 3804 s (ruff 0, expected red 39 cek di 5 temuan tidak berubah, 0 XPASS). Tiga item merah saat run penuh:
  1. `p0_07_review_test.py` (9/9 OK, tetapi stdout `FAIL pixel_gate Nanally` dari sub-uji CLI tertangkap parser `run_all.py`): diperbaiki dengan menangkap stdout via `contextlib.redirect_stdout`.
  2. `q_04_job_blender.py` J2 & `s1_60_ragdoll_clear_blender.py` B-30: load flake terdokumentasi (`HANDOFF-ANTIGRAVITY.md` §4).
  - Rerun terarah via `run_all.py --tier fast --skip-harness --jobs 1 --only "p0_07*" --only "e_08*" --only "q_04_job*" --only "s1_60*"`: **GREEN 5/5** dalam 87 s (`e_08_nightly_test.py` 4/4, `p0_07_review_test.py` 7/7 + 2 di Python Blender, `p0_07_review_blender.py` 7/7, `q_04_job_blender.py` 18/18, `s1_60_ragdoll_clear_blender.py` 86/86).

Tes lama yang diubah / entri `expected_red.json` yang dihapus: **tidak ada**.

## 4. Wiring UI (untuk integrator; file yang tidak boleh diedit lane)

Tidak ada wiring UI add-on Blender (`setup_wizard/` tidak disentuh).

Baris untuk `docs/kyoushvi/STATUS.md` (sesuaikan kolom tabel):
- `P0-07 | Visual review pack | built | tools/kyoushvi/review/** + nightly.ps1 hook; p0_07_review_test 9/9, p0_07_review_blender 7/7, e_08_nightly_test 4/4; real GPU pack 260.8 s (Changli 4.4% PASS, Yvonne 5.0% PASS, Nanally 89.1% FAIL, forced Jonn 100% FAIL, 0.95 screens) | Kyoushvi review & sign baseline`

Baris untuk `docs/kyoushvi/UNTUK-KYOUSHVI.md`: lihat bagian 5 di bawah.

File di luar `tools/kyoushvi/review/**` yang disentuh (sesuai scope):
- `tools/kyoushvi/nightly.ps1` (blok `# 3. ===== HOOK ... =====` saja: memanggil `review\pack.py --change nightly-<date> --out <runDir>\review` pada run malam penuh, melewati hook berat saat `-Only` dipakai agar `e_08_nightly_test.py` tetap cepat).
- `docs/kyoushvi/GOTCHAS.md` (satu baris catatan tes P0-07).

## 5. Catatan untuk Kyoushvi (untuk `UNTUK-KYOUSHVI.md`)

**Paket tinjauan visual (P0-07)**
1. Buka file statis ini langsung di browser (tanpa internet, tidak perlu buka Blender):
   `E:\Keshii\Dev\test-runs\review\p0_07_verify\index.html`
2. Cek apakah 3 karakter (Changli, Yvonne, Nanally) terlihat rapi dalam 1 baris tanpa banyak scroll (≤ 2 layar):
   - Klik contact sheet untuk zoom (Front, 3/4, Face).
   - Klik **Play all 3s** di kanan atas untuk memutar semua playblast 3 detik + turntable bersamaan.
   - Cek badge: Changli & Yvonne **Gate PASS**, Nanally mentah **Gate FAIL** (89,1 % hitam karena tekstur dasar NTE belum diperbaiki).
   - Bandingkan juga hasil gagal shader Jonn di `E:\Keshii\Dev\test-runs\review\p0_07_jonn\index.html` (**Gate FAIL**, 100 % hitam, ΔE2000 45,99).
3. Klik **Approve** / **Reject** lalu **Save decision.json** (atau jalankan `python tools\kyoushvi\review\pack.py --serve E:\Keshii\Dev\test-runs\review\p0_07_verify` supaya klik tombol langsung menyimpan `decision.json` di samping `index.html`).
4. Setelah puas dengan tampilan baseline, tandatangani baseline sekali dengan:
   `python tools\kyoushvi\review\pack.py --sign-baseline --from E:\Keshii\Dev\test-runs\review\p0_07_verify`
5. Untuk perubahan berikutnya, cukup jalankan satu perintah:
   `python tools\kyoushvi\review\pack.py --change <nama-perubahan> --features walk`

## 6. Masalah terbuka & default yang diambil

- **Ambang near-black gerbang piksel (35 %)**: terukur Changli 4,4 %, Yvonne 5,0 %, Nanally mentah 89,1 %, Jonn paksa 100,0 %; batas default 35 % memberi ruang aman untuk karakter berbaju gelap sambil tetap menembak Nanally mentah dan Jonn. Bisa diubah lewat `--max-black-share`.
- **Ambang magenta (0,5 %)**: tekstur hilang Blender berwarna magenta cerah; 0,5 % piksel siluet sudah menggagalkan gerbang.
- **Sumber karakter**: membaca hasil harness P0-04 langsung secara read-only (`windowed.common.find_harness_dir`); bila nanti ingin membaca manifest `tools/kyoushvi/golden/` dari P0-05 (`L-golden`), cukup tambahkan opsi `--golden-manifest` di `pack.py`.
- **Nightly dengan Nanally mentah**: selama `Nanally_result.blend` di harness P0-04 masih dalam kondisi mentah (tanpa Repair Look, 89,1 % hitam), hook review di `nightly.ps1` akan melaporkan `fail` (tepat sesuai SETUP-06: Nanally rusak tidak boleh lolos diam-diam).

## 7. Cek lokal yang perlu

Semua cek lokal GPU sudah dijalankan di laptop ini (`p0_07_verify` dan `p0_07_jonn`). Untuk mengulang di komputer Windows setelah merge:
```powershell
python tools\kyoushvi\review\pack.py --change p0_07_verify --features walk
python tools\kyoushvi\review\pack.py --change p0_07_jonn --cases WUTHERING_WAVES --force-jonn --skip-turntable --skip-playblasts
python -m unittest -v tests\kyoushvi\p0_07_review_test.py tests\kyoushvi\e_08_nightly_test.py
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_07_review_blender.py
```

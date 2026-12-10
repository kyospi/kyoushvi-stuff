# L-golden handoff (P0-05)

Branch `ky/L-golden` (worktree `E:\Keshii\Dev\wt\L-golden`), based on `kyoushvi/main` @ `23425c8`.
No add-on runtime code touched (`setup_wizard\` unchanged). Spec: `docs/kyoushvi/specs/P0-05.md`.
Outputs built outside the repo at `E:\Keshii\Dev\test-runs\golden\47cd632\` (98 `.blend` + 98 `.metrics.json` + `manifest.json`).

## 1. Yang selesai dan yang sebagian

### Selesai
| Commit | Isi |
|---|---|
| `c507b2b` | `docs/kyoushvi/specs/P0-05.md` (mini-spec + kontrak manifest v1 untuk P0-07 `L-review`) |
| `4fc4ea9` | `tools/kyoushvi/golden/__init__.py`, `common.py`, `compare.py`, `tests/kyoushvi/p0_05_golden_test.py` |
| `47cd632` | `tools/kyoushvi/golden/worker.py`, `build.py`, `run.py`, hook `tools/kyoushvi/nightly.ps1`, `tests/kyoushvi/p0_05_golden_synth_blender.py` |
| `b265d97` | `tools/kyoushvi/golden/manifest.json` (baseline 98 golden karakter asli, 103,5 KB) |
| `cd28531` | `tests/kyoushvi/p0_05_golden_harness_blender.py` (verifikasi karakter asli di `--tier full` saja) |
| (commit docs) | Update angka sesudah di `docs/kyoushvi/specs/P0-05.md`, catatan tes di `docs/kyoushvi/GOTCHAS.md`, dan file handoff ini |

### Sebagian / menunggu keputusan Kyoushvi
- **Klip acuan Kyoushvi (keputusan D-13)**: Kyoushvi belum memberikan klip acuannya. Hook `reference_clips` sudah terpasang di `common.py`, `manifest.json`, dan laporan `compare.py` dengan status `"belum ada"`.
- **Pasangan Copy Motion (`Fluorite -> Elyms`)**: `Fluorite_result.blend` belum ada di 8 kasus harness P0-04 (`tools/kyoushvi/harness/common.py`), walau aset mentahnya ada di `E:\Keshii\Ngedit\3D Asset\ENDFIELD\CHARACTER\FBX\Fluorite\Fluorite`. `build.py` memakai fallback otomatis `Yvonne -> Elyms` (Endfield -> NTE) dan mencatat `pair_requested: "Fluorite->Elyms"`, `pair_actual: "Yvonne->Elyms"`, serta `fallback_reason` di manifest. Begitu `Fluorite_result.blend` tersedia (atau `ANIMATE_FLUORITE_BLEND` diisi), `build.py` langsung memakainya tanpa ubah kode.

## 2. Metrik sebelum -> sesudah (target)

| Kriteria | Target (ROADMAP / AUDIT) | Sebelum | Sesudah | Perintah |
|---|---|---|---|---|
| Rebuild semua golden (1 perintah) | 8 karakter x 6 klip + pasangan Copy Motion x 30/60 fps = 98 golden (P0-05) | 0 (belum ada) | **98/98 PASS**, 0 error dalam **3677,7 dtk** (~61,3 m) ke `E:\Keshii\Dev\test-runs\golden\47cd632\` (Changli 390,1 s, Jinhsi 231,5 s, Carlotta 288,2 s, Yvonne 279,8 s, Laevatain 1199,1 s, Nanally 309,0 s, Mint 377,5 s, Elyms 504,9 s, Copy Motion pair 97,5 s); manifest repo 103,5 KB | `python tools/kyoushvi/golden/build.py --update-manifest` |
| Determinisme hash (2x run commit sama) | 0 berubah | — | Sintetis: **14/14 identik, 0 berubah** (38,6 s + 54,7 s). Karakter asli (Changli 6 klip + Copy Motion @ 30 fps): **7/7 identik, 0 berubah** (163,7 s) | `tests/kyoushvi/p0_05_golden_synth_blender.py` & `p0_05_golden_harness_blender.py` |
| Fault injection (`--fault walk-stride`) | `compare` exit 1, hanya golden walk yang berubah + delta metrik | — | Sintetis: exit 1, berubah `['hero/walk_forward_30fps', 'hero/walk_in_place_30fps']`, identik `['hero/dance_128_30fps']` (`stride_range_m` +12,34 %, `foot_skate_m` +11,12 %). Changli asli: exit 1, berubah `['changli/walk_forward_30fps', 'changli/walk_in_place_30fps']`, identik `['changli/dance_128_30fps']` (101,6 s) | `python tools/kyoushvi/golden/build.py --fault walk-stride` + `compare.py` |
| Unit test sintetis (`--tier fast --skip-harness`) | Lulus tanpa harness | 0/10 (merah) | **10/10 PASS** (0,81 s) | `python -m unittest -v tests/kyoushvi/p0_05_golden_test.py` |
| Blender sintetis (`--tier fast --skip-harness`) | Lulus tanpa harness | Belum ada | **11/11 PASS** (106,6 s) | `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_05_golden_synth_blender.py` |
| Blender harness (`--tier full` saja) | Skip di fast, jalan di full | Belum ada | **5/5 PASS** (265,3 s); `run_all --tier fast --list` menandainya `real characters only: --tier full` | `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_05_golden_harness_blender.py` |
| Hook nightly E-08 | `nightly.ps1` panggil `golden/run.py`, tes E-08 tetap hijau | Hook missing | `e_08_nightly_test.py`: **4/4 PASS** (2,57 s); `golden/run.py` teruji exit 0 + tulis `compare_report.json`/`.md` | `python -m unittest -v tests/kyoushvi/e_08_nightly_test.py` |

## 3. Tes yang dijalankan dan hasilnya

- `python -m unittest -v tests/kyoushvi/p0_05_golden_test.py`: **10 passed, 0 failed, 0 skipped** (0,81 s).
- `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_05_golden_synth_blender.py`: **11 passed, 0 failed** (~107 s).
- `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_05_golden_harness_blender.py`: **5 passed, 0 failed** (~265 s).
- `python -m unittest -v tests/kyoushvi/e_08_nightly_test.py`: **4 passed, 0 failed** (2,57 s).
- `ruff check --no-cache setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`: **0 errors**.
- `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1`: **GREEN in 2603 s: 164 passed, 0 failed, 0 timed out, 0 errors, 11 skipped** (expected red: 39 checks in 5 findings, unchanged; `p0_05_golden_test.py` + `p0_05_golden_synth_blender.py` + `e_08_nightly_test.py` + `ruff` all passed; `p0_05_golden_harness_blender.py` skipped as `--tier full` only).

## 4. Wiring UI dan integrator (exact lines; file milik integrator tidak diedit)

Tidak ada perubahan UI add-on (`animate_sections.py`, `__init__.py` tidak berubah).
File di luar `tools/kyoushvi/golden/` yang disentuh sesuai scope:
- `tools/kyoushvi/nightly.ps1` (blok `HOOK` baris 57-82 saja): melewati hook saat `-Only` diberikan dan tidak cocok dengan id hook (`golden`), agar `e_08_nightly_test.py` tetap cepat dan hijau sementara run penuh malam tetap menjalankan `golden\run.py --out <runDir>\golden`.
- `docs/kyoushvi/GOTCHAS.md` (baris 19): catatan tes P0-05.

Baris untuk ditambahkan integrator saat merge ke `kyoushvi/main`:

### `docs/kyoushvi/STATUS.md`
Tambahkan / perbarui baris `P0-05`:
```markdown
| P0-05 | Golden suite | built | `tools/kyoushvi/golden/**` (build/compare/run/manifest 98 golden karakter asli, 3677,7 dtk, 0 error); `p0_05_golden_test` 10/10, `p0_05_golden_synth_blender` 11/11 (14/14 deterministik, `--fault walk-stride` terdeteksi), `p0_05_golden_harness_blender` 5/5 (7/7 deterministik di Changli+Copy Motion, `--tier full` saja); hook `nightly.ps1` + D-13 (`belum ada`); fallback Copy Motion `Yvonne->Elyms` | — |
```

### `docs/kyoushvi/UNTUK-KYOUSHVI.md`
Tambahkan bagian pendek dari poin 5 di bawah.

### Catatan integrasi dengan `L-review` (P0-07)
- `L-review` membaca `tools/kyoushvi/golden/manifest.json` (schema v1) dan file `.blend`/`.metrics.json` di `E:\Keshii\Dev\test-runs\golden\<commit>\<blend_rel>` (hasil build saat ini sudah tersedia di `E:\Keshii\Dev\test-runs\golden\47cd632\`).
- `tools/kyoushvi/nightly.ps1`: `L-review` mungkin juga mengisi hook `review\pack.py` di blok yang sama; cek diff `nightly.ps1` saat merge agar pengecekan `-Only` tetap berlaku untuk kedua hook (`golden` dan `review`).

## 5. Catatan untuk Kyoushvi (bahasa Indonesia, untuk `UNTUK-KYOUSHVI.md`)

**Golden suite (P0-05)**
1. Sekarang semua 8 karakter uji (Changli, Jinhsi, Carlotta, Yvonne, Laevatain, Nanally, Mint, Elyms) plus pasangan Copy Motion bisa dibangun ulang otomatis dengan satu perintah:
   `python tools\kyoushvi\golden\build.py`
2. File `.blend` dan metrik per frame disimpan di luar repo (`E:\Keshii\Dev\test-runs\golden\<commit>`), jadi repo git tetap ringan (hanya `manifest.json` 103 KB). File hasil setup lama dan file edit di `E:\Keshii\Ngedit\` tidak pernah ditimpa.
3. Tes malam (`nightly.ps1`) otomatis menjalankan `golden\run.py` dan melapor di laporan pagi bila ada gerakan/rambut/lipsync yang berubah dibanding baseline.
4. **Yang masih menunggu dari Kyoushvi:**
   - **D-13 (klip acuan):** kalau sudah ada klip video/VMD acuan pilihan sendiri, kasih tahu path/daftarnya agar dimasukkan ke hook `reference_clips` (sekarang tercatat `belum ada`).
   - **Fluorite:** aset mentah Fluorite ada di `E:\Keshii\Ngedit\3D Asset\ENDFIELD\CHARACTER\FBX\Fluorite\Fluorite`, tapi belum masuk daftar 8 karakter harness P0-04. Mau ditambah sebagai karakter ke-9 di harness supaya pasangan Copy Motion benar-benar `Fluorite -> Elyms` (sekarang fallback otomatis ke `Yvonne -> Elyms`)?

## 6. Masalah terbuka & temuan kecil
- Tidak ada red dari lane ini. Tidak ada tes lama atau `expected_red.json` yang diubah.
- Catatan minor: di `worker.py`, `_select_only` mencoba `scene.ky_character = rig.name` padahal `Scene.ky_character` adalah pointer `Object` (`scene.ky_character = rig`); ini sudah tertangkap rapi dan tidak mempengaruhi build karena semua operator dipanggil dengan argumen `rig` eksplisit. Bisa dirapikan nanti (tidak mengubah hash; tetap biarkan untuk menghindari invalidasi manifest kecuali di-rebuild).
- Catatan durasi: full rebuild 98 golden memakan ~61 menit pada laptop (terbesar: Laevatain PMX 1199 dtk karena banyak bone rok/rambut). Cocok untuk jadwal malam (`nightly.ps1`), bukan `--tier fast`.

## 7. Cek lokal yang perlu (Windows)
- Jalankan rebuild penuh ulang jika ingin meng-stamp manifest pada commit merge `kyoushvi/main`:
  ```powershell
  python tools\kyoushvi\golden\build.py --update-manifest
  ```
- Verifikasi compare terhadap build yang sudah ada:
  ```powershell
  python tools\kyoushvi\golden\compare.py E:\Keshii\Dev\test-runs\golden\47cd632
  ```
- Tes penuh tier harness P0-05:
  ```powershell
  & "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_05_golden_harness_blender.py
  ```

# Handoff lane L-ia (Fase 4: U-01 IA mockups)

Worktree: `E:\Keshii\Dev\wt\L-ia` | Branch: `ky/L-ia` (cut from `kyoushvi/main` @ `43308fe`).
Baris: **U-01** (`UX-04`, `UX-05`, `PRODUCT-08`, keputusan **D-7**).
Catatan: tab asli Animate (`setup_wizard/kyoushvi/animate_ui.py`, `animate_sections.py`) **tidak diubah** (D-7 menunggu Kyoushvi).

## 1. Yang selesai dan yang sebagian

### Selesai
- **Mockup panel throwaway (tidak pernah didaftarkan oleh `setup_wizard`):**
  - `tools/kyoushvi/mockups/__init__.py`
  - `tools/kyoushvi/mockups/u01_panels.py` (Mockup A = 4 tab tetap dirapikan; Mockup B = 5 tab tugas + tombol `Reference` di bar atas; keduanya mengikuti D-4 dan pola satu tombol utama + `More`; menyimpan data `CLICK_PATHS` 5 pekerjaan umum).
  - `tools/kyoushvi/mockups/capture_u01.py` (skrip berjendela Blender 5.2 pada karakter nyata Changli, lebar 280 px, `use_region_overlap = False`, tanpa piksel karakter, mengembalikan panel asli dan tidak pernah menulis `userpref.blend` atau `.blend`).
  - `tools/kyoushvi/mockups/run_u01_capture.py` (pembungkus CLI lewat `tools/kyoushvi/windowed/runner.py` di bawah kunci GPU `E:\Keshii\Dev\wt\.gpu.lock`).
- **12 screenshot berjendela 280 px pada Changli nyata (`docs/kyoushvi/ui/U-01/`):**
  - Mockup A: `mockup_a_character.png` (280x418), `mockup_a_animate.png` (280x599), `mockup_a_shot.png` (280x395), `mockup_a_render.png` (280x390), `mockup_a_overview.png` (1186x623).
  - Mockup B: `mockup_b_character.png` (280x413), `mockup_b_body.png` (280x464), `mockup_b_face.png` (280x483), `mockup_b_polish.png` (280x580), `mockup_b_shot.png` (280x580), `mockup_b_overview.png` (1480x604).
  - Perbandingan utama berdampingan: `compare_a_vs_b_main.png` (1200x623, kiri A: Animate vs kanan B: Body | Face | Polish).
- **Spec & dokumen keputusan untuk Kyoushvi (bahasa Indonesia):**
  - `docs/kyoushvi/specs/U-01.md` (mockup A vs B berdampingan, tabel hitungan klik 5 pekerjaan umum, tabel angka terukur, kelebihan/kekurangan, rekomendasi **Pilihan B**, dan cara Kyoushvi menjawab D-7).
- **Tes otomatis headless (`--tier fast`):**
  - `tests/kyoushvi/u_01_mockups_blender.py` (36 cek: penjaga D-7 tab asli utuh, 0 mockup terdaftar di `setup_wizard`, 7 aturan D-4 di A & B, `<= 12` kontrol per section sebelum More, `<= 1` tombol utama per section, 0 properti ganda UX-05, 0 label terpotong pada 280 px termasuk baris enum yang dilebarkan, B `<= 4` section & `<= 12` kontrol default per tab, konsistensi 5 pekerjaan umum `CLICK_PATHS`, keberadaan & lebar 280 +/- 8 px ke-12 PNG).

### Commit yang perlu dibuat supervisor (sandbox menolak `index.lock` di `.git/worktrees/L-ia`)
`git commit` gagal sekali dengan `fatal: Unable to create 'E:/Keshii/Dev/gacha-setup-kyoushvi/.git/worktrees/L-ia/index.lock': Permission denied` (tidak dicoba ulang sesuai aturan).

- **Commit 1 (semua file U-01):**
  - File:
    - `tools/kyoushvi/mockups/__init__.py`
    - `tools/kyoushvi/mockups/u01_panels.py`
    - `tools/kyoushvi/mockups/capture_u01.py`
    - `tools/kyoushvi/mockups/run_u01_capture.py`
    - `docs/kyoushvi/ui/U-01/*.png` (12 file PNG)
    - `docs/kyoushvi/specs/U-01.md`
    - `tests/kyoushvi/u_01_mockups_blender.py`
    - `docs/kyoushvi/specs/L-ia-handoff.md`
  - Pesan commit:
    ```text
    feat(u-01): add sidebar IA mockups A (4 tabs) vs B (5 task tabs) and 280 px Changli screenshots

    Build two throwaway sidebar IA mockups under tools/kyoushvi/mockups/ (never registered by
    setup_wizard, real 4 tabs untouched per D-7) following D-4 and 'one main button + More':
    - Mockup A: 4 fixed tabs (Character / Animate / Shot / Render) tidied; max 9 sections in Animate,
      44 controls when all sections open before More (down from ~140), 23 clicks across 5 common jobs.
    - Mockup B: 5 task tabs (Character / Body / Face / Polish / Shot) + top-bar Reference toggle;
      <= 4 sections/tab, <= 12 default controls/tab (3-12), max 19 all-open before More, 21 clicks.

    Captured 12 clean 280 px windowed PNGs on Changli (region overlap off, GPU lock via windowed
    runner, 16/16 PASS) under docs/kyoushvi/ui/U-01/, documented side-by-side comparison, click-path
    table and recommendation for Kyoushvi in docs/kyoushvi/specs/U-01.md, and verified with
    tests/kyoushvi/u_01_mockups_blender.py (36/36 PASS, 0 truncated labels at 280 px, 0 duplicate
    properties, ruff 0 errors).

    Assisted-by: Gemini 4 Neon (Antigravity)
    ```

## 2. Metrik sebelum -> sesudah (target)

| Metrik | Target (ROADMAP / AUDIT) | Hari ini (v0.9.0) | Mockup A (4 tab) | Mockup B (5 tab) | Perintah |
|---|---|---|---|---|---|
| Maks section per tab (di luar Activity) | <= 4-5 (PRODUCT-08 / AUDIT-10) | 9 (Animate) | 9 (Animate) | **4** (`Body=4`, lainnya 2-3) | `tests/kyoushvi/u_01_mockups_blender.py` |
| Kontrol default terbuka per tab | <= 12 (UX-04 / U-02) | ~32 di Animate | 3-5 (+9 header Animate) | **3-12** (semua <= 12) | `tests/kyoushvi/u_01_mockups_blender.py` |
| Kontrol saat semua section di 1 tab dibuka (sebelum More) | Seringkas mungkin (UX-04) | ~140 di Animate | 44 (76 dgn More) | **7-19** (maks 31 dgn More) | `tests/kyoushvi/u_01_mockups_blender.py` |
| Maks kontrol per section sebelum `More` | <= 12 (UX-04 / U-02) | > 20 di Face/Hands | **<= 8** | **<= 8** | `tests/kyoushvi/u_01_mockups_blender.py` |
| Properti ganda lintas section | 0 (UX-05) | rambut 4-6 tempat | **0** (65 properti unik) | **0** (62 properti unik) | `tests/kyoushvi/u_01_mockups_blender.py` |
| Label terpotong di 280 px | 0 (U-02) | ada | **0** | **0** | `tests/kyoushvi/u_01_mockups_blender.py` |
| Total klik 5 pekerjaan umum (setup, walk, alive, short 15 s, render) | Lebih ringkas | 26 (+2 slider) | 23 | **21** (0 scroll) | `tests/kyoushvi/u_01_mockups_blender.py` |
| Screenshot 280 px Changli (windowed, GPU lock) | 12 PNG valid, 280 +/- 8 px | 0 | 5 PNG (280 px) | 7 PNG (280 px) | `python tools/kyoushvi/mockups/run_u01_capture.py` |

## 3. Tes yang dijalankan dan hasilnya

- **TDD merah (sebelum `tools/kyoushvi/mockups/`):**
  - `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_01_mockups_blender.py`: **3 passed, 1 failed** (`ModuleNotFoundError: No module named 'tools.kyoushvi.mockups'`).
- **Capture berjendela 280 px pada Changli (`E:\Keshii\Dev\test-runs\harness\e03e97b\WUTHERING_WAVES\Changli_result.blend`, GPU lock):**
  - `python tools/kyoushvi/mockups/run_u01_capture.py`: **16 passed, 0 failed**, `EXIT=0`, `RUN_ALL origin: E:\Keshii\Dev\wt\L-ia\setup_wizard`, `userpref.blend` tidak tertulis.
- **Tes headless U-01 (sesudah):**
  - `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_01_mockups_blender.py`: **36 passed, 0 failed**, `EXIT=0`.
- **Ruff (seluruh lint path `setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`):**
  - `ruff check --no-cache --output-format concise setup_wizard\kyoushvi tests\kyoushvi tools\kyoushvi`: **All checks passed! (`EXIT=0`)**.
- **Suite `run_all.py` targeted (UI + windowed + cache + status + U-01 + ruff, `--tier fast --skip-harness --jobs 1`):**
  - `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only ruff --only "u_01*" --only "r2_ux*" --only "f1_4*" --only "p0_06*" --only "test_p0_06*" --only "p0_12*" --only "x_03*" --only "x_04*"`: **GREEN in 66 s: 12 passed, 0 failed, 0 errors** (`ruff` 0 findings, `p0_06_windowed_test` 6, `p0_12_status_test` 10, `f1_4_animate_ui` 28, `p0_06_windowed` 7, `r2_ux` 162, `u_01_mockups` 36, `x_03_drawcost` 11, `x_03_sidebar_cache` 19, `x_03b_shader_cache` 12, `x_04_vram` 15, `x_04_vram_cache` 13).
- **Full fast tier (149 item, ~69 menit di `--jobs 1`):** belum dijalankan penuh di sesi print-mode ini (0 file `setup_wizard/` diubah); supervisor menjalankan gate penuh (`python tools/kyoushvi/run_all.py --tier fast --jobs 1`) sebelum merge ke `kyoushvi/main`.

## 4. Wiring UI dan catatan untuk integrator (file bersama yang tidak diedit)

Tidak ada file `setup_wizard/` maupun tes lama maupun `expected_red.json` yang diubah. Baris tepat yang perlu ditambahkan integrator saat merge ke `kyoushvi/main`:

### `docs/kyoushvi/STATUS.md`
Tambahkan 1 baris di tabel status (setelah baris terakhir, dan naikkan jumlah baris +1 serta `built` +1; jalankan `python -m unittest tests/kyoushvi/p0_12_status_test.py`):
```markdown
| U-01 | Mockup arsitektur sidebar Animate (D-7): dua mockup 280 px pada Changli nyata (`A` = 4 tab tetap dirapikan vs `B` = 5 tab tugas + tombol `Reference` di bar atas), keduanya mengikuti D-4 dan satu tombol utama + `More`, dilengkapi tabel klik 5 pekerjaan umum dan rekomendasi di `specs/U-01.md`; tab asli belum diubah | `built` | Baru 28 Nov 2026 (`specs/U-01.md`, lane L-ia, Fase 4; `u_01_mockups_blender.py` 36/36, capture berjendela `run_u01_capture.py` 16/16 pada Changli, 12 PNG di `docs/kyoushvi/ui/U-01/`, ruff 0 error): Mockup A Animate 9 section / 44 kontrol dibuka / 23 klik; Mockup B <= 4 section per tab / 3-12 kontrol default / maks 19 dibuka / 21 klik (hari ini 26 klik + 2 slider); 0 label terpotong di 280 px, 0 properti ganda. Rekomendasi: **B**. Menunggu pilihan D-7 dari Kyoushvi sebelum `U-02` | – |
```
Dan tambahkan 1 baris di `## Riwayat`:
```markdown
- 28 Nov 2026: merge lane L-ia (Fase 4, U-01). Baris baru U-01 = `built` (12 screenshot 280 px Changli di `docs/kyoushvi/ui/U-01/`, `specs/U-01.md`, `u_01_mockups_blender.py` 36/36, tab asli utuh menunggu D-7).
```

### `docs/kyoushvi/UNTUK-KYOUSHVI.md`
Tambahkan di bagian **Perlu keputusan**:
```markdown
- **D-7 (Tata letak sidebar Animate, baris U-01):** buka `docs/kyoushvi/specs/U-01.md` dan lihat `docs/kyoushvi/ui/U-01/compare_a_vs_b_main.png` (kiri **A** = 4 tab tetap dirapikan, kanan **B** = 5 tab tugas `Character | Body | Face | Polish | Shot` + tombol `Reference` di bar atas). Rekomendasi: **Pilih B** (maks 4 section per tab, 21 klik vs 23 di A / 26 hari ini, 0 scroll). Balas **"Pilih B"** atau **"Pilih A"** (boleh dengan catatan penyesuaian) agar `U-02` bisa mulai mengubah tab asli.
```

### `CLAUDE.md` (catatan tes)
Tambahkan 1 baris di daftar tes:
```markdown
- `tests/kyoushvi/u_01_mockups_blender.py` (36 checks): verifies U-01 Mockup A (4 fixed tabs) and Mockup B (5 task tabs) under `tools/kyoushvi/mockups/`, D-4 compliance, <= 12 controls/section before More, 0 duplicate props, 0 truncated labels at 280 px, 5-job `CLICK_PATHS`, real add-on tabs untouched (D-7), and 12 windowed PNGs in `docs/kyoushvi/ui/U-01/`.
```

## 5. Catatan untuk Kyoushvi

1. Buka `docs/kyoushvi/ui/U-01/compare_a_vs_b_main.png` untuk langsung membandingkan tab kerja inti: kiri garis biru = **Mockup A** (tab `Animate` tetap menampung 9 section), kanan garis biru = **Mockup B** (dipecah jadi 3 tab fokus `Body`, `Face`, `Polish`).
2. Jika ingin lihat semua tab lengkap: buka `docs/kyoushvi/ui/U-01/mockup_a_overview.png` (4 tab A) dan `docs/kyoushvi/ui/U-01/mockup_b_overview.png` (5 tab B).
3. Baca ringkasan klik 5 pekerjaan umum dan rekomendasi di `docs/kyoushvi/specs/U-01.md`.
4. Balas pilihanmu untuk **D-7** (**"Pilih B"** atau **"Pilih A"**). Tab asli Animate belum berubah sampai kamu memilih.

## 6. Masalah terbuka

- Keputusan **D-7** menunggu konfirmasi Kyoushvi (pilihan A vs B) sebelum baris `U-02` dimulai.
- Di sandbox agen, `git commit` gagal pada `.git/worktrees/L-ia/index.lock` (Permission denied); supervisor perlu menjalankan commit di atas sebelum merge.

## 7. Cek lokal yang perlu

- **Ulangi capture 280 px di Changli (sudah lulus 16/16 di lane ini, bisa diulang kapan saja):**
  ```powershell
  python tools/kyoushvi/mockups/run_u01_capture.py
  ```
- **Gate merge penuh dengan harness di worktree / branch integrasi:**
  ```powershell
  python tools/kyoushvi/run_all.py --tier fast --jobs 1
  ```

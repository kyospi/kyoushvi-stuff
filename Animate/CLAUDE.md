# CLAUDE.md — Animate (add-on Blender milik Kyoushvi)

## Siapa & apa
- Pemilik: Kyoushvi (pemula di Blender 3D animation, pengalaman di After Effects + punya extension AE sendiri: KyoushviCurve dll). Bahasa percakapan: **Indonesia**. Bahasa UI add-on: **English**.
- Produk: **Animate** — add-on setup + animasi karakter gacha yang **lebih lengkap, lebih stabil, dan ramah pemula**. Brand dan UI milik Kyoushvi sendiri (PRD F0.6, F1.4). Basis kode: fork dari `PaoloESAN/gacha-setup` (GPL-3.0); kredit penulis asli wajib dipertahankan.

## MODE KERJA OTONOM (wajib dibaca)
Kyoushvi ingin **semua pekerjaan dikerjakan tanpa disuruh per langkah**. Ikuti PRD bagian 0.2 (aturan). Posisi, daftar merge, antrean dan keputusan terbuka ada di satu file di luar repo: **`E:\Keshii\Dev\HANDOFF.md`** (baca dulu sebelum mulai; file posisi lain sudah usang):
- Selesaikan fitur → tes lulus → commit → perbarui barisnya di `docs/kyoushvi/STATUS.md` (status hanya di sana; PRD hanya diubah bila scope atau keputusan berubah, lalu versinya dinaikkan) → **langsung lanjut ke fitur berikutnya**. Jangan berhenti untuk minta izin melanjutkan.
- Hal yang perlu dicoba/diputuskan Kyoushvi tapi tidak menghalangi: catat di `docs/kyoushvi/UNTUK-KYOUSHVI.md`, ambil asumsi paling masuk akal, lanjut.
- **Berhenti dan panggil Kyoushvi hanya** saat: butuh keputusan selera/produk yang tidak bisa ditebak dari PRD, butuh aset yang tidak ada, aksi berisiko/sulit dibatalkan, tes gagal setelah 3 pendekatan berbeda, atau satu tahap besar selesai (kirim ringkasan singkat + daftar yang perlu dicoba).
- Hemat kuota: jangan membaca ulang file besar tanpa perlu; ringkas output log.

## Penunjuk (baca sesuai kebutuhan; tidak ada yang dimuat otomatis)
- PRD, sumber kebenaran scope & prioritas (naikkan versinya bila keputusan berubah): `docs/kyoushvi/PRD.md`. Status fitur: `docs/kyoushvi/STATUS.md`. Yang dicoba/diputuskan Kyoushvi: `docs/kyoushvi/UNTUK-KYOUSHVI.md`.
- Catatan tes dan jebakan per fitur: `docs/kyoushvi/GOTCHAS.md` (grep nama modul; catatan baru masuk ke sana). Alur kode: `docs/kyoushvi/ARCHITECTURE.md`. Panduan pengguna: `docs/kyoushvi/PANDUAN.md`. Istilah UI: `docs/kyoushvi/GLOSSARY.md`.
- `docs/kyoushvi/AUDIT.md` (audit upstream), `docs/kyoushvi/KICKOFF.md` (harness), `docs/kyoushvi/COMPETITOR.md` (baca sebelum spec F2.x), `docs/kyoushvi/BUGS.md` (bug B-xx), `docs/kyoushvi/ROADMAP-10.md`. Mini-spec `docs/kyoushvi/specs/<ID>.md` wajib sebelum membangun (PRD bagian 4).

## Lingkungan
- OS: Windows. Laptop i5-11400H, **RTX 3050 4GB VRAM**, 32GB RAM → selalu pikirkan performa viewport.
- Blender utama: **5.2** (`C:\Program Files\Blender Foundation\Blender 5.2\blender.exe`). Juga ada Blender 4.5 dan Goo Engine 4.4 (opsional).
- Add-on dipasang sebagai **junction**: `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons\setup_wizard` → `<repo>\setup_wizard`. Edit kode → restart Blender untuk tes.
- Aset uji: `E:\Keshii\Ngedit\3D Asset\` (WUWA, NTE, ENDFIELD, plus script/addon komunitas yang dibedah di AUDIT.md). **Jangan pernah commit aset game ke repo.**
- Harness tes headless: `E:\Keshii\Dev\test-runs\` (karakter tambahan, smoke test, jebakan: GOTCHAS.md, bagian pertama).
- PowerShell 5 di laptop ini merusak karakter non-ASCII saat `Get-Content`/`Set-Content` tanpa `-Encoding UTF8`. Untuk edit file, pakai tool edit file, bukan pipeline PowerShell.

## Git
- **Repo lokal saja (keputusan Kyoushvi, 21 Nov 2026): tidak ada remote `origin`, jangan push.** (`kyospi/animate-kyoushvi` sudah dilepas.)
- `upstream` = PaoloESAN/gacha-setup, hanya untuk fetch update (repo publik, tanpa login); push URL-nya `DISABLED`. Branch kerja: `kyoushvi/main`.
- Tarik update upstream berkala: `git fetch upstream && git merge upstream/main`.
- Identitas git lokal sudah diatur (`kyoushvi`).
- Lane: worktree `E:\Keshii\Dev\wt\<lane>`, branch `ky/<lane>`. Merge hanya oleh integrator (`tools/kyoushvi/pre_merge.ps1 <branch> -Merge`).

## Aturan kode
1. **Fitur baru masuk modul terpisah** `setup_wizard/kyoushvi/` sebisa mungkin, supaya merge dari upstream tetap mudah. Sentuh file inti hanya untuk bug fix atau hook kecil.
2. **Jangan menelan error diam-diam.** Tidak boleh `except: pass` baru. Kumpulkan kegagalan dan tampilkan ke user (report/panel log).
3. Utamakan API data (`edit_bones`, `pose.bones`, `data.*`) daripada `bpy.ops` + `mode_set` di jalur baru.
4. Target Blender 5.2; jangan tambah kode kompatibilitas untuk Blender < 4.1.
5. Setiap operator punya `bl_description` yang menjelaskan **apa yang terjadi** dengan bahasa sederhana (user pemula).
6. GPL-3.0: pertahankan header/kredit penulis asli; file baru boleh pakai header author Kyoushvi.
7. Ide dari add-on komunitas berbayar/tertutup (BoneDynamics Pro, AKE SetUp, dll) **hanya diambil konsepnya**, tulis kode sendiri.

### Aturan tambahan fork
- Folder atau file baru di dalam folder add-on harus dibuat lewat path asli: pakai `setup_wizard.kyoushvi.paths.ensure_dir()`. Lewat junction instalasi, Windows menolaknya dengan `WinError 183` (lihat `docs/kyoushvi/specs/F0.1.md`).
- Updater upstream mati di fork (`setup_wizard/kyoushvi/fork.py`). Jangan dinyalakan lagi tanpa keputusan Kyoushvi.

## Tes
- Semua: `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1` (±70 menit; ringkasan `tools/kyoushvi/out/summary.json`, exit 0 = hijau). Sebagian: `--only "<glob>"`, `--list`. Tanpa `--skip-harness` ikut karakter harness.
- Satu tes Blender: `& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\<nama>_blender.py` (baris `PASS`/`FAIL`). Unittest: `python -m unittest tests/kyoushvi/<nama>_test.py`.
- Ruff: `uv tool run --offline ruff check --no-cache setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`.
- Fitur baru = tes headless baru yang gagal sebelum perbaikan. Cek merah yang diketahui: `tools/kyoushvi/qa/expected_red.json`. Nama tes, env var, dan jebakan per fitur: `docs/kyoushvi/GOTCHAS.md`.

# L-docs handoff (E-04: dokumen)

Lane `L-docs`, branch `ky/L-docs` (dari `ky/fase4-b4` @ `d3eb5b4`), worktree `E:\Keshii\Dev\wt\L-docs`. Belum di-merge,
belum di-push (tidak ada push). Spec: `docs/kyoushvi/specs/E-04.md` (status `built`).

## 1. Yang selesai dan yang sebagian

Selesai (commit berurutan):
- `2a3ea43` test(e-04): `tests/kyoushvi/e_04_docs_test.py` + spec `E-04.md` (merah dulu: 8 dari 10 gagal).
- `876bfe5` docs(e-04): `docs/kyoushvi/PANDUAN.md` (panduan pemula, Indonesia, label UI Inggris persis).
- `69f0f78` docs(e-04): `CLAUDE.md` 55 824 -> 6 012 byte; 82 baris catatan (baris lama 29 dan 52-132) pindah byte demi
  byte ke `docs/kyoushvi/GOTCHAS.md`, 14 kelompok fitur, plus catatan E-04 dan tempat bertanda untuk E-06.
- `3f25cef` docs(e-04): `docs/kyoushvi/ARCHITECTURE.md` (baru), `AGENTS.md` (penunjuk ke GOTCHAS/ARCHITECTURE/PANDUAN,
  PRD dibaca bila perlu, merge memperbarui GOTCHAS), `README.md` bagian fork menunjuk PANDUAN.
- `4eaaecf` style(e-04): newline di akhir file (ruff W292). Commit handoff ini menyusul.

Sebagian: fast tier penuh belum dijalankan (lihat bagian 3 dan 6).

## 2. Metrik sebelum -> sesudah (target)

| Metrik | Sebelum | Sesudah | Target | Perintah |
|---|---|---|---|---|
| Ukuran `CLAUDE.md` | 55 824 byte | 6 012 byte (6 063 dengan CRLF di disk) | <= 6 144 | `python -m unittest tests/kyoushvi/e_04_docs_test.py` (D1) |
| @-include di CLAUDE.md / AGENTS.md | 1 / 0 | 0 / 0 | 0 | idem (D2) |
| Token ber-backtick CLAUDE.md lama yang hilang | - | 0 dari 747 | 0 | idem (D3) |
| Baris catatan yang tidak ada apa adanya di GOTCHAS | - | 0 dari 82 | 0 | skrip sekali jalan (lihat commit `69f0f78`) |
| Teks tebal PANDUAN yang bukan string UI add-on | PANDUAN belum ada | 0 dari 67 | 0 | idem (P1) |
| Langkah perjalanan U-03 yang tidak urut di PANDUAN | - | 0 (9 langkah kartu + Open Folder/Play) | 0 | idem (P2) |
| Topik wajib PANDUAN yang hilang | - | 0 dari 25 | 0 | idem (P3) |
| Kata developer di PANDUAN | - | 0 | 0 | idem (P4) |

## 3. Tes yang dijalankan dan hasilnya

- `python -m unittest tests/kyoushvi/e_04_docs_test.py`: 10/10 lulus (sebelum dokumen: 8 gagal).
- `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only "e_04*" --only "p0_12*" --only "f0_6*"
  --only "u_04_names_test*"`: GREEN, 4 lulus, 0 gagal (13 dtk).
- `tests\kyoushvi\f0_6_branding_blender.py` (membaca README): exit 0, 18 PASS, 0 FAIL (K6 kredit README tetap).
- Ruff (`setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`): All checks passed.
- Fast tier penuh (`--tier fast --skip-harness --jobs 1`, ±70 menit): **belum dijalankan**. Satu perintah foreground di
  sesi ini dibatasi 10 menit. Tidak ada kode `setup_wizard` yang berubah dan hanya satu tes baru (unittest), jadi
  risiko kecil, tapi integrator tetap menjalankannya di gate merge.

## 4. Wiring UI

Tidak ada wiring UI (hanya dokumen). File di luar lane yang disentuh, dengan alasan:
- `CLAUDE.md` (milik integrator menurut COMMON, tetapi disebut eksplisit di lingkup E-04): dipendekkan. **Untuk
  integrator:** saat merge, lane lain yang menambah baris catatan tes di `CLAUDE.md` akan konflik. Pindahkan baris itu
  ke bagian fiturnya di `docs/kyoushvi/GOTCHAS.md`, jangan kembalikan ke CLAUDE.md (D1 merah di atas 6 144 byte).
  Baris U-10 dan E-02 dari batch 4 sudah ikut pindah (kelompok "Sidebar Animate" dan "Fork, setup ...").
- `AGENTS.md`, `README.md` (bagian fork saja, di atas garis `---`): penunjuk.
- E-06 (lane L-aebridge): catatannya masuk di `docs/kyoushvi/GOTCHAS.md`, bagian terakhir
  `## After Effects bridge (E-06, lane L-aebridge)`, ganti baris komentar `<!-- E-06: ... -->` dengan catatan
  satu baris, gaya sama dengan baris lain (contoh: `- E-06 (AE bridge): `python -m unittest tests/kyoushvi/<tes>` ...`).
- Baris untuk `docs/kyoushvi/STATUS.md` (integrator): `| E-04 | Docs (PANDUAN, CLAUDE.md <= 6 KB, GOTCHAS, ARCHITECTURE) | `built` | ... |`
  dengan angka di bagian 2; `UNTUK-KYOUSHVI.md`: langkah di bagian 5 di bawah.

## 5. Catatan untuk Kyoushvi

- Buka `docs\kyoushvi\PANDUAN.md` (atau link "user guide" di bagian atas README). Coba ikuti bagian 2 "Dari scene kosong
  sampai video MP4" di Blender, dari *File > New > General* sampai **Play**. Catat langkah yang membingungkan atau
  nama tombol yang berbeda dengan yang tertulis.
- Temuan: tombol **Copy Debug Info** ada di panel **About**, dan panel About tersembunyi selama *Show legacy panels*
  (di *Edit > Preferences > Add-ons > Animate*) mati, yaitu keadaan bawaan. Jadi tanpa menyalakan itu, tombol laporan
  tidak terlihat. PANDUAN sudah menjelaskan caranya. Usulan: About tetap tampil (atau Copy Debug Info pindah ke panel
  Activity). Perlu keputusanmu; kodenya di luar lane ini.

## 6. Masalah terbuka

- Fast tier penuh belum dijalankan di lane ini (batas 10 menit per perintah). Jalankan di gate merge.
- About tersembunyi secara bawaan (lihat bagian 5); dicek headless: `CSW_PT_Updater_UI_Layout.poll(context)` = False
  dengan add-on dipasang lewat `addon_utils.enable` dan `show_legacy_panels` = False.
- Trailer commit: dipakai `Assisted-by: Claude (Claude Code)` (sesi ini dijalankan Claude Code, bukan Gemini), seperti
  commit L-templates sebelumnya.
- Ruang ukuran CLAUDE.md tinggal 81 byte (dengan CRLF). Tambahan apa pun ke CLAUDE.md sebaiknya masuk GOTCHAS.md.

## 7. Cek lokal yang perlu

- Kyoushvi: ikuti PANDUAN dari scene kosong sampai MP4 di Blender berjendela (target E-04: pengguna baru sampai render
  hanya dengan PANDUAN). Tidak bisa dicek headless.
- Integrator, gate merge:
  ```powershell
  python -m unittest tests/kyoushvi/e_04_docs_test.py
  python tools/kyoushvi/run_all.py --tier fast --jobs 1
  ```

# L-next handoff: U-03 (kartu Next step, fps dulu)

Branch `ky/L-next` (worktree `E:\Keshii\Dev\wt\L-next`), dari `ky/L-ia2` (U-02, `ac2804f`). Spec:
`docs/kyoushvi/specs/U-03.md`. Belum di-merge.

## 1. Yang selesai dan yang sebagian

Selesai:
- `c65cdf1` docs(spec): mini-spec U-03.
- `5a43616` test(u-03): `tests/kyoushvi/u_03_next_step_blender.py` (merah sebelum kartu: N0 FAIL).
- `717892b` feat(ui): `setup_wizard/kyoushvi/next_step.py` (baru) + `animate_ui.py` (import, 1 panggilan
  `next_step.draw_card` di `KYOUSHVI_PT_Animate.draw` setelah pemilih karakter, `next_step.register()` /
  `unregister()` di register/unregister).
- Kartu: 9 cek langsung berurutan (Character, FPS, Song, Range, Motion, Lipsync, In frame, Saved, Video); hanya
  langkah pertama yang belum beres yang digambar, dengan satu tombol yang memakai operator yang sudah ada
  (`kyoushvi.setup_character`, `kyoushvi.next_step_fps` -> `shorts_ready.set_frame_rate`, `kyoushvi.add_song`,
  `kyoushvi.fit_song`, `kyoushvi.make_bounce`, `kyoushvi.lipsync`, `kyoushvi.make_shot_ready`, `wm.save_mainfile`,
  `render.render` animation). Semua beres: kartu tidak menggambar apa pun.
- Pertanyaan fps setelah setup: langkah FPS kartu muncul tepat setelah setup selesai (karakter ada, fps belum dipilih):
  `24 | 30 | 60`, 30 menyala (D-6). Sekali per scene (`scene["ky_fps_chosen"]`); karakter yang sudah punya
  Dance/Walk/VMD/Lipsync dianggap sudah memilih fps.
- Operator baru: `kyoushvi.next_step_fps` (UNDO), `kyoushvi.next_step_skip` (UNDO; hanya Lipsync bisa dilewati,
  tombol X).
- Cache: `next_step()` lewat `animate_ui._draw_memo`; kunci = epoch gambar X-03, epoch karakter, epoch render
  (handler `render_complete`/`render_cancel`), `_rig_signature`, matriks rig dan kamera, lens/shift, fps, rentang
  frame, jumlah strip, marker fps/skip, path output, ukuran render, `bpy.data.filepath`, `is_dirty`.

Sebagian / pilihan bawaan yang diambil (lihat bagian 6).

## 2. Metrik sebelum -> sesudah (target)

| Metrik | Target | Sebelum (`ac2804f`) | Sesudah (`717892b`) | Perintah |
|---|---|---|---|---|
| Klik scene kosong -> MP4 berdansa + lipsync lewat kartu | <= 12 (ROADMAP U-03, UX-06) | tidak ada kartu (PRODUCT-03: ±42 klik) | **12** (2+1+2+1+2+1+2+1; Range sudah pas setelah Add Song) | `u_03_next_step_blender.py` (N2) |
| Waktu perjalanan skrip | <= 5 menit (ROADMAP U-03) | - | 51-53 dtk (render 5 dtk MP4 10 %) | idem (N2) |
| Langkah yang sudah beres tampil | 0 | - | 0 di 8 keadaan, urutan = langkah pertama belum beres (cek independen dari tes) | idem (N3) |
| Tombol perbaikan = 1 operator, 1 langkah undo | semua | - | semua (Setup memasang undo sendiri; Save/Render tidak mengubah data) | idem (N6) |
| Biaya gambar kartu (hangat) | <= 3 ms (X-03) | - | 0,057-0,059 ms median; pertama 0,18 ms | idem (N7) |
| fps ditanya setelah setup, 30 bawaan | 24/30/60, 30 menyala | fps hanya di Shot > More | ya; pilih 60 menjaga scene sepanjang lagu | idem (N5, N8) |
| Tes u_03 | hijau | N0 FAIL | 20/20 PASS | idem |

## 3. Tes yang dijalankan dan hasilnya

- `u_03_next_step_blender.py`: 20/20 PASS (sebelum: 1 FAIL, N0).
- Tes UI lama (run_all `--only` u_0*, x_03*, f1_4_animate_ui*, r2_ux*, s1_95*): 10/10 PASS, tanpa cek yang
  diubah (f1_4 28, r2_ux 162, s1_95_guards 93, u_01 36, u_02 23, x_03_drawcost 11, x_03_sidebar_cache 19).
- **Tidak ada cek tes lama yang diubah** (sebelum/sesudah/alasan: tidak ada).
- Ruff: bersih.
- Fast tier penuh (`run_all.py --tier fast --skip-harness --jobs 1`): GREEN, 145/145 (lihat "Fast tier").

## 4. Wiring UI (untuk integrator)

- `animate_ui.py` sudah memanggil kartu dan `next_step.register()`; bila integrator lebih suka daftar part di
  `setup_wizard/kyoushvi/__init__.py`, tambahkan `next_step` ke daftar part dan hapus dua baris
  `next_step.register()` / `next_step.unregister()` di `animate_ui.py` (keduanya aman dipanggil dua kali).
- Baris STATUS.md: `| U-03 | Kartu Next step (langkah berikutnya) + fps ditanya setelah setup | built | u_03_next_step_blender 20/20; 12 klik scene kosong -> MP4 dansa + lipsync; 0,06 ms gambar |`
- Catatan tes CLAUDE.md/AGENTS.md: `- U-03 (kartu Next step): tests\kyoushvi\u_03_next_step_blender.py (±1 menit, merender 5 dtk MP4 10 %): perjalanan skrip dari scene kosong lewat kartu (<= 12 klik, tidak pernah langkah yang beres, 1 operator UNDO per tombol, <= 3 ms). Logika di kyoushvi/next_step.py (STEPS berurutan, memo lewat animate_ui._draw_memo: data yang mengubah kartu tanpa depsgraph update masuk next_step._key).`
- UNTUK-KYOUSHVI.md: baris di bagian 5.
- Tidak ada file di luar lane yang disentuh.

## 5. Catatan untuk Kyoushvi

1. Restart Blender, File > New. Di atas sidebar Animate muncul kotak kecil "Next: set up a character". Klik
   `Set Up Character...`, pilih folder karakter.
2. Setelah setup selesai, kotak itu bertanya fps: `24 | 30 | 60` (30 menyala). Klik satu. Tidak ditanya lagi.
3. Ikuti kotak itu terus: `Add Song...`, `Make Dance`, `Lipsync from Vocal...` (tombol X bila short tanpa nyanyi),
   `Make Shot Ready`, `Save`, `Render Video`. Hitung kliknya (target 12 atau kurang, 5 menit atau kurang).
4. Kotak tidak pernah menyuruh langkah yang sudah beres; setelah video dirender kotak hilang. Mengubah sesuatu lalu
   menyimpan: kotak meminta render lagi.

## 6. Masalah terbuka (pilihan bawaan yang diambil, mohon dicek Kyoushvi)

1. "Range fits the song" = rentang scene ada **di dalam** lagu (boleh potong 15 dtk dari lagu 3 menit), bukan harus
   sama persis. Fit to Song muncul hanya bila video lewat ke luar lagu.
2. Pertanyaan fps = langkah pertama kartu sesudah setup (bukan popup modal): popup dari timer setelah job setup
   tidak bisa diuji headless dan bisa memotong pekerjaan lain.
3. Lipsync bisa dilewati (X) untuk short dansa saja; langkah lain tidak bisa dilewati.
4. "Karakter di dalam frame" dicek dengan kotak batas mesh pada frame sekarang saja (murah); gerakan keluar frame di
   frame lain tidak terlihat sampai kamera/karakter berubah.
5. Saat setup masih berjalan, kotak tetap menampilkan "set up a character".

## 7. Cek lokal yang perlu

- Hitung klik nyata di Blender berjendela (Kyoushvi): scene kosong -> MP4, target <= 12 klik dan <= 5 menit.
- Lebar sidebar 280 px: teks kartu tidak terpotong (U-02 U02-11 headless sudah hijau dengan kartu).
- Fast tier dengan harness (gate merge): `python tools\kyoushvi\run_all.py --tier fast --jobs 1`.
- Windowed: `python tools\kyoushvi\windowed\runner.py --cases WUTHERING_WAVES --skip-fps --out <folder temp>`.

## Fast tier

`run_all.py --tier fast --skip-harness --jobs 1` at `717892b` (code identical to the head; later commits are docs):
GREEN in 2508 s, 145 passed, 0 failed, 0 timed out, 10 skipped (harness). Expected red 39 checks in the same 5 known
findings as L-ia2 (ENG-01 x20, MOTION-04 x6, PERF-12 x1, RELIABILITY-08 x9, SECONDARY-04 x3), none from this lane.
Ruff clean. p0_journey 19 checks PASS, p0_invariants 1126 checks PASS.

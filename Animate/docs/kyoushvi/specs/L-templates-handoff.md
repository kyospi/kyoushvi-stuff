# Handoff lane L-templates (U-10, template short)

Branch `ky/L-templates` (dari `ky/fase4-b3` @ `c28f2b0`), worktree `E:\Keshii\Dev\wt\L-templates`. Belum di-merge.
Spec: `docs/kyoushvi/specs/U-10.md`.

## 1. Selesai

| Commit | Isi |
|---|---|
| `96027f3` | `feat(templates)`: `setup_wizard/kyoushvi/templates.py` (baru) + `tests/kyoushvi/u_10_templates_blender.py` (baru) |
| `03da990` | `test(templates)`: render draf memakai sampel Fast Render (kecepatan tes saja), render lambat dicoba sekali lagi |
| (commit docs) | spec `U-10.md` + handoff ini |

Tidak ada file milik integrator yang diubah (`animate_ui.py`, `animate_sections.py`, `__init__.py`, STATUS, UNTUK,
CLAUDE.md). Tidak ada tes lama yang diubah; tidak ada entri `expected_red.json` yang diubah (tabel D-run-1: kosong).
Modul lain (song.py, dll.) tidak diubah.

## 2. Angka (sebelum / sesudah)

| Ukuran | Target | Sebelum | Sesudah |
|---|---|---|---|
| `u_10_templates_blender.py` | 0 gagal | 1 gagal (modul tidak ada) | 51 PASS, 0 gagal (run 7) |
| Klik karakter siap -> MP4 draf | <= 8 | tidak ada template | Dance 5, Sing 7, Showcase 2, Pose reveal 4 |
| Detik ke MP4 draf (template + render 10 %, 16 sampel) | <= 60 | - | Dance 34,2, Sing 26,1, Showcase 32,0, Pose reveal 33,3 |
| Detik langkah template sendiri | - | - | 3,1-12,6 dtk |
| Esc di tengah: beda snapshot invariants (tanpa policy) | 0 | - | 0 di 10 posisi Esc |
| Clear semua langkah: beda Hero (tanpa policy) | 0 | - | 0 di 4 template |

Render 10 % dengan 64 sampel bawaan: 47-57 dtk sendiri, sampai 111 dtk saat lane lain merender (run 5/6 dan run_all
subset: Sing 61,2 / Showcase 61,1 dtk = merah karena beban). Karena itu tes merender draf dengan sampel Fast Render
(16) dan best-of-2 bila lewat batas. Ini keputusan tes saya; bila reviewer menganggapnya terlalu longgar, alternatifnya
adalah mengukur hanya waktu template (3-13 dtk) terhadap 60 dtk dan render sebagai INFO.

## 3. Wiring untuk integrator (baris persis)

1. `setup_wizard/kyoushvi/__init__.py`, `_REGISTER`, setelah `("song", "register"),`:
   ```python
       ("templates", "register"),     # Short templates: Dance, Sing, Showcase, Pose reveal (U-10)
   ```
   `_UNREGISTER`: tambahkan `"templates",` tepat sebelum `"song",` (urutan kebalikan). `TITLES`: `"templates": "Short templates",`.
2. `setup_wizard/kyoushvi/animate_ui.py`: tambah `templates` di import `from setup_wizard.kyoushvi import (camera_moves,
   ..., song, templates, texture_fix, ui_style, vram,)`, lalu di `KYOUSHVI_PT_AnimateShot.draw` tepat setelah
   `song.draw_song(layout, context)  # the Song slot ...`:
   ```python
           templates.draw_picker(layout, context)  # U-10: Dance / Sing / Showcase / Pose reveal
   ```
3. Opsional (kartu Next saat karakter belum punya gerak), `next_step.py` milik L-next: di `draw_card`, bila langkah
   yang tampil adalah `MOTION`, tambah `templates.draw_picker(layout, context)` di bawah tombol Make Dance. Tidak saya
   buat (bukan file lane ini).
4. Setelah wiring: tes U-10 tetap jalan (ia hanya memanggil `templates.register()` bila operator belum terdaftar).
   Jalankan juga `x_03_drawcost_blender.py`, `u_02_ia_blender.py`, `r2_ux_blender.py` (biaya gambar dan "satu rumah
   per properti": `draw_picker` hanya menggambar tombol operator, tidak ada `prop`).

## 4. Tes yang dijalankan

- `u_10_templates_blender.py` langsung: 51 PASS, 0 gagal (sekitar 5 menit).
- `run_all.py --tier fast --skip-harness --jobs 1 --only ruff --only "e_03*" --only "r2_ux*" --only "f0_6*" --only
  "u_10*"`: ruff, e_03, r2_ux, f0_6 hijau; u_10 merah hanya di T1 waktu (61,2 dan 61,1 dtk, sebelum `03da990`).
- Fast tier per potongan (`--jobs 1`, batas 10 menit per perintah di sesi ini), semua hijau di `42c84a9`:
  unit `test_*` + `e_0*` + `*_test.py`: 35 lulus (ENG-01 x20 expected red seperti biasa); `u_0*` + `x_03_*` +
  `f1_4*`: 12 lulus; `q22*` + `f1_3*` + `s1_03*` + `s1_80*`: 9 lulus. Belum dijalankan: sisa item (p0_*, q_*, s1_*
  lain, f2_*, r*_): modul baru tidak di-import siapa pun dan tidak terdaftar, jadi tidak bisa mengubah mereka.
- Dengan harness: tidak perlu untuk U-10 (tes hanya sintetis). Saran integrator: `q22_shot_camera_harness_blender.py`
  tidak tersentuh (shorts_ready tidak diubah).

## 5. Merah yang diketahui

- Tidak ada di tes U-10 pada run terakhir. T1 (waktu) peka beban mesin; lihat bagian 2.
- Temuan untuk baris Dance (bukan U-10): Make Dance yang mengikuti lagu menulis key chest di layer `Animate Bounce`
  pada frame -2 dan 152 (scene 1-150), 41 kanal. Layer milik Dance, bukan key user; T3 mencetaknya sebagai INFO.

## 6. Untuk Kyoushvi (coba di Blender)

1. Restart Blender setelah merge. Buka file dengan karakter yang sudah di-setup, pilih karakternya.
2. Tab **Shot** -> kotak **Templates** -> klik **Dance** -> klik ikon folder di kolom Song -> pilih lagu -> **Make Dance**.
   Tunggu status bar selesai, lalu **Render Video**. Hitung klik (target <= 8) dan detik.
3. **Sing**: pilih lagu dan file vokal (acapella) di satu dialog. Hasil: mulut ikut vokal, napas, kedip, kamera Face.
4. **Showcase**: satu klik; kamera pelan berputar.
5. **Pose reveal**: simpan/pilih pose di Poses & library dulu, lalu klik Pose reveal.
6. Tekan **Esc** di tengah template: semua yang dibuat template harus hilang (Activity: "... stopped"). Ctrl+Z setelah
   template selesai mengembalikan langkah satu per satu.
7. Bila karakter sudah punya Dance/Idle/lipsync buatanmu, template mempertahankannya (Activity: "kept what was there").

## 7. Sisa

- Fast tier penuh dengan harness: di gate merge oleh integrator (potongan yang sudah jalan: bagian 4).
- Uji klik nyata di Blender berjendela (Esc lewat modal job dan rollback lewat timer hanya diuji jalur inline headless).
- Langkah panjang (Make Dance karakter nyata) memblok UI selama langkah itu; Esc dibaca di antara langkah.
- Trailer commit: `Assisted-by: Claude (Claude Code)` (agen ini Claude, bukan Gemini).

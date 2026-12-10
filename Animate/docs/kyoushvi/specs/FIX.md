# FIX — perbaikan temuan review Fase 0/1 (20 Nov 2026)

Sumber: laporan reviewer setelah merge semua lane Fase 1 (25 temuan). Setiap temuan dicek ulang dulu; yang nyata diperbaiki dengan tes, yang tidak dikerjakan dicatat alasannya di bagian akhir.

## Alur yang dijaga (sisi user)

1. **Magic lalu motion lalu Undo Magic.** Make Magic (overlap, easing, rambut) → Make Walk → Undo Magic → Clear Walk: animasi lengan, kepala, rambut dan baju kembali persis seperti sebelum Magic. Undo Magic tidak lagi menulis "back as it was before Magic" bila ada key yang tidak bisa dikembalikan; baris Activity menyebut jumlahnya.
2. **Blend tetap benar.** Rig REPLACE → Magic (breathing) → Make Idle → Undo Magic: action tetap COMBINE selama lapisan Idle ada; Clear Idle mengembalikan REPLACE.
3. **Update lalu Clear.** Make Spring → Update Spring → Clear Hair & cloth: tidak ada F-curve kosong yang tertinggal.
4. **Bake lanjutan bisa dihentikan.** Setelah Make/Clear Walk, Dance, Idle, Ragdoll, dada lalu rambut di-bake ulang dalam satu job (`<Motion>: hair & cloth`) yang melangkah per frame dengan karakter lain disembunyikan. Esc: kunci rambut tetap, Hair & cloth menawarkan Update Spring. Activity menyebut bahwa job itu langkah undo sendiri (Ctrl+Z pertama = rambut, kedua = motion).
5. **Copy Motion dengan rambut.** Re-bake rambut, baju dan dada di dalam job Copy Motion/Apply kini satu frame per langkah (Esc dan redraw tetap jalan).
6. **Frame rate.** Walk/Dance/Idle/Ragdoll/Lipsync mencatat fps saat dibuat. Ganti fps di Shot options → header menyala Update dan Activity menyebut hasil mana yang kini berjalan dengan kecepatan lain. Hasil lama tanpa catatan fps tidak menyala.
7. **File lama.** Walk/Idle yang dicatat sebelum S1-30 (cycle/breath dalam frame) dikonversi ke detik saat file dibuka, jadi tidak ada Update merah palsu. Baris upgrade tidak mengulang kalimat yang sama.
8. **Popup Undo Magic** menyebut apa yang dikeluarkan (bagian, jumlah keyframe, frame) dan bahwa pekerjaan setelah Magic tetap ada. Jumlah nol tidak ditulis ("0 spring keyframes"); slider tanpa key: "and their values".
9. **Undo History** memakai nama yang sama dengan popup: Make Walk, Clear Walk, Clear Idle, Clear Ragdoll.

## Kriteria terukur

| # | Kriteria | Hasil |
|---|---|---|
| K1 | P2: kurva rantai lengan/kepala setelah Magic → Walk → Undo → Clear Walk sama persis (hash `keyops.curve_fingerprint`) dengan sebelum Magic | 0 kurva beda (sebelumnya 20) |
| K2 | P4: kurva rambut/baju setelah Spring → Magic → Walk → Undo → Clear Walk → Clear Hair & cloth sama dengan sebelum Spring; `magic.hair` tidak ada di ledger | 0 beda (sebelumnya 27), ledger bersih |
| K3 | P5: jumlah kurva rambut/baju setelah Make → Update → Clear Spring = sebelum Make | 0 (sebelumnya 28 kurva kosong) |
| K4 | Biaya menimpa 900 key fitur lain per kurva (4 lintasan, MemoryCurve) | 0,027 dtk/kurva; 3600 frame 0,115 dtk (linear; sebelumnya kuadratik, 17,6 dtk untuk 12 × 900) |
| K5 | Ledger: bentuk baru minimal 2x lebih kecil dari bentuk lama, dan terbaca ulang identik | lulus (`fix_keyops_test.py` C) |
| K6 | Langkah terpanjang fase rambut/dada di job Copy Motion 360 frame | 0,213 dtk (sebelumnya seluruh re-bake dalam satu langkah) |
| K7 | Esc di job Hair & cloth → `results.changed(SPRING)` True, kunci rambut tidak berubah | lulus |
| K8 | Karakter lain tersembunyi selama frame dada dan ragdoll di-step | ≤ 3 frame terlihat (frame akhir yang dikembalikan), sebelumnya semua |
| K9 | Walk 30 fps → set 60 fps: `changed(WALK)` True; kembali 30: False | lulus |
| K10 | Record lama cycle 20 frame / breath 60 frame → setelah buka file `changed` False, record 0,6667 / 2,0 dtk | lulus |

## Tes

- `python -m unittest tests/kyoushvi/fix_keyops_test.py` (biaya linear, `mend_buried`, ledger ringkas) dan kasus baru di `tests/kyoushvi/s1_02_keyops_test.py` (Update di atas key sendiri lalu Clear menghapus kurva).
- `tests/kyoushvi/fix_magic_ledger_blender.py` (P1, P2, P2e, P4, P5; 8 dari 12 cek gagal di `b01c1c0`).
- `tests/kyoushvi/fix_jobs_blender.py` (J1–J5; gagal di `b01c1c0`).
- `tests/kyoushvi/s1_95_guards_blender.py` B4: key yang dibuat setelah Magic tetap ada setelah Undo Magic, dan popup mengatakannya.

## Cara kerja (ringkas)

- `keyops._Owner` mencatat perubahan per frame (`add_frame`/`drop_frame`) dan membangun ulang FrameSet sekali per lintasan. `FrameSet.union` menyambung run yang bersebelahan. `MemoryCurve.match` memakai set.
- Pass yang mengosongkan record pembuat kurva menyerahkan flag `created` ke penulis berikutnya (juga lintas pass `Writer(replace=True)`).
- `keyops.mend_buried()` mengubah atau memindah key user yang tersimpan di bawah lapisan fitur lain; Undo Magic memakainya untuk key overlap/easing yang disisihkan Walk/Ragdoll/Copy Motion.
- Ledger schema 2: key yang tertutup disimpan sebagai kolom terpaket (base64), dibaca saat pertama dipakai; teks ledger yang sudah diparse di-cache per action (dicek panjang + hash). Schema 1 tetap terbaca; versi Animate lama menolak schema 2 dengan pesan, tidak salah baca.
- `Ledger.forget` (Forget Magic) menjadikan key fitur yang terlupakan di bawah fitur lain sebagai key user.

## Belum dikerjakan (partial) dan alasannya

- **Magic sebagai job** (LOW): Magic masih execute yang memblokir (17 dtk pada hero sintetis 900 frame). Bagian spring Magic kini tidak lagi kena biaya kuadratik, tapi pemecahan ke `jobs.Job` (hair lewat `spring_steps`, tulis di commit) belum dibuat.
- **Make Ragdoll sebagai job** (MEDIUM, bagian kedua): frame kini di-step lewat `bake.stepping` (karakter lain tersembunyi), tetapi masih satu execute.
- **Ragdoll Length dan Library Ease dalam detik** (LOW, D-6): masih frame. Butuh ganti tipe properti + migrasi per rig; ditunda.
- **Wall-clock S1-50 MOTION-15** (MEDIUM): lihat STATUS (didaftarkan sebagai expected red dengan angka terukur, bukan diubah ambangnya diam-diam).

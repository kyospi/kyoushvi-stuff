# Handoff lane L-review-rest (27 Nov 2026)

Sisa review gabungan 26 Nov 2026 (`L-fix-review-handoff.md` bagian "Belum selesai" dan "Antrean LOW").
Branch `ky/L-review-rest` (worktree `E:/Keshii/Dev/wt/L-review-rest`), mulai dari `kyoushvi/main` 5e088bf.
Tidak di-push. Kyoushvi tidur: semua pilihan diambil sendiri, asumsinya di bagian 6.

## 1. Selesai

| Commit | Isi | Bukti (sebelum -> sesudah) |
|---|---|---|
| merge `0000fc9` | wip q_01 dari `ky/fix-review-26nov`: cek double support karakter asli tidak lagi dilewati diam-diam (penjaga `"heel" in sole_points`, daftar kosong = FAIL, Changli mencetak `SKIP`) | diverifikasi fixer 26 Nov: 144/0 dengan harness; di lane ini lihat bagian 3 |
| `bb4687d` fix(run_all) | `run_all.py` menghitung baris `SKIP` tes Blender: per item `skip_lines {count, lines}`, `totals.skip_lines`, baris penutup `run_all: SKIP lines (parts not checked, not red): ...`, 5 baris pertama di bawah item. Tidak pernah merah sendiri; FAIL atau crash di sampingnya tetap merah; tes yang hanya mencetak SKIP = `skipped` (seperti unittest yang semua tesnya skip) | `p0_03_run_all_test` 9/11 -> 11/11 (tes baru: hitungan, alasan, hanya-SKIP, FAIL+SKIP, crash+SKIP, 40 baris disimpan 25) |
| `e4d7b0c` fix(texture_fix) | Repair Look dan Borrow Texture mencari di folder sumber karakter yang dipilih. Setiap setup menulis di rig baru `ky_source_path` (folder; untuk zip/7z = arsipnya, karena folder ekstrak dihapus) lewat `hooks.after_append`; `launch_job` kini menyimpan `archive_path` dan `selected_model_file` di job aktif (2 baris di `isolation_service.py`). Rig lama tanpa catatan: pilihan terakhir (`scene.ky_character_path`) hanya dipakai bila rig itu satu-satunya karakter di scene, atau file teksturnya sendiri ada di folder pilihan itu / outfit saudaranya; selain itu tidak ada folder yang dicari (stand-in, tidak pernah tekstur karakter lain) | `q_20_source_folder_blender` (baru) 4 lulus / 7 gagal + crash -> 15/15: sebelum, Alpha yang dipilih mendapat file umpan bernama sama dari folder Bravo (setup terakhir) dan Borrow menawarkan file Bravo |
| `9f557d9` LOW 1, 2 | Back to IK: bila kaki/lengan masih FK di frame berikut dan switch atau kontrol FK-nya punya key sesudah frame ini (gerak FK berlanjut), switch di-key kembali ke FK di frame+1 dan laporan menyebut "IK on this frame only: the FK motion after it stays FK from frame N". Tooltip hanya mengklaim yang benar | `q_05_retarget` (R5_SKIP_HARNESS=1) cek baru: frame 45 berubah 0,000 deg (sebelum: lihat bagian 3), switch f40 = 0, f41 = 1 |
| `9f557d9` LOW 4 | Pilihan game yang tersimpan di .blend divalidasi terhadap daftar Game (`game_detect.clean_picks` / `known_games`); pilihan game yang tidak ada dibuang, picker bertanya lagi | `q_26_launch` cek 9: sebelum `RuntimeError` dari `hooks.before_launch` (`scene.game_type_dropdown = gate["game"]`), sesudah PASS; `test_f1_4_game_detect` +1 tes |
| `9f557d9` LOW 6 | Look at: rig tanpa pilihan sendiri tidak lagi membaca `scene.ky_eyes_target` lama (hanya rig linked yang tidak bisa memegang pilihan). Langkah migrasi `eyes target` mengosongkan pilihan scene setelah dibagikan (kecuali rig linked masih membutuhkannya), jadi Look at yang dikosongkan user tidak kembali saat file dibuka lagi | `q16_face_semantic` 161/163 -> 163/163 (2 cek baru) |
| `9f557d9` LOW 8 | Alasan expected red MOTION-04 "both feet down 8-12 %": desain Q-01 = dua periode 9,4-9,9 % per siklus (sekitar 20 % per siklus), q_01 mengecek per periode | teks saja; `p0_09_expected_red_test` 7/7 |
| `9f557d9` LOW 12 | Tombol X kotak game (`kyoushvi.pick_game`) dan kotak outfit (`kyoushvi.choose_outfit`) punya tooltip sendiri lewat `description()`: "Stop waiting ..."; Set Up Anyway dan outfit lain juga | `q_26_launch` cek 10: 3 cek gagal -> lulus |
| `9f557d9` LOW 13 | Petunjuk game tidak dikenal: "Game not recognised from the file names: Set Up Character asks which game it is" (bukan "choose it in Game above") | `q_26_launch` cek 10 |
| `884450e` LOW 14 | Dokumen menyebut tombol "Set Up This Outfit Anyway" yang tidak ada: kini **Set Up Anyway** (kotak) / pilihan *Set up <outfit> anyway* + **Set Up** (jendela) di `UNTUK-KYOUSHVI.md`, `specs/Q-20.md`, `specs/L-setup-handoff.md` | dokumen |
| `b877f6b` LOW 13 | Petunjuk game tidak dikenal tetap memuat kata "choose" (cek `f1_4` K2) dan menunjuk ke picker | `f1_4_animate_ui` K2 hijau lagi |
| `3e475d9` LOW 3 | Napas Magic yatim (lapisan napas milik Magic yang entri-nya hilang dari record Magic) tidak lagi dihapus langsung oleh `anti_stiff.breathing_steps`: job Magic meneruskan `_Retired` (`_apply_held` -> `_breathing_steps` -> `breathing_steps(retire=...)`), track hanya di-mute sampai langkah terakhir, jadi Esc mengembalikannya. Transaction Magic sudah mengembalikan key/record (jalur `_breathing_remove` yang sama dipakai Update biasa) | `q_04_job` J11 baru: sebelum 17/18 (track `Animate Magic` hilang setelah Esc, `rig settings` dan `control keys` berbeda), sesudah 18/18 |
| `31ef420`, `6f843c3` LOW 5 | Compositor viewport yang disimpan Fast preview kembali ke 3D view asalnya, bukan ke view yang sekarang ada di tempatnya. 3D view tidak bisa memegang custom property (`View3DShading`: "id properties not supported", diukur), jadi record di screen tetap per tempat (`area/space`), ditambah `"at"`: pointer view di tempat itu saat Fast preview menyimpannya. Selama Blender berjalan nilai dicocokkan lewat pointer (`look.match_saved`); file yang baru dibuka membuang `"at"` (`look.forget_view_pointers` di `load_post`), karena tempatnya persis seperti saat disimpan. View yang sudah tidak ada membawa nilainya pergi (record ditulis ulang dari view yang ada) | `q24_look` P1 (area 3D view diganti Image Editor selama Fast preview, lalu Full look): sebelum `DISABLED`, sesudah `ALWAYS`; P2 (pencocokan setelah swap/join, dan file baru dibuka): sebelum fungsi belum ada. 50/52 -> 52/52 |
| `4d23de5` LOW 11 | Kepadatan key harness kini Changli -> Yvonne, Elyms, dan Nanally (bila ada), bukan Yvonne saja (`q05_retarget.scenario_keys`), plus cek bahwa minimal Yvonne dan Elyms terukur | lihat bagian 3 (angka harness) |
| `4d23de5` LOW 7 | Jalur default Copy Motion 3600 frame (IK, key dijarangkan) dapat penjaga regresi sendiri: `< 4 x 30 = 120 s` (bukan expected red); komentar yang menyebut s1_50 sebagai penjaga jalur ini diperbaiki (s1_50 hanya menjaga salinan FK setiap frame) | lihat bagian 3 (angka harness) |

## 2. Belum dikerjakan (antrean LOW tersisa)
- LOW 9 `s1_20` C3 waktu dinding (milik L-spring2, PERF-11).
- LOW 10 `s1_50` cek 30 dtk tier full tanpa `expected_red.Gate`: tidak bisa dijadikan expected red, karena angkanya
  lewat dan gagal bergantian (26 dtk di lane, 34-40 dtk saat review); XPASS juga merah di Gate. Perlu keputusan
  ukur tier full di laptop yang sepi (atau memindah batasnya ke penjaga regresi seperti LOW 7). Tidak disentuh.
- LOW 15 `STATUS.md:145` dan tanggal header: agen docs.
- Changli tetap `SKIP` di cek double support q_01 (sol tanpa titik heel). Alternatif ukur heel WuWa (head `DEF-foot`
  diproyeksikan ke lantai / vertex heel terendah) belum dicoba.
- Sisa risiko LOW 5: pointer view yang sudah dibebaskan (area di-join) bisa dipakai lagi oleh view baru yang dibuat
  sebelum sync berikutnya (join lalu split selama Fast preview); view baru itu bisa mendapat nilai view yang hilang.
  Sync hanya jalan saat switch / buka file, jadi urutan itu harus terjadi di antara dua switch. Belum diukur di
  Blender berjendela (`q24_viewport_windowed.py` tidak diubah; split/join/swap tidak bisa dijalankan di background:
  `area_join` dan `area_swap` CANCELLED, split memberi area ukuran 0).

## 3. Tes (angka nyata, `--jobs 1`, satu Blender sekaligus)
Sebelum = cek baru dijalankan pada kode add-on sebelum perbaikan (tes dari HEAD), sesudah = HEAD lane.

| Tes | Sebelum | Sesudah |
|---|---|---|
| `p0_03_run_all_test.py` (unittest) | 9/11 (KeyError `skip_lines`; tes hanya-SKIP = fail) | 11/11 |
| `q_20_source_folder_blender.py` (baru) | 4 lulus, 7 gagal, lalu crash (rig tanpa catatan); C2: Alpha mendapat `Bravo/T_player_020_alpha_hair_d.png` | 15/15 |
| `q_26_launch_blender.py` | 21/26 (pilihan game `NOT_A_GAME` -> `RuntimeError` di `hooks.before_launch`; 2 tooltip X; Set Up Anyway; petunjuk "Game above") | 26/26 |
| `q16_face_semantic_blender.py` (R16_SKIP_HARNESS=1) | 161/163 (Look at yang dikosongkan kembali ke `LookA`, migrasi mengulang 1 rig) | 163/163, 1 SKIP |
| `q_05_retarget_blender.py` (R5_SKIP_HARNESS=1) | 27/28 (frame 45 berubah 18,371 deg, switch f41 = 0) | 28/28 (0,000 deg, f41 = 1), 1 SKIP |
| `test_f1_4_game_detect.py` (unittest) | 5/6 (`clean_picks` belum ada) | 6/6 |
| `q_01_walk_key_poses_blender.py` dengan harness (Changli, Yvonne read-only, 365 s) | 144 cek, SKIP tidak terlihat di ringkasan | 144 cek, `2 SKIP lines` (Changli 60 dan 24 fps, sole points `['ball']`), GREEN |
| `q_04_job_blender.py` (LOW 3, `Q_04_ROOT` = arsip `b877f6b`) | 17/18: J11 track `Animate Magic` hilang setelah Esc (`rig settings` nla `Animate Magic` -> `<none>`, `control keys` berbeda) | 18/18 |
| `q24_look_blender.py` (LOW 5, tes baru disalin ke arsip `b877f6b`) | 50/52: P1 view kembali `DISABLED` (bukan `ALWAYS`), P2 `match_saved` belum ada | 52/52 |
| `q_05_retarget_blender.py` dengan harness (LOW 7, 11) | kepadatan key hanya Yvonne (0,0864 key/frame); jalur default 3600 frame tanpa penjaga (hanya expected red 30 s) | 44 cek, 1 expected red (MOTION-15 74,97 s): Yvonne 0,0864 / Elyms 0,0868 / Nanally 0,0849 key/frame, deviasi 0,28-0,29 deg dan 0,46-0,49 mm; penjaga `< 120 s` PASS (74,97 s) |
| `r2_ux_blender.py` | C2 merah setelah LOW 13 (mengharapkan "above" dari petunjuk lama) | 162/162 (C2 kini menuntut petunjuk ke picker, tanpa "above"/"below") |

Tes lain yang disentuh jalurnya (setup, Repair Look, Fix Textures), `run_all --only`, synthetic: `q_20_look` 29,
`s1_10_scene_guard` 63, `s1_11_setup_job` 27, `s1_12_shader_look` 19, `f0_2_setup_report` 19, `f0_2_direct_report`
12, `q22_place_beside_setup` 11, `r1_revision` 77, `p0_journey` 19, `q_26_launch` 21 (sebelum cek 9/10), unittest
`q_20_look_test` 7, `q_26_launch_test` 11, `s1_11_setup_report_test` 18, `p0_09_expected_red_test` 7,
`q16_face_semantic_test` 13: semua PASS.

## 4. Gerbang
Fast tier dengan harness + lint, `--jobs 1`, setelah merge `kyoushvi/main` a439427 (L-alpha) ke lane (`e93ea75`).
Dibagi dua supaya GPU lock tidak dipegang lebih dari 45 menit: A = semua item tanpa render, B = 10 item yang
merender, di bawah `E:/Keshii/Dev/wt/.gpu.lock` (05:53-05:56, dilepas).
- A (`e93ea75`, 04:46-05:51, 3890 s): **RED 106 lulus, 3 gagal, 18 skip** (skip = harness-required / full tier).
  Expected red 60 cek di 9 temuan (ENG-01 20, MOTION-04 6, MOTION-15 1, PERF-01 1, PERF-12 2, RELIABILITY-08 24,
  SECONDARY-01 2, SECONDARY-04 3, SECONDARY-12 1). SKIP lines 3 (f0_1 1, q_01 Changli 2).
  1. `ruff` 2 temuan: `rig_settings.py:195` E501 dan `sway_spring.py:1160` S112. **Sama persis di main a439427**
     (dijalankan di checkout main dengan perintah yang sama); file lane bersih (E501 `look.py:706` diperbaiki di
     `6f843c3`).
  2. `r2_ux` C2: merah baru dari lane (LOW 13 mengganti petunjuk "choose it in Game above"). Tes diperbarui di
     `3e10648`; jalan ulang sendiri: **PASS 162 cek**.
  3. `s1_20` C3 (waktu dinding, LOW 9, milik L-spring2): 1,47 s vs 60 % dari 2,42 s. Jalan ulang sendiri: **PASS**
     (1,41 s vs 2,51 s), C1 tetap expected red PERF-01 (51,3 ms/frame).
- B (`3e10648`, 147 s): **GREEN 10/10** (`q23_line_weight` 19, `f1_2_performance_mode` 40, `f1_3_shorts_ready` 42,
  `f1_3_shot_extras` 22, `f3_4_reference` 25, `p0_journey` 19, `q_20_look` 35 dengan harness, `q_25_alpha` 30,
  `s1_80_song_sound` 48 + 1 expected red PRODUCT-04, `s1_90_fast_preview_leaks` 48).
- Kesimpulan aturan gerbang (PLAN-FASE2-FINISH 8): tidak ada merah baru dibanding main. `p0_12_status` merah di
  basis lane 5e088bf (B-31/B-32 belum di STATUS) dan hijau setelah merge main (10 tes).

## 5. Baris STATUS.md (disiapkan; integrator yang menulis)
- **Q-20** (kolom bukti, tambahkan): "27 Nov 2026 (L-review-rest): Repair Look dan Borrow Texture mencari di folder
  sumber karakter yang dipilih (`ky_source_path` di rig, ditulis saat setup; arsip = path zip), bukan folder setup
  terakhir; rig lama di scene berisi beberapa karakter memakai pilihan terakhir hanya bila teksturnya sendiri ada di
  sana. `q_20_source_folder` 15 cek (sebelum: Alpha mendapat file bernama sama dari folder Bravo)." Status tetap
  `built`.
- **Q-01** (kolom bukti, tambahkan): "27 Nov 2026 (L-review-rest): cek double support karakter asli tidak dilewati
  diam-diam; Changli (sol tanpa heel) mencetak SKIP dan `run_all` menghitungnya (`2 SKIP lines`), 144 cek dengan
  harness." Status tetap.
- **P0-03** (kolom bukti, tambahkan): "27 Nov 2026: `run_all` menghitung baris `SKIP` tes Blender (per tes, total,
  baris penutup; tidak pernah merah); tes yang hanya mencetak SKIP = skipped. `p0_03_run_all_test` 11 tes."
- **Q-26** (kolom bukti, tambahkan): "27 Nov 2026: pilihan game tersimpan yang tidak ada di daftar Game dibuang
  (picker bertanya lagi, tidak ada error); tombol X kotak game/outfit dan Set Up Anyway punya tooltip sendiri;
  petunjuk game tidak dikenal menunjuk ke picker. `q_26_launch` 26 cek." Status tetap.
- **Q-16** (kolom bukti, tambahkan): "27 Nov 2026: Look at yang dikosongkan tetap kosong, juga setelah file dibuka
  lagi (pilihan scene lama dikosongkan setelah migrasi). `q16` 163 cek." Status tetap.
- **Q-05** (kolom bukti, tambahkan): "27 Nov 2026: Back to IK menjaga gerak FK yang berlanjut sesudah frame (switch
  kembali FK di frame berikut, dilaporkan); kepadatan key harness juga di Elyms dan Nanally; jalur default 3600 frame
  punya penjaga regresi 120 s (MOTION-15 30 s tetap expected red)." Status tetap.
- **Q-04** (kolom bukti, tambahkan): "27 Nov 2026: Esc setelah Update Magic mengganti napas Magic yatim
  mengembalikan track-nya (`q_04_job` J11, 18 cek)." Status tetap.
- **Q-24** (kolom bukti, tambahkan): "27 Nov 2026: compositor viewport yang disimpan Fast preview kembali ke 3D view
  asalnya juga setelah area diganti editor / di-split / di-join / di-swap (`q24_look` P1-P2, 52 cek; split/join/swap
  sungguhan belum dicek berjendela)." Status tetap.
- Baris Riwayat: "27 Nov 2026: merge lane L-review-rest (sisa review gabungan 26 Nov: q_01 SKIP terhitung, folder
  sumber per rig untuk Repair Look, LOW 1/2/3/4/5/6/7/8/11/12/13/14). Wiring UI: tooltip baru tombol X dan Set Up
  Anyway, teks Activity Back to IK, petunjuk game; tidak ada tombol baru."

## 6. Asumsi
- Folder sumber disimpan di rig (Object ID property `ky_source_path`), bukan di scene: satu rig = satu karakter,
  ikut saat rig disalin/di-append. Untuk arsip yang disimpan adalah path zip/7z (seperti `ky_character_path`), karena
  folder ekstraknya sementara.
- Rig dari file lama di scene berisi beberapa karakter: lebih baik stand-in daripada tekstur karakter lain
  (data-safety), kecuali tekstur rig itu sendiri membuktikan folder pilihan terakhir adalah miliknya.
- Tes Blender yang hanya mencetak `SKIP` (tanpa PASS) kini `skipped`, bukan `fail` ("nothing was checked"). Exit
  code bukan 0 tetap merah.
- Back to IK: rig dengan switch/kontrol FK yang tidak di-key sesudah frame ini tetap IK dari frame ini ke depan
  (perilaku lama), karena pose sesudahnya tidak berubah; hanya gerak FK yang berlanjut yang dijaga.
- LOW 3: napas Magic yatim yang dicabut Update Magic diperlakukan sama seperti napas yang tercatat (di-retire, dihapus
  setelah langkah terakhir). Transaction Magic sudah mengembalikan record `ky_idle_layer` dan key pose-nya; hanya track NLA
  yang perlu `_Retired`.
- LOW 5: 3D view tidak bisa memegang ID property, jadi identitas view = pointer selama sesi, tempat (area/space) saat
  file baru dibuka. View baru dari split selama Fast preview tidak mendapat nilai view asalnya (seperti sebelumnya: ia
  dibuat sebagai salinan view yang sedang Disabled). Record lama tanpa `"at"` dibaca per tempat (perilaku lama).
- LOW 7: penjaga regresi 4 x 30 s, bukan 3 x 30 s seperti contoh review: 70,5 s terukur, beban laptop bersama
  menambah sekitar sepertiga (94 s) yang akan memerahkan 90 s tanpa regresi; langkah O(n^2) (dua kali lipat, 141 s)
  tetap melewati 120 s.
- LOW 10 tidak dikerjakan: cek 30 s s1_50 tidak bisa expected red (lulus dan gagal bergantian, XPASS merah).

## 7. Wiring UI (untuk integrator)
- Tidak ada tombol atau panel baru. Berubah: tooltip X di kotak game (`game_detect.draw_game_picker`) dan kotak
  outfit (`texture_fix.draw_preflight`, juga Set Up Anyway dan Set Up <outfit>), petunjuk game di bawah Set Up
  Character (`animate_ui._on_path_changed`), tooltip dan pesan Activity Back to IK (`pose_library`).
- LOW 3 dan LOW 5 tidak mengubah UI: Esc saat Make/Update Magic, dan switch Full look | Fast preview, berperilaku
  benar dalam kasus yang sebelumnya salah.

## 8. Gate merge integrator (27 Nov 2026)
- Merge `kyoushvi/main` `b855e1a` (L-dance Q-02, L-vmd Q-27) ke lane: `e34ff7a`, tanpa konflik. `pose_library.py`,
  `UNTUK-KYOUSHVI.md` dan `expected_red.json` digabung otomatis; `expected_red.json` = main (PRODUCT-04 dihapus) +
  alasan MOTION-04 baru dari lane, 21 entri, `p0_09_expected_red_test` OK.
- Dokumen: `d74e119` (baris STATUS.md dari bagian 5, baris CLAUDE.md, bagian Fase 2 di UNTUK-KYOUSHVI.md). Wiring UI:
  tidak ada yang kurang; tooltip dan teks baru sudah digambar lewat `setup_report_ui` dan section Motion.
- Gate di `d74e119` (07:22-08:25, fast tier dengan harness, `--jobs 1`, `--require-lint`): render 11/11 di bawah GPU
  lock (07:22-07:30, dilepas), lalu 111 item lain: 110 lulus, 1 merah (ruff, 2 temuan sama dengan main `b855e1a`).
  Total 121 dari 122 item lulus, 60 cek expected red dalam 9 temuan, 0 XPASS, 3 baris SKIP. `s1_02`, `s1_20` C3 dan
  `s1_60` lulus di gate, tidak ada yang dijalankan ulang. Tidak ada merah baru dibanding main.
- `kyoushvi/main` di-fast-forward ke `d74e119` dengan `git merge --ff-only ky/L-review-rest`; worktree dihapus dan
  branch `ky/L-review-rest` dihapus setelah merge. Log: `E:/Keshii/Dev/wt/_logs/L-review-rest-merge-gate/`.

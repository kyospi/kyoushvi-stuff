# PRD (draf v0.10.0) — Animate (oleh Kyoushvi)

Status: **draf**. v0.10.0 (27 Nov 2026, **Fase 2 di-merge**): semua lane Fase 2 dari `ROADMAP-10.md` sudah ada di `kyoushvi/main` dan belum dicoba Kyoushvi: walk dari key pose (Q-01), dance dengan lengan, aksen birama dan Blend (Q-02), Idle yang hidup dan Magic sebagai lapisan dengan progres dan Esc (Q-03, Q-04), Copy Motion antar ukuran badan dengan Limbs IK/FK dan Back to IK (Q-05), key jarang (Q-06), spring v2 dengan tabrakan dan lapisan sendiri, lebih cepat dan bisa bake ulang dari tengah (Q-10, Q-11, Q-12), dada yang tidak menarik kulit dengan Softness (Q-13), wajah semantik dan Make Eyes (Q-16), tangan rileks dan kepalan nyata (Q-17), pre-flight NTE, Repair Look dan Setup Report menurut dampak, pilihan game (Q-20, Q-21, Q-26), kamera Shot v2 dan garis outline sama tebal (Q-22, Q-23), viewport sama dengan render (Q-24), PNG Alpha bersih untuk After Effects (Q-25), dance VMD dan kamera VMD sebagai Beta (Q-27); juga kain karakter duduk PMX dan Collide with Objects (R8, laporan Kyoushvi). Dipotong Kyoushvi 26 Nov 2026 (baris `cut` di `STATUS.md`): timing lipsync Q-15 dan ground truth P0-11 ("untuk Lipsync (Q-15) tidak usah dilanjut, tinggalkan saja"), ragdoll realistis Q-07 beserta sisa ragdoll Fase 1, kecepatan Copy Motion MOTION-15, easing kontinu Q-08, petunjuk rantai Q-14 ("ya, pangkas ketiganya, ragdoll tidak usah dilanjut"), BVH/FBX ("vmd saja, bvh tidak perlu"). Status per fitur hanya di `STATUS.md`; posisi, daftar merge dan antrean di `E:\Keshii\Dev\HANDOFF.md`. v0.9.2 (21 Nov 2026): **rok/kain saat duduk** (laporan Kyoushvi, Elyms): spring L-spring (Q-10/11/12) di-merge, kapsul kaki tidak lagi membengkak karena kain (B-29), dan tombol **Skirt Follows Legs** membuat rok di dekat paha ikut paha di rig (`specs/R7-skirt-follow.md`, pilihan Kyoushvi). Status di `STATUS.md`. v0.9.1 (21 Nov 2026): **Dance diperbaiki dan dapat Side (X) / Up-down (Y)** (laporan dan permintaan Kyoushvi): kaki FK yang duduk tidak lagi berubah saat Make Dance (B-27: kaki tetap FK, lapisan memutar paha/betis/telapak tiap frame); dua slider yang bisa di-key menentukan kapan ada goyang kiri-kanan dan kapan hanya memantul atas-bawah (`specs/R6-dance-xy.md`). Status di `STATUS.md`. v0.9.0 (20 Nov 2026, **Fase 0 dan Fase 1 dibangun**): fondasi ukur (build id, satu perintah tes, harness invariant, metrik hasil, Copy Debug Info, journey test) dan stabilisasi (buku kunci `keyops` untuk semua fitur yang menulis keyframe, waktu dalam detik, job dengan progress dan Esc, transaksi karakter, pengaturan per karakter dengan migrasi, scene guard, Magic yang tidak merusak pekerjaan, Copy Motion 6x lebih cepat, Clear Ragdoll yang mengembalikan animasi, Lipsync per karakter, MP4 bersuara dengan slot Song, kamera user tetap, Fast preview yang tidak bocor, X yang bertanya dulu); setelah review, 25 temuan dicek ulang dan yang nyata diperbaiki (`specs/FIX.md`): Undo Magic setelah Walk mengembalikan key persis, bake rambut/dada lanjutan bisa Esc dan menandai Update, fps tercatat di hasil berbasis waktu, ledger linear dan ringkas. Tabel status Fase 0/1 di bagian 0.1; status per fitur tetap hanya di `STATUS.md`. v0.9.0 (20 Nov 2026): **status fitur dan kriteria sukses kini hanya di `STATUS.md`** (P0-12 dari `ROADMAP-10.md`, setelah audit 8 dimensi menilai 4/10): tabel 0.1 dan bagian 3 di bawah menunjuk ke sana, karena keduanya mengklaim lebih dari yang sudah dicek Kyoushvi ("5 dari 5 terpenuhi" padahal B-21 terbuka). Add-on kini versi **0.9.0** dengan build id di About (P0-01), Copy Debug Info (P0-13), dan satu perintah tes `tools/kyoushvi/run_all.py` (P0-03). v0.8.2 (20 Nov 2026): **Copy Motion membawa arah lirik mata** (laporan Kyoushvi: mata tidak ikut sama sekali, B-26): disimpan sebagai arah, bukan nama key, karena Endfield memutar bola mata ke bone target dan NTE menggeser kontrol face rig; ditulis lewat kontrol mata karakter tujuan yang diuji dulu; juga di Pose dan Flip. v0.8.1 (19 Nov 2026): **Copy Motion diperbaiki** (laporan Kyoushvi, Endfield → NTE): jari meleset 45–170° karena switch IK/FK dan hand slider karakter tujuan diubah setelah tulang dihitung, dan karakter tujuan ikut berputar karena root sumber disalin sebagai posisi; kini 0,0° di file Kyoushvi (`specs/R5-copy-motion.md`). v0.8.0 (19 Nov 2026): **Copy Motion** (permintaan Kyoushvi: membuat ulang gerakan di karakter lain melelahkan, `specs/R5-copy-motion.md`): di *Poses & library*, gerakan satu karakter disalin ke karakter lain di scene yang sama (**From → Copy Motion**) atau lewat library ke file lain (Save Motion/Apply kini membawa wajah dan gerak); badan (beda game/ukuran/A-pose), wajah & mulut dicocokkan per arti antar game (vokal, ekspresi, kedip), gerak objek rig dan root, rambut/baju/dada di-bake ulang; key setiap frame; Save Pose kini juga menyimpan wajah; batas motion library 600 → 3600 frame. v0.7.9 (19 Nov 2026): **tombol mulut** (permintaan Kyoushvi: menggeser slider mulut satu per satu terlalu lama, `specs/R4-mouth.md`): kotak Mouth di Face & mouth, sekali klik mengatur seluruh mulut ke bentuk A/I/U/E/O, M B P, F V, W Q, CH SH, L TH, S T K dan langsung di-key; rahang/gigi ikut; tombol ekspresi mulut Smile, Grin, Sad, Angry, Pout, Cat ω, Smirk, Tongue dari shape key karakter (dipilih dengan merender mulut karakter uji), lapisan terpisah sehingga bisa tersenyum sambil bicara; Amount dan Key. v0.7.8 (18 Nov 2026): key slider wajah dan tangan tidak lagi muncul bersama setiap bone (laporan Kyoushvi): slider pindah dari objek rig ke bone kepala dan `hand_fk.L/R`; file lama dipindahkan lewat Update Face Sliders / Update Hand Sliders, nilai dan key ikut; tombol **Select Head** / **Left** / **Right**
memilih bone itu sekali klik; vokal lipsync punya toggle **Sound / Muted** seperti Reference dan tombol X untuk mengeluarkannya dari timeline
(`specs/R3.md`). v0.7.7 (18 Nov 2026): **Lipsync dengan lirik** (permintaan Kyoushvi, `specs/R3-lyrics.md`): file lirik opsional; urutan vokal dari kata-kata, waktunya dari suara (penyelarasan Viterbi), bibir menutup pada m/b/p; nyanyian sintetis sulit 71-93 % → 95-100 % frame benar. Bentuk vokal kini 1 frame sebelum suaranya. v0.7.6 (18 Nov 2026): **R3** (permintaan Kyoushvi, `specs/R3.md`): pengaturan shader Endfield/WuWa dari panel Character Settings tab Item kini panel **Shader** di tab Character (tanpa lighting dan physics); tombol solo Rig Layers memakai ikon pin; Rig Properties digabung ke dalam Rig Layers. v0.7.5 (18 Nov 2026): hand sliders diperbaiki (B-22, laporan Kyoushvi): kelingking dan jempol tidak lagi menekuk ke belakang saat Fist, jempol melipat menutupi jari; slider lama mendapat tombol Update. v0.7.4 (18 Nov 2026): **F2.10 Hand sliders** baru (permintaan Kyoushvi): section *Hands* dengan slider Fist (buka-kepal), per jari, dan Spread untuk tiap tangan, bisa di-keyframe, bekerja di atas kontrol jari Rigify. v0.7.3 (17 Nov 2026): **Chest Bounce R3** (laporan Kyoushvi: Strength 3 tidak terasa, pantulan aneh): dada kini massa pada pegas yang memantul dua-tiga kali lalu diam, digeser naik-turun (bukan hanya diputar), Strength 3 = 2–3x Strength 1 (sebelumnya 1,2x), tetap sinkron dengan ketukan Dance; Make Chest kini juga membaca gerak objek rig (lompatan di Object Mode) dan memantul sampai diam setelah frame terakhir. v0.7.2 (17 Nov 2026): Reference Media punya toggle **Sound / Muted** yang terlihat langsung (laporan Kyoushvi: suara video bertabrakan dengan vokal lipsync); mute menyimpan strip di timeline, Beat Bounce mendahulukan lagu daripada suara referensi. Ikon tab tidak lagi tertimpa nama tepat setelah tab diklik. v0.7.1 (17 Nov 2026): perapian R2 setelah verifikasi: satu bahasa tombol juga untuk tombol kedua (**Make Chest**, **Make Sway / Clear Sway**, **Make Overlap** di More milik Make it alive, Update/Clear Face Sliders), ikon sendiri untuk toggle rambut/baju dan Reference, baris Activity menulis cara membatalkan (`· Ctrl+Z`). v0.7.0 (17 Nov 2026): **Revisi R2 terbangun** (catatan Kyoushvi lewat screenshot, `specs/R2.md`, bagian 0.5): header dengan switch **Full look | Fast preview**, panel **Activity** di setiap tab, pemilih karakter; tab Animate jadi **8 section**, dan (keputusan 17 Nov 2026) **setiap section panel sidebar tingkat atas sendiri seperti MMD Tools**, 4 tab tetap; satu tombol Make/Update per section dengan status di header; rambut/baju/dada di-bake ulang otomatis setelah Motion/Ragdoll; **editor kurva overlay** untuk Easing; lipsync dengan **rahang/gigi ikut** dan pengenalan vokal baru (O tidak lagi jarang); **dada Bounce dikunci ke ketukan**; Shot tidak membuat kamera sebelum Make; **fps hanya diatur di Shot options** (asumsi, menunggu keputusan Kyoushvi). v0.6.9 (16 Nov 2026): tabrakan rambut dengan kepala diperbaiki untuk semua karakter (B-18, laporan Kyoushvi): kulit wajah asli jadi collider, ayunan akar poni/hood dibatasi. v0.6.8 (16 Nov 2026): Reference Media kini **menempel di kiri 3D view** (layar terbelah dua, permintaan Kyoushvi); jendela terpisah jadi pilihan. v0.6.7 (16 Nov 2026): Beat Bounce dapat **variasi Bop, Sway, Nod** + Flip (dari video referensi kedua Kyoushvi: kepala mengangguk-miring ke satu sisi tiap ketukan). Reference Media kini memutar suara video. v0.6.6 (16 Nov 2026): **F3.4 Reference Media** baru (permintaan Kyoushvi): drag & drop video/gambar referensi, tampil di jendela sendiri yang bisa digeser, sinkron timeline dari frame 1. v0.6.5 (16 Nov 2026): **F2.9 Magic** baru (permintaan Kyoushvi): sekali klik membuat animasi yang sudah selesai terlihat hidup (overlap, easing, napas, rambut/baju/dada, kedip), Undo Magic mengembalikan persis. v0.6.4 (16 Nov 2026): **F2.8 Chest Bounce** baru (permintaan Kyoushvi): dada ikut memantul otomatis setelah Walk, Bounce, Idle (toggle + kekuatan), atau lewat tombol Bake Chest. v0.6.3 (16 Nov 2026): Walk Generator punya **Body Female / Male** (permintaan Kyoushvi); Female direvisi: panggul yang memimpin (miring dan berputar), badan atas dan kepala tenang, tempo normal. v0.6.2 (16 Nov 2026): **F2.7 Beat Bounce** baru (permintaan Kyoushvi dengan video referensi): sekali klik karakter bergoyang mengikuti ketukan lagu di timeline, sebagai lapisan NLA di atas animasi yang ada. v0.6.1 (16 Nov 2026): **Revisi R1 terbangun** (R1.1–R1.9, tes R1 69/69). XIYAG diterapkan lewat add-on Character Material Bridge yang terpasang; **Jonn belum otomatis** karena render uji hitam, termasuk file demo Jonn sendiri (menunggu dicek Kyoushvi). Bug baru B-17 (framing Face memotong wajah) ditemukan dan diperbaiki. v0.6.0 (16 Nov 2026): **Revisi R1 dari Kyoushvi** (lihat bagian 0.4): UI tab, Set Up Character langsung membuka file browser, tombol Fix Textures, Clear walk + walk lebih luwes, toggle outline, slider/warna cahaya, glow mata, panel wajah slider, toggle rambut/baju + tabrakan, lipsync dari file vokal, pilihan shader (default Jonn untuk WuWa, XIYAG untuk Endfield). v0.5.5 (16 Nov 2026): F2.5 diperluas ke **ragdoll bertenaga** (keputusan Kyoushvi setelah video referensi): karakter menahan animasinya dengan otot pegas + Root Support, didorong benda penabrak beranimasi, terhuyung lalu pulih, atau knockout bila benturan terlalu kuat. Ragdoll aktif penuh (melangkah/bangun sendiri dengan AI) tetap di luar cakupan. v0.5.4 (16 Nov 2026): putaran uji kedua dengan 4 karakter baru (Jinhsi, Carlotta, Laevatain PMX, Mint): 4 bug baru B-13 sampai B-16 ditemukan dan diperbaiki, semua fitur lulus di 7 karakter, ≥ 39 fps dengan Performance Mode di semuanya (`BUGS.md`). v0.5.3 (16 Nov 2026): tambahan F1.3 terbangun (preset arah cahaya, background polos/gradient/transparan untuk After Effects, render banyak format sekaligus); F3.2 dilewati (asumsi, menunggu konfirmasi). v0.5.2 (16 Nov 2026): P3 dikerjakan kecuali F3.2: Setup Report mode Direct, B-11 ditutup (tidak berbahaya), F3.3 (setup WuWa 49 → 37 dtk dengan hasil identik); **F3.2 menunggu keputusan Kyoushvi** (`specs/F3.2.md`). v0.5.1 (15 Nov 2026): F2.6 Pose & Motion Library terbangun (pose Changli ke Yvonne/Nanally selisih 0,00°); **P2 tuntas dibangun**. v0.5.0 (15 Nov 2026): F2.5 Passive Ragdoll terbangun (jatuh 72 frame dibuat 1,0–1,6 detik, hasil berupa keyframe). v0.4.9 (15 Nov 2026): F2.2 Anti-Stiff terbangun (Make Idle + Overlap Selected). v0.4.8 (15 Nov 2026): F2.3 sway + spring terbangun (sway −7% fps, spring bake −14%). v0.4.7 (15 Nov 2026): F2.4 Walk Generator terbangun; kelima kriteria sukses keseluruhan kini terpenuhi oleh tes. v0.4.6 (15 Nov 2026): urutan P2 baru dipakai; F2.1 easing gaya AE terbangun. v0.4.5 (15 Nov 2026): Gacha Animation Kit dibedah (`COMPETITOR.md`); usulan urutan P2 baru menunggu keputusan Kyoushvi. v0.4.4 (15 Nov 2026): F1.3 Shorts Ready terbangun (5 format, 3 framing, kamera otomatis, MP4); preset lighting dan batch multi-format belum. v0.4.3 (15 Nov 2026): F1.4 terbangun (panel Animate satu alur, deteksi game otomatis, panel lama tersembunyi); panel About di sidebar dipendekkan. v0.4.2 (15 Nov 2026): F0.3 + F0.4 terbangun (wajah NTE benar; badan hitam tersisa karena tekstur tidak ada di rip); **P0 tuntas dibangun**. v0.4.1 (15 Nov 2026): F0.6 terbangun (add-on tampil sebagai Animate 0.1.0). v0.4 (15 Nov 2026): add-on diberi brand sendiri **"Animate"** (F0.6), **UI baru yang ramah pemula dan berbeda dari Gacha Setup** (F1.4), **mode kerja otonom Claude Code** (bagian 0.2), status progres terkini (bagian 0.1), dan urutan kerja baru (bagian 0.3). v0.3 (14 Nov 2026): F0.1 diimplementasi, daftar bug `BUGS.md` (B-01 sampai B-12) dipetakan ke fitur, kriteria F0.2 dan F0.3 dipertajam, F0.5 baru (usulan), **F1.1 Silver Palace ditunda sampai game rilis** (belum ada aset maupun shader). v0.2 menambahkan hasil tes runtime 14 Nov 2026 (F0.3, F0.4), **Shorts Ready** (F1.3), dan **Pose & Motion Library** (F2.6).

## 0. Posisi sekarang & cara kerja (baca ini dulu)

### 0.1 Status progres
Status setiap fitur hanya ada di **`docs/kyoushvi/STATUS.md`** (sejak v0.9.0, 20 Nov 2026): satu tabel dengan status tetap (`built`, `in trial`, `failed B-xx`, `fixed, awaiting re-check`, `accepted`, `cut`). Hanya pesan Kyoushvi yang memindahkan baris ke `accepted`. PRD tidak menyimpan tabel per fitur supaya tidak ada dua sumber yang saling bertentangan. Posisi kerja, daftar merge dengan commit, dan antrean berikutnya: `E:\Keshii\Dev\HANDOFF.md`. Yang perlu dicoba sendiri: checklist *Fase 2: coba dulu* di `UNTUK-KYOUSHVI.md`.

Ringkas (27 Nov 2026, dihitung dari `STATUS.md`): 82 baris; 2 `accepted` (F0.1, F0.2 Isolated), 11 `fixed, awaiting re-check`, 61 `built`, 8 `cut`. Belum ada baris Fase 2 yang dicoba Kyoushvi.

| Fase (`ROADMAP-10.md`) | Butir | Status (per baris di `STATUS.md`) | Catatan |
|---|---|---|---|
| 0 Fondasi ukur | P0-01, P0-03, P0-09, P0-10, P0-12, P0-13, P0-14 | `built` | P0-11 `cut` (26 Nov 2026). Belum: P0-02 backup, P0-04 harness di repo, P0-05 golden, P0-06 tier berjendela, P0-07 review pack, P0-08 benchmark |
| 1 Stabilisasi | S1-01–S1-05, S1-10–S1-12, S1-20, S1-21, S1-30, S1-31, S1-40, S1-50, S1-60, S1-70, S1-71, S1-80, S1-81, S1-90, S1-95 | `built` | Belum: S1-99 (hooks + upstream 3.9.0). Sisa ragdoll (Make Ragdoll sebagai job, Length dalam detik) `cut` bersama Q-07. Review Fase 0/1: `specs/FIX.md` |
| 2 Kualitas hasil | Q-01–Q-06, Q-10–Q-13, Q-16, Q-17, Q-20–Q-27 | `built` (20 baris, belum dicoba Kyoushvi) | `cut` 26 Nov 2026: Q-07, Q-08, Q-14, Q-15, MOTION-15; Q-27 hanya VMD + kamera VMD. Belum tercapai (angka nyata di `STATUS.md`): key spring 2,9-3,8x lebih sedikit (PERF-12, target 5x), spring dengan Collide ±10-15 ms/frame (target jangka panjang 8), Copy Motion 3600 frame 34-71 dtk (MOTION-15, `cut`) |
| 3 Performa, 4 UX, 5 Engineering | X-01–X-08, U-01–U-10, E-01–E-08 | belum mulai | Urutan yang dipangkas ada di `HANDOFF.md` |

### 0.2 Mode kerja otonom (keputusan Kyoushvi, 15 Nov 2026)
Kyoushvi ingin **seluruh pekerjaan dikerjakan Claude Code tanpa perlu disuruh per langkah**. Aturan:
1. **Kerjakan berurutan** sesuai bagian 0.3. Setelah satu fitur selesai (mini-spec → kode → tes lulus → commit → PRD diperbarui), **langsung lanjut ke fitur berikutnya** tanpa menunggu persetujuan.
2. **Status "menunggu dicoba Kyoushvi" tidak memblokir.** Catat apa yang perlu dicoba di `docs/kyoushvi/UNTUK-KYOUSHVI.md`, lalu lanjut. Fitur dianggap *terbangun* saat tes lulus; *selesai* setelah Kyoushvi mencobanya.
3. **Hanya hentikan kerja dan panggil Kyoushvi bila:**
   - butuh keputusan selera/produk yang tidak bisa ditebak dari PRD (contoh: memilih antara dua desain UI yang sama-sama layak) — ajukan pilihan dengan rekomendasi;
   - butuh aset/file yang tidak ada di laptop (contoh: rip Silver Palace);
   - perubahan yang sulit dibatalkan atau berisiko (menghapus file milik Kyoushvi, mengubah sesuatu di luar repo dan `test-runs`);
   - tes tetap gagal setelah 3 pendekatan berbeda;
   - **satu tahap besar selesai** (P0 tuntas, F1.4 tuntas, F1.3 tuntas, P2 tuntas) — kirim ringkasan singkat + daftar yang perlu dicoba.
4. Pertanyaan yang tidak menghalangi: tulis di `UNTUK-KYOUSHVI.md`, ambil asumsi paling masuk akal, catat asumsinya, lanjut.
5. Commit kecil per langkah yang berhasil; jangan pernah push (repo lokal saja).
6. Hemat kuota: jangan membaca ulang file besar tanpa perlu; pakai harness tes yang ada; ringkas output log.

### 0.3 Urutan kerja berikutnya
Urutan lama (F0.6 → F0.3/F0.4 → F1.4 → F1.3 → bedah pesaing → P2 → P3) sudah selesai dikerjakan (15-16 Nov 2026). Antrean sekarang hanya ada di `E:\Keshii\Dev\HANDOFF.md`, supaya tidak ada dua daftar. Ringkas (27 Nov 2026):
1. Sisa Fase 2: review gabungan atas merge 27 Nov + satu fixer; satu baris ruff dan cek waktu yang goyah di bawah beban, supaya `pre_merge.ps1 -Merge` bisa lulus lagi; invariants untuk mata, Skirt Follows Legs dan sumbu Dance.
2. Percobaan Kyoushvi atas baris Fase 2 (checklist di `UNTUK-KYOUSHVI.md`) dan keputusan terbuka yang ditulis di handoff.
3. Fase 0/1/3/4/5 tanpa butir yang dipotong 26 Nov 2026, urutannya di handoff.

### 0.4 Revisi R1 (16 Nov 2026, permintaan Kyoushvi)
Keputusan (jawaban Kyoushvi atas pertanyaan Claude Code, semuanya opsi yang direkomendasikan):
| ID | Permintaan | Keputusan |
|---|---|---|
| R1.1 | UI kurang bagus | **Tab** Character / Animate / Shot / Render; tombol utama besar, status berupa kartu |
| R1.2 | Set Up Character langsung membuka folder | Tombol membuka file browser; folder/zip/.fbx/.pmx/.uemodel yang dipilih langsung di-setup |
| R1.3 | Tekstur rusak | Tombol **Fix Textures** otomatis |
| R1.4 | Walk | Tombol **Clear**; gerak bahu, siku, pergelangan tangan, pergelangan kaki dibuat lebih luwes |
| R1.5 | Tampilan karakter | Toggle **outline**; slider + warna **cahaya** (dengan preset); slider **glow mata** |
| R1.6 | Wajah | Panel **slider** ekspresi (bukan face rig di viewport) |
| R1.7 | Physics & collision | Toggle gerak rambut/baju + **tabrakan** rambut/baju dengan badan (bukan simulasi kain penuh) |
| R1.8 | Lipsync | **Lipsync from Audio** dari file vokal (acapella); hasil keyframe biasa |
| R1.9 | Shader default | **Pilihan shader per game**: WuWa default Jonn (Gathering Wives), Endfield default XIYAG bila preset karakter ada, selain itu AKE. File shader/preset dari folder aset Kyoushvi, tidak masuk repo. *Diganti D-9 (20 Nov 2026, S1-12): default WuWa Gustling Waters, Jonn eksperimental; status di `STATUS.md`* |

### 0.5 Revisi R2 (16–17 Nov 2026, catatan Kyoushvi lewat screenshot)
Detail, mockup, hasil ukur: `specs/R2.md`.
| ID | Catatan | Keputusan |
|---|---|---|
| R2.1 | Header: info Performance mengganggu, ikon tab/toggle amatir | Switch segmented **Full look \| Fast preview** + gear berisi opsi; info Performance pindah ke panel **Activity** (6 aksi terakhir, di setiap tab); ikon bawaan Blender ditata ulang |
| R2.2 | Tombol Pose Character dan Magic besar sendiri | Masuk section masing-masing; satu tombol utama per section, ukuran seragam |
| R2.3 | Sub-panel Animate "seperti pasar" | **8 section**, boleh dibuka banyak; **setiap section panel sidebar tingkat atas sendiri seperti MMD Tools** (17 Nov 2026), 4 tab tetap; header berisi status + Clear; Make → Update bila pengaturan berubah; rambut/baju/dada di-bake ulang otomatis setelah Motion/Ragdoll |
| R2.4 | Easing seperti contoh (kartu kurva) | **Editor kurva overlay**: handle digeser = keyframe berubah, Enter simpan, Esc kembali |
| R2.5 | Lipsync: gigi diam, O jarang | Rahang/gigi bawah ikut (**Jaw Follow**); analisis vokal baru dari harmonik suara, skala per penyanyi |
| R2.6 | Chest Bounce tidak sinkron dengan Bounce | Dada ditulis di lapisan bounce, puncaknya dikunci 0,06 dtk setelah tiap ketukan |
| R2.7 | (dari review) Shot/Render | Shot tidak membuat kamera sebelum Make; **fps hanya diatur di Shot options** (Make Shot Ready tidak mengubah fps; asumsi, menunggu keputusan Kyoushvi); Render menampilkan ukuran/fps dan lokasi file |

## 1. Masalah
Kyoushvi membuat short video karakter gacha (WuWa, NTE, Endfield, Silver Palace) di Blender sebagai pemula:
- Setup karakter (import, shader, rig, shape key) memakan waktu & berbeda per game.
- Physics dan collision sulit; animasi terasa kaku.
- Kurva keyframe Blender terasa beda dari After Effects.
- Laptop (RTX 3050 4GB) berat saat preview.
- Menyiapkan kamera, framing, lighting, dan setting render untuk tiap platform short video dilakukan manual setiap kali.

Gacha Setup (upstream) sudah menyelesaikan sebagian besar setup, tapi: belum ada Silver Palace, mode ringan hanya Genshin/WuWa, **tidak ada toolkit animasi**, dan error tertelan diam-diam (terbukti: setup NTE rusak tapi dilaporkan SUCCESS).

## 2. Target pengguna
1. Kyoushvi sendiri (pemula, konten short video).
2. Kreator lain di komunitas (Omatsuri) — jika dirilis publik (GPL-3.0).

## 3. Kriteria sukses (keseluruhan)
Sejak v0.9.0 kriteria sukses adalah **scorecard hasil** di `STATUS.md` (PRODUCT-12): waktu sampai short selesai ≤ 15 menit, ≤ 20 klik lewat template, selisih audio/video ≤ 1 frame, karakter di dalam frame 100 % frame, langkah per detik sama di fps berapa pun (±2 %), ≥ 80 % fitur `accepted`, ≤ 1 perbaikan setelah percobaan pertama per fitur, nilai Kyoushvi ≥ 9 pada 3 short berturut-turut. Kriteria lama (setup ≤ 3 menit, ≥ 24 fps dengan mode ringan, Shot siap ≤ 1 menit, walk ≤ 1 menit, 0 kegagalan diam) tetap ada di scorecard itu dengan nilai terukurnya. Kriteria dihitung terpenuhi hanya bila diukur ulang di karakter harness pada scene setup default 60 fps, tanpa bug terbuka yang mengenainya, dan Kyoushvi mengonfirmasi.

## 4. Cara kerja per fitur (wajib)
Sebelum membangun fitur apa pun, tulis **mini-spec** di `docs/kyoushvi/specs/<ID>.md`:
1. Alur pakai dari sisi user (klik demi klik).
2. Kriteria berhasil yang **terukur**.
3. Tes otomatis (Blender headless, pola `E:\Keshii\Dev\test-runs\`).
Fitur dianggap selesai hanya jika tes lulus **dan** Kyoushvi sudah mencobanya sendiri.

## 5. Fitur & prioritas

### P0 — Fondasi (wajib dulu)
| ID | Fitur | Kriteria berhasil |
|---|---|---|
| F0.1 | Fork aman di Blender 5.2 | Auto-updater upstream dimatikan; pembuatan folder lewat junction tidak error; add-on aktif tanpa langkah manual |
| F0.2 | **Setup Report** | Setiap langkah setup tercatat sukses/peringatan/gagal; ringkasan tampil di panel setelah setup; status akhir "SUCCESS" hanya jika tidak ada langkah gagal; tekstur/material hilang terdaftar per nama |
| F0.3 | **Pencarian tekstur cerdas (NTE dulu)** | Tekstur yang tidak ada di folder karakter dicari di folder outfit saudara + `Texture/CoreMaterials`; tes Nanally (NTE 1.4) tampil benar (wajah tidak pink, badan tidak hitam) |
| F0.4 | Perbaiki referensi shader NTE bawaan | Tidak ada image di `YH Shader.blend` yang menunjuk file tak ada / path absolut pembuat (`M:\...`) |

#### Status dan bug P0 (v0.3)
Bukti dan lokasi kode tiap bug: `docs/kyoushvi/BUGS.md`.

| ID | Bug | Status |
|---|---|---|
| F0.1 | B-01, B-02 | **Selesai** (14 Nov 2026): tes lulus (`specs/F0.1.md`) dan sudah dicoba Kyoushvi |
| F0.2 | B-03, B-06, B-09 sampai B-12 | **Selesai untuk mode Isolated** (14 Nov 2026): tes lulus (`specs/F0.2.md`) dan sudah dicoba Kyoushvi (Yvonne, Endfield). Mode Direct belum dicakup |
| F0.3 | B-04 | Tes otomatis lulus (`specs/F0.3.md`); menunggu dicoba Kyoushvi |
| F0.4 | B-05 | Tes otomatis lulus (`specs/F0.3.md`); menunggu dicoba Kyoushvi |
| F0.5 | B-07, B-08 | Tes otomatis lulus (`specs/F0.5.md`); menunggu dicoba Kyoushvi |

**F0.5 (usulan) — Perbaiki langkah yang gagal diam-diam.** WuWa: *merge eye highlight* (`self.context` tidak ada). Endfield: `Child Of` inverse objek `HC`. *Kriteria berhasil:* kedua pesan "Notice" hilang dari log setup, dan kedua langkah terbukti jalan lewat tes headless.

#### F0.6 Rebrand ke "Animate" — detail (v0.4)
Keputusan Kyoushvi: add-on ini tampil sebagai produk sendiri bernama **Animate**, bukan "Gacha Setup".
- **Identitas di Blender:** `bl_info` → name `Animate`, author `Kyoushvi`, version `0.1.0` (skema versi sendiri, terpisah dari 3.8.5 upstream), description sendiri, location `3D View > Sidebar > Animate`. Tab N-panel (`bl_category`) semua panel → `Animate`.
- **Tidak ada teks "Gacha Setup" yang terlihat user** di UI, pesan, Setup Report, atau nama file yang dibuat add-on (kecuali baris kredit).
- **Kredit GPL wajib (tidak boleh dihapus):** satu baris di **Preferences add-on** dan README (keputusan Kyoushvi 15 Nov 2026: panel About di sidebar hanya memuat nama + versi, tanpa kredit dan tanpa catatan auto-update): *"Animate is based on Gacha Setup by Mken, OctavoPE, Enthralpy and PaoloESAN (GPL-3.0)."* Header lisensi/kredit di file sumber upstream dipertahankan.
- **Tahap ini = rebrand tampilan.** Nama paket internal `setup_wizard` dan `bl_idname` operator lama **belum** diganti (supaya merge upstream tetap mudah dan file .blend lama tidak rusak). Rebrand total (folder/paket `animate`, bisa dipasang berdampingan dengan Gacha Setup) dijadwalkan ulang setelah P2, atau lebih cepat bila Kyoushvi memutuskan berhenti mengikuti upstream.
- *Kriteria berhasil:* di Blender 5.2 daftar add-on menampilkan "Animate" oleh Kyoushvi; tab N-panel bernama "Animate"; pencarian teks "Gacha Setup" di semua string UI yang terlihat hanya menemukan baris kredit; seluruh tes yang ada tetap lulus.

#### F0.2 Setup Report — detail (v0.3)
Masalah (B-03): ketiga run tes berstatus `SUCCESS`, padahal worker NTE sendiri mencatat 47 image tak terselesaikan sebelum menulis status itu.
- **Status akhir tiga tingkat:** `SUCCESS` (0 langkah gagal, 0 peringatan penting), `SUCCESS WITH WARNINGS` (hasil terpakai, ada tekstur/material hilang atau langkah opsional gagal), `FAILED` (langkah wajib gagal: import, rig).
- **Semua langkah tercatat**, termasuk error yang sekarang hanya dicetak sebagai "Notice" atau ditelan.
- **Tekstur/material hilang per nama**, satu baris per file (bukan per percobaan), dikelompokkan: tekstur karakter, tekstur bawaan shader, pencarian yang tidak perlu (noise).
- **Tampil di panel** setelah setup dan tersimpan sebagai file di samping hasil, supaya tes headless bisa membacanya.
- *Kriteria berhasil (aset tes 14 Nov, sebelum F0.3/F0.4):* Nanally **tidak** berstatus `SUCCESS` dan report memuat `T_player_010_nanally_face_d.png`, `..._eyes_d.png`, `..._hair_02_d.png`; jumlah baris tekstur = jumlah file berbeda (WuWa 18, Endfield 21, NTE 27), bukan jumlah percobaan (78/74/106); B-07, B-08, B-09 muncul di report game masing-masing.

#### F0.3 Pencarian tekstur cerdas — detail (v0.3)
Masalah (B-04): rip NTE 1.4 menyebar tekstur satu karakter ke beberapa folder outfit; add-on hanya mencari di folder yang dipilih.
- **Urutan pencarian** untuk tekstur yang tidak ada di folder karakter: (1) folder outfit saudara dari karakter yang sama, (2) folder shared di akar rip (`Texture/CoreMaterials`), (3) catat sebagai hilang.
- Fakta dari zip NTE 1.4: `face_d` ada di `Nanally swimsuit/`, `eyes_d` di `Nanally fashion 3/`, `hair_02_d` **tidak ada di zip sama sekali** (harus dilaporkan hilang, atau diberi pengganti). Matcap shader (`164114...png`, `Matcap05.png`) ada di folder karakter lain, bukan di `Texture/CoreMaterials`.
- **Transparan:** tekstur yang dipinjam dari folder lain tercatat di Setup Report (nama file dan folder asal).
- **Batas performa:** pencarian tambahan hanya jalan bila ada tekstur hilang, dan tidak memindai seluruh rip.
- *Kriteria berhasil:* tes Nanally dengan struktur folder asli rip → `face_d` dan `eyes_d` ditemukan otomatis, wajah tidak pink, badan tidak hitam; `hair_02_d` muncul di report; pencarian tambahan ≤ 5 detik; hasil WuWa dan Endfield tidak berubah.

### P1 — Pembeda cepat
| ID | Fitur | Kriteria berhasil |
|---|---|---|
| F1.1 | **Silver Palace support** — **ditunda sampai game rilis** (keputusan Kyoushvi, 14 Nov 2026) | Karakter SP CBT (dari Omatsuri) lolos import, material, rig, face panel lewat Run Entire Setup; tes headless lulus |
| F1.2 | **Performance Mode universal** | Satu toggle **per scene** (sekali klik berlaku untuk semua karakter di scene; keputusan Kyoushvi 14 Nov 2026; **status: tes otomatis lulus; terukur di RTX 3050: Yvonne 7 → 46 fps, Changli 6 → 47 fps; menunggu dicoba Kyoushvi**, lihat `specs/F1.2.md`) untuk semua game: swap material ringan, matikan outline/modifier/physics/particle di viewport, Simplify, batas tekstur, playback drop frames. Kembali normal sekali klik; render tidak terpengaruh; ≥ 24 fps di RTX 3050 |
| F1.3 | **Shorts Ready (sekali klik)** | Lihat detail di bawah |
| F1.4 | **UI baru "Animate"** — ramah pemula, desain sendiri | Lihat detail di bawah |

#### F1.4 UI baru "Animate" — detail (v0.4)
Keputusan Kyoushvi: UI harus **ramah pemula** dan **berbeda dari Gacha Setup**, supaya tidak terlihat seperti salinan. (Secara lisensi GPL boleh memakai ulang kode; ini soal identitas produk.)
- **Struktur berbasis alur kerja, bukan berbasis game.** Gacha Setup memisahkan panel per game (HSR, ZZZ, WuWa, ...). Animate memakai **satu panel dengan langkah berurutan** yang sama untuk semua game, dan game dideteksi otomatis dari isi folder (dengan pilihan manual sebagai cadangan):
  1. **Character** — pilih folder/zip → *Set Up Character* → Setup Report ringkas (✓ / ⚠ / ✗).
  2. **Animate** — rig controls, face, physics ringan, (nanti) toolkit P2.
  3. **Shot** — Shorts Ready (rasio, kamera, lighting).
  4. **Render** — setting & render.
  Plus tombol **Performance Mode** yang selalu terlihat di atas.
- **Progressive disclosure:** tampilan default hanya tombol utama tiap langkah; opsi lanjutan (shader per game, outline, compositor, dll.) masuk sub-panel "Advanced" yang tertutup secara default.
- **Bahasa pemula:** setiap tombol punya tooltip "apa yang terjadi" (bukan istilah teknis); status dan pesan error menyarankan tindakan ("Tekstur wajah tidak ditemukan — coba pilih folder outfit lain").
- **Identitas visual sendiri:** label, urutan, pengelompokan, ikon, dan teks ditulis ulang — **tidak menyalin layout, teks, atau ikon custom Gacha Setup**. Gunakan ikon bawaan Blender atau ikon milik Animate.
- **Panel lama Gacha Setup disembunyikan** dari tampilan default (operatornya tetap dipakai di balik layar). Opsi di Preferences: "Show legacy panels" untuk debugging.
- **Semua fitur baru (F1.3, P2) dibangun di dalam struktur ini.**
- **Mini-spec wajib memuat mockup** (sketsa teks/ASCII susunan panel) sebelum coding. Bila ada dua arah desain yang sama-sama layak, ajukan ke Kyoushvi dengan rekomendasi (lihat 0.2).
- *Kriteria berhasil:* pengguna baru bisa men-setup karakter WuWa/Endfield/NTE dari panel Animate **tanpa membuka panel lama**, dalam ≤ 3 klik sampai Setup Report muncul; panel default memuat ≤ 8 tombol terlihat; tidak ada panel per-game yang terlihat secara default; tes setup headless tetap lulus; screenshot panel disimpan di `docs/kyoushvi/ui/` untuk dicek Kyoushvi.

#### F1.3 Shorts Ready — detail
Satu tombol yang mengubah scene karakter menjadi siap render untuk platform short video.
- **Pilihan rasio:** **9:16** (TikTok/Reels/Shorts), **4:5** (feed Instagram), **1:1** (persegi), **3:4** (portrait), plus 16:9 opsional. Resolusi default: 1080×1920, 1080×1350, 1080×1080, 1080×1440.
- **Kamera otomatis:** kamera dibuat dan di-frame ke karakter (preset: full body, half body, close-up wajah), dengan safe area untuk UI platform (caption, tombol) yang bisa ditampilkan sebagai overlay.
- **Ganti rasio kapan saja** tanpa merusak animasi kamera: framing menyesuaikan dan tetap menjaga subjek di tengah.
- **Lighting preset** per game (memakai sistem lighting panel upstream) + background polos/gradient opsional.
- **Setting render** siap pakai: fps (24/30/60), output MP4 H.264, durasi sesuai frame range, opsi render cepat untuk laptop 4GB VRAM.
- **Multi-rasio batch (opsional):** render rasio yang dipilih sekaligus dari satu animasi.
- *Kriteria berhasil:* 1 klik → scene siap render ≤ 10 detik; keempat rasio menghasilkan karakter terframing lengkap tanpa terpotong (dicek otomatis lewat bounding box di frame kamera); render tes 1 detik sukses di semua rasio.

### P2 — Toolkit animasi (pembeda utama)
| ID | Fitur | Kriteria berhasil |
|---|---|---|
| F2.1 | **AE-style Curve Editor** | Input influence %/speed ala AE + preset (Easy Ease, Ease In/Out, dll) → handle Bezier Blender; gerakan identik dengan AE (selisih < 1% pada sampel kurva); preset kompatibel dengan KyoushviCurve |
| F2.2 | **Anti-Stiff tools** | Auto overlap/offset rantai bone, idle/breathing generator; dapat dibatalkan (undo) dan diatur intensitasnya |
| F2.3 | **Light Sway + Spring Bones** | Sway berbasis driver (ringan) + spring bone dengan preset Hair/Cloth/Soft/Stiff; tidak menurunkan fps preview > 20% |
| F2.4 | **Walk Generator** | 1 klik, keyframe biasa (bisa diedit). Slider: stride, speed, bounce, arm swing, hip sway, step height, cycle length, in-place/forward. Preset gaya: casual, happy, tired, cute; kaki tidak "meluncur" (foot sliding) pada mode forward |
| F2.5 | **Ragdoll (pasif + bertenaga)** | Auto kapsul rigid body per bone + sendi berbatas; "start physics at frame X"; stiffness; bake. v2: mode bertenaga, karakter menahan animasinya, didorong benda penabrak, pulih atau knockout |
| F2.6 | **Pose & Motion Library** | Lihat detail di bawah |
| F2.9 | **Magic** | 1 klik pada animasi yang sudah jadi: overlap, easing, napas & gerak mikro, rambut/baju/dada, kedip; bisa dibatalkan persis |
| F2.8 | **Chest Bounce** | Dada mengikuti gerak badan dengan pegas lembut, otomatis setelah Walk/Bounce/Idle (toggle, kekuatan), Bake Chest untuk animasi lain; maksimal 15°, diam lagi saat badan berhenti |
| F2.10 | **Hand sliders** | Slider buka-kepal per tangan, per jari, dan renggang; bisa di-keyframe; tidak merusak pose jari manual; Clear mengembalikan rig persis |
| F2.7 | **Beat Bounce** | 1 klik: badan turun di tiap ketukan, goyang kiri-kanan, kepala miring; tempo dari lagu (selisih ≤ 1 BPM, ketukan ≤ 1 frame); ditambahkan di atas animasi tanpa mengubahnya; kaki tidak bergeser |

#### F2.6 Pose & Motion Library — detail
Perpustakaan pose dan gerakan pendek yang bisa dipakai ulang di **semua karakter dari semua game**, karena rig hasil setup seragam (Rigify).
- **Pose:** simpan pose dari karakter mana pun → terapkan ke karakter lain sekali klik (penuh, atau hanya bagian: tangan, wajah, badan atas). Thumbnail otomatis.
- **Motion:** gerakan pendek (waving, peace sign, idle lucu, bow, dll) disimpan sebagai action → terapkan di frame mana pun, dengan opsi blend in/out dan mirror kiri↔kanan.
- **Retarget aman:** proporsi tubuh berbeda (tinggi, panjang lengan) tetap menghasilkan pose yang benar (berbasis rotasi kontrol, IK disesuaikan).
- **Kategori & pencarian**; library disimpan di folder pengguna sehingga terbawa antar project.
- Integrasi dengan Blender Pose Library bawaan bila memungkinkan (jangan menduplikasi sistem yang sudah ada).
- *Kriteria berhasil:* pose yang disimpan dari Changli (WuWa) bisa diterapkan ke Yvonne (Endfield) dan Nanally (NTE) tanpa kesalahan arah tulang; motion 2 detik bisa ditempel di tengah animasi dengan transisi halus.

#### Fase 2 (`ROADMAP-10.md`, 21-27 Nov 2026)
Fase 2 memperbaiki kualitas hasil fitur P0-P3 di atas, bukan fitur baru: baris Q-xx di `ROADMAP-10.md` (pendekatan dan angka penerimaan), spec per baris di `specs/Q-xx.md`, serah terima per lane di `specs/<lane>-handoff.md`, status di `STATUS.md`.

### P3 — Kualitas & UX
| ID | Fitur | Catatan |
|---|---|---|
| F3.1 | ~~Satu alur setup terpadu ramah pemula~~ | **Dilebur ke F1.4 (v0.4)** |
| F3.2 | Refactor rig script duplikat | Inti bersama + profil per game (hsr/hna/pgr/hi3 80–96% identik) |
| F3.3 | Kurangi `bpy.ops`/`mode_set` di jalur kritis | Lebih cepat & stabil |
| F3.4 | Reference Media | Drag & drop video/gambar referensi; menempel di kiri 3D view (atau jendela sendiri); mulai frame 1 |

### Ide cadangan (belum dijadwalkan)
- ~~Lip sync dari audio (shape key A-I-U-E-O otomatis)~~ → R1.8 (16 Nov 2026) dan R3 lirik (18 Nov 2026).
- Jembatan ke After Effects (export kamera & animasi untuk extension Kyoushvi): baris E-06 di Fase 5 `ROADMAP-10.md`.

## 6. Di luar cakupan (untuk sekarang)
- Active ragdoll penuh (karakter melangkah menjaga keseimbangan dan bangun sendiri dengan pengendali AI). Ragdoll bertenaga (otot pegas + Root Support) sudah ada di F2.5 v2.
- Membuat shape key wajah otomatis untuk model yang tidak punya blendshape.
- Shader buatan sendiri (pakai shader komunitas yang sudah ada).
- Game di luar 4 target (tetap dipertahankan dari upstream, tapi tidak jadi fokus tes).
- Rewrite total add-on.
- Dipotong Kyoushvi 26 Nov 2026 (baris `cut` di `STATUS.md`): timing dan ground truth lipsync (Q-15, P0-11), ragdoll realistis beserta sisa ragdoll Fase 1 (Q-07), Copy Motion 3600 frame ≤ 30 dtk (MOTION-15), easing kontinu dan preset KyoushviCurve asli (Q-08), petunjuk rantai tak dikenal (Q-14), impor BVH/FBX (Q-27 hanya VMD). Fitur yang sudah ada tetap seperti sekarang.

## 7. Batasan
- Blender 5.2 (utama); Goo Engine opsional.
- GPL-3.0, kredit penulis asli dipertahankan (baris kredit di About/README, header file upstream utuh).
- Brand: **Animate** oleh Kyoushvi. UI dan teks Animate ditulis sendiri; tidak menyalin layout/teks/ikon custom Gacha Setup.
- Fitur baru di `setup_wizard/kyoushvi/` agar merge upstream mudah.
- Aset game tidak pernah masuk repo. Repo lokal saja (tidak di-push).

## 8. Risiko
- Upstream sangat aktif → konflik merge. Mitigasi: modul terpisah, merge rutin.
- Silver Palace masih CBT → struktur aset bisa berubah.
- Pesaing toolkit animasi: **Gacha Animation Kit Addon** (Omatsuri) — bedah dulu sebelum F2.
- Laptop 4GB VRAM: fitur render (Shorts Ready batch) harus punya mode hemat memori.

## 9. Pertanyaan terbuka
- B-02: apakah Blender yang dibuka normal (bukan dari Claude) juga kena `WinError 183` lewat junction? Penyebab level OS belum diketahui.
- Harness tes (`E:\Keshii\Dev\test-runs\`) dipindah ke repo (`tools/kyoushvi/`) sebagai tes regresi? → baris P0-04 di antrean (`HANDOFF.md`).
- ~~Nama add-on fork~~ → **Animate** (15 Nov 2026). Rencana rilis (pribadi vs publik) masih terbuka.
- Nama "Animate" sangat umum dan sama dengan produk Adobe Animate; bila suatu saat dirilis publik, pertimbangkan nama yang lebih khas (mis. "Kyoushvi Animate") agar mudah dicari dan tidak tertukar. Tidak memblokir pekerjaan.
- ~~Gacha Animation Kit: fitur apa saja yang sudah ada?~~ → terjawab di `COMPETITOR.md`: proxy animasi, pose/animation library dengan flip, motion paths, map proxy; tidak punya kurva AE, walk, spring, ragdoll.
- ~~Urutan P2~~ → urutan baru dipakai: F2.1 → F2.4 → F2.3 → F2.2 → F2.5 → F2.6 (15 Nov 2026).
- Endfield: apakah ekspresi wajah (face rig berbasis bone) benar-benar bekerja? (cek manual)
- WuWa: warning tekstur shared (SDF, highlight) — noise atau ada efek yang hilang?

# Handoff lane L-idle-magic (Q-03, Q-03b, Q-04, Make/Update Magic sebagai job)

Branch: `ky/L-idle-magic`, worktree `E:\Keshii\Dev\wt\L-idle-magic`. Repo lokal, tidak di-push, belum di-merge ke `kyoushvi/main`.
Basis: `kyoushvi/main` `82ada9b` sudah di-merge masuk di `4fe715f` (25 Nov 2026, bersih). Merge base `510a199` sudah memuat L-spring (Q-10/11/12) dan L-thin (Q-06).
Spec: `docs/kyoushvi/specs/Q-03.md`, `docs/kyoushvi/specs/Q-04.md`. Rencana malam ini: `E:/Keshii/Dev/PLAN-FASE2-FINISH.md` bagian 4, "L-idle-magic". Bukti checker: `E:/Keshii/Dev/wt/_brief/checks-26nov/lane-idle-magic.md`.

## 0. Posisi 26 Nov 2026 (siap untuk integrator)

Commit lane (di atas `82ada9b`):

| Commit | Isi |
|---|---|
| `1e377f4` | wip: kerja lane Gemini (22 Nov), 14 file |
| `6fe5b62` | wip: pass verifikasi kedua (kata-kata handoff, docstring magic.py) |
| `4fe715f` | merge `kyoushvi/main` ke lane (25 Nov, bersih) |
| `fc6ab7a` | wip: snapshot 7 file run Claude Pro 25-26 Nov (lihat bagian 1, "Run 25-26 Nov") |
| `cf3232d` | fix(magic): popup Undo Magic menghitung lapisan motion Q-04 (`_magic_removal`) + cek s1_95 baru |
| `b00aaa0` | test(magic): `q_04_job_windowed.py` menata scene setelah file terbuka (sebelumnya M0 error, 0 cek jalan) |
| `48842ad` | test(magic): `q_04_secondary` B3 memeriksa key kedip yang benar-benar ditulis Magic di Laevatain (sebelumnya 9 lulus / 1 gagal dengan harness) |
| `cc037ad` | perf(magic): key rambut yang di-bake ditulis paling banyak 100 kurva per langkah job; qa `measure_blend` melaporkan langkah Magic sendiri |
| `6912da6` | wip(docs): draf handoff (diganti commit docs terakhir) |
| `d34c7fe` | perf(magic): `_write_spring_steps` paling banyak 25 tulang (100 kurva) per langkah |
| (commit docs terakhir) | docs: handoff, Q-03.md, Q-04.md dengan hitungan tes nyata |

File di luar `anti_stiff.py` / `magic.py` / tes / qa / specs yang disentuh: **hanya** fungsi `_magic_removal` di `setup_wizard/kyoushvi/animate_sections.py` (izin plan bagian 4). L-dance juga mengedit `animate_sections.py`, tapi di bagian Dance More: hunk berbeda.

## 1. Yang selesai

### Q-03a: Idle yang hidup (`setup_wizard/kyoushvi/anti_stiff.py`)
- Pose dasar *contrapposto*: pinggul miring 4-6° ke kaki tumpuan (`hips`), dada/bahu miring berlawanan (`chest`, 60 %), kepala mengimbangi (80 %) agar pandangan tetap rata.
- Perpindahan berat badan (*weight transfers*) terjadwal (*seeded* per nama rig) setiap 4-8 detik selama 1,2 detik (`torso` bergeser ±1,3 % tinggi pinggul).
- Target pandang kepala setiap 2-5 detik (yaw 6-12° dalam ±10°, pitch ±2°, 35 % `neck` / 65 % `head`), dimulai saat mata berkedip (key kedip user bila ada, atau jadwal kedip Magic).
- Napas tidak simetris (tarik 40 %, hembus 60 %), panjang ±7 %, kedalaman ±15 % per napas.
- Gerak jari halus (dua gelombang pelan ≤ 5° pada Intensity 1, 30 tulang jari Rigify); jari yang di-pose tangan tanpa key dilewati (`_posed_by_hand`).
- Tetap satu lapisan NLA `COMBINE` (`"Animate Idle"`), `rotation_mode` asli dihormati, waktu dalam detik, Clear Idle mengembalikan keadaan semula persis.

### Q-03b: Satu napas per karakter (`anti_stiff.py`, `magic.py`, D-4)
- *Breathing & Micro-motion* di Magic memanggil `anti_stiff.make_breathing` (gaya `"micro"`) pada track `"Animate Magic"`.
- Karakter yang sudah punya Idle: Magic melewati napas (`the character's Idle already breathes`).
- Napas Magic lalu **Make Idle**: `magic.breathing_absorbed(rig)` mencabut lapisan napas Magic dan memperbarui record Magic; Undo Magic tidak menghapus Idle.
- `_begin(rig)` membaca `walk_generator.user_blend(rig)`, jadi `Make Idle -> Make Magic -> Clear Idle -> Undo Magic` mengembalikan `action_blend_type` ke `REPLACE`.

### Q-04a: Make / Update Magic sebagai `jobs.Job` dengan progres dan Esc (`magic.py`)
- `magic.magic_job` + `apply_steps`: klik (`invoke`) menjalankan job modal dengan status bar per fase dan sisa waktu; `execute()` (script) menjalankan `jobs.run_sync`.
- Esc di setiap fase (`reading`, `overlap`, `chest`, `hair`, `writing hair keys`, `saving batch`, `thinning`, juga Update Magic dan Update file pre-S1-40) mengembalikan 100 % hash (`character.Transaction` + `_FiledCollections` + `_Retired` + pembersihan aksi salinan baru).
- `invoke()` mengembalikan `CANCELLED` selama job berjalan, sehingga klik tidak membuat langkah undo kosong; job mendorong satu langkah "Make Magic" saat selesai.

### Q-04b: Magic sebagai polish nyata (`magic.py`, schema 3)
- **Overlap** dari pose yang dievaluasi (lengan IK dan FK, dada-leher-kepala), pegas teredam kritis analitik (`_Follower`, 120 Hz substep), batas lembut (`tanh`, maks 12° / 14 % panjang lengan), pudar saat hold dan di ujung rentang, ditulis sebagai lapisan delta NLA **`Animate Magic Motion`** (`COMBINE`).
- **Kurva rapat (Copy Motion)**: tidak pernah digeser waktu (F-curve action rig bit-identik), `DENSE_SHARE = 0.12`, jadi puncak kecepatan dansa 128 BPM tetap dalam ±1 frame.
- **Smooth Easing**: gerak kecepatan konstan yang berhenti mendadak (LINEAR maupun Bezier lurus/VECTOR, FK dan IK) dilunakkan di lapisan yang sama, tanpa menyentuh kaki atau root.
- Record schema 2 (S1-40) dan pre-S1-40 tetap bisa di-Undo dan di-Update.

### Run 25-26 Nov (Claude Pro, snapshot `fc6ab7a`, diverifikasi malam ini)
- Napas Magic sebagai langkah job: `anti_stiff.layer_steps` / `breathing_steps` (`STEP_FRAMES = 40`, `STEP_CURVES = 30`), `_STEPPED` memuat `"breathing"`.
- `_owned_bake` membaca dan menulis bertahap (`SPRING_KEYS_STEP = 30000`, `SAVE_CURVES_STEP = 40`); `_write_spring_steps` menulis key rambut beberapa tulang per langkah. Dua fase Esc baru: `writing hair keys`, `saving batch`.
- `blink_keys()`: kontrol Blink semantik (Q-16) dulu (PMX `Eye_Ha`, ARKit `eyeBlinkLeft` + `eyeBlinkRight`), lalu kedua wink, lalu daftar lama; `_blinks_make` meng-key kedua mata.
- Rambut/baju yang sudah punya lapisan Make Spring dilewati (`entry["sprung"]`), dan Activity menyebut alasannya.
- `q_03_idle` A1 lebih ketat: satu perpindahan ≥ 2 cm di panggul **dan** di titik tengah sendi pinggul, dalam satuan dunia.
- Tes baru `q_04_secondary_blender.py` (H1, H2, B1-B3) dan `q_04_job_windowed.py` (M1-M5). Detail: `Q-04.md` bagian 4 dan 4a.

### Malam ini (26 Nov 2026)
- **Wiring popup Undo Magic** (`cf3232d`): `_magic_removal` menghitung key lapisan `Animate Magic Motion` dan key pose yang dijaga lapisan itu (`keyops.preview_clear(rig, magic.MOTION_FEATURE)`), dan menyebut overlap/easing. Sebelumnya Magic yang hanya Overlap/Easing melaporkan 0 keyframe. Cek baru di `s1_95_guards_blender.py` ("Magic Overlap only", B1-B7): angka popup = key yang benar-benar dicabut, diukur dari key rig sebelum/sesudah (3.246 key = 3.240 lapisan + 6 key pose). Merah tanpa wiring (2 gagal), hijau dengan wiring.
- **Tes berjendela diperbaiki dan dijalankan** (`b00aaa0`), dengan GPU lock: M1-M5 5/5 lulus.
- **B3 harness diperbaiki** (`48842ad`): file Laevatain belum punya slider wajah, jadi `blink_keys()` kosong sebelum set-up yang dilakukan Magic sendiri. B3 kini menjalankan kedip Magic di memori (file tidak disimpan) dan memeriksa hanya `Eye_Ha` yang di-key: 10/10 lulus dengan harness.
- **Langkah tulis key rambut dipotong per kurva** (`cc037ad`, `d34c7fe`): paling banyak 100 kurva / 25 tulang per langkah job (angka di bagian 2).
- **Keputusan `"UNDO"`**: tetap di `bl_options` `KYOUSHVI_OT_Magic`. Dengan opsi itu klik berjendela sudah hanya meninggalkan 1 langkah undo (M5), dan `activity.undo_hint` (r2_ux A6) tetap benar tanpa mengubah `activity.py`. Tidak ada alasan menghapusnya.

## 2. Metrik sebelum → sesudah

Semua diukur ulang 26 Nov 2026 di branch ini (`tools/kyoushvi/qa/q_03_idle.py`, `q_04_magic.py`, metrik dari pose yang dievaluasi). Angka "Sebelum" dari `kyoushvi/main` 510a199 (pengukuran lane 21-22 Nov). Tabel lengkap: `Q-03.md` dan `Q-04.md` bagian 2.

### Sintetis (Hero)

| Metrik | Target | Sebelum | Sesudah (26 Nov) |
|---|---|---|---|
| Q-03 satu perpindahan pinggul dalam 10 dtk (30 fps), panggul / sendi pinggul | ≥ 2 cm | 1,734 cm (total geser) | **6,689 / 5,572 cm**, sama di 24/30/60 fps |
| Q-03 jeda perpindahan | 4-8 dtk | 4,0 dtk (sinus) | **5,20 dtk** |
| Q-03 miring pinggul / dada | 4-6°, bahu berlawanan | 0,0° | **5,53° / -3,32°** |
| Q-03 yaw kepala ≥ 5° dalam 10 dtk | ≥ 2 kali, sinkron kedip | 0 kali | **3 kali**, jeda 3,77 & 4,00 dtk, selisih ke kedip ≤ **0,067 dtk** |
| Q-03 jarak pose ulang terkecil dalam 8 dtk | ≥ 0,5 | 0,0000 | **2,271** (24 fps 2,338) |
| Q-03 porsi tarik napas | ~40 % | 53,50 % | **39,98 %** |
| Q-03 gerak jari | 0,5-6,5° | 0,00° | **4,99°** |
| Q-03 napas/menit 24/30/60 fps | selisih ≤ 2 % | 0,23 % | **14,80 / 14,81 / 14,82 (0,14 %)** |
| Q-03b Idle + Magic (kedua urutan) | 1 lapisan napas | 2 lapisan | **1 lapisan** (`Animate Idle`), 15,06 napas/menit |
| Q-04 lag tangan IK (30 fps) / dalam detik di 24/30/60 | ≥ 2 frame, sama dalam detik | 0,00 frame | **3,012 frame**, **0,1004 dtk** di ketiga fps |
| Q-04 lag tangan FK, kurva user | ≥ 2 frame, bit-identik | 0,19 frame, kurva diubah | **2,12 frame**, bit-identik, hold 0,0° |
| Q-04 dansa 128 BPM salinan: puncak kecepatan / tangan-pinggul saat hold | ±1 frame / ≤ 5 mm | 1 frame (kurva digeser) / 0,011 mm | **1 frame**, kurva bit-identik / **0,012 mm** |
| Q-04 rasio kecepatan jelang stop (FK Linear / FK Bezier-VECTOR / IK Linear) | ≤ 0,65, kaki & hold 0 mm | 0,28 / 1,00 / 1,00 | **0,250 / 0,250 / 0,319**, hold & kaki **0,0 mm** |
| Q-04a job 900 frame | langkah Magic < 0,20 dtk, p99 < 0,05 dtk | 1 langkah 28,0-41,1 dtk | **2770 langkah** (22,5 dtk, `d34c7fe`), langkah Magic maks **0,0968 dtk**, p99 **0,0297 dtk**; langkah collider `sway_spring` 0,283 dtk |
| Q-04a Esc di 7 fase | < 1 dtk, 0 perubahan hash | tidak bisa | **15,6-76,9 ms**, 0 perubahan hash |
| Q-04a berjendela (M1-M5) | redraw ≥ 5 Hz, 1 langkah Ctrl+Z | belum pernah dijalankan | **13,2-14,8 gambar/dtk** (jeda maks 115-127 ms), Esc 12-22 ms, **1 langkah undo** (dua run) |

### Karakter asli harness (read-only; mtime dan ukuran keempat file sama sebelum dan sesudah semua run)

Q-03 (Idle, 12 dtk):

| Karakter | fps | Satu perpindahan terbesar: panggul / sendi pinggul | Miring pinggul / dada | Yaw ≥ 5° | Selisih ke kedip | Tarik napas | Jarak ulang | Napas/menit | Drift tangan IK-bahu |
|---|---|---|---|---|---|---|---|---|---|
| Changli (WuWa) | 60 | 2,402 / 4,440 cm | 5,70° / +3,42° | 3× | 0,050 dtk | 40,86 % | 2,146 | 14,35 | 3,64 cm |
| Yvonne (Endfield) | 60 | 4,905 / 4,905 cm | 5,66° / -3,40° | 3× | 0,050 dtk | 39,65 % | 2,037 | 15,07 | 3,43 cm |
| Nanally (NTE) | 24 | 4,249 / 4,249 cm | 5,15° / -3,09° | 3× | 0,042 dtk | 40,98 % | 2,042 | 14,54 | 2,85 cm |
| Laevatain (PMX) | 60 | 3,609 / 5,142 cm | 5,62° / +3,38° | 3× | 0,033 dtk | 40,51 % | 2,262 | 14,96 | 4,11 cm |

Q-04 (4 dtk gerak lengan IK + semua bagian Magic, lalu Undo Magic):

Diukur di `d34c7fe`, dengan 4-5 Blender lane lain jalan (waktu total lebih lama dari 22 Nov).

| Karakter | fps | Frame | Langkah job | Waktu total | Lag tangan IK | Langkah terpanjang di label Magic | Langkah terpanjang seluruh job | Undo Magic bit-identik |
|---|---|---|---|---|---|---|---|---|
| Changli (WuWa) | 60 | 241 | 984 | 14,5 dtk | 7,48 frame (0,1246 dtk) | 0,346 dtk `thinning hair keys` (kode `keyops.thin_owned_steps`, Q-06) | 0,643 dtk `getting the colliders ready` (`sway_spring`) | ya |
| Yvonne (Endfield) | 60 | 241 | 929 | 13,9 dtk | 7,32 frame (0,1220 dtk) | 0,181 dtk `hair frame 241` | 0,717 dtk (colliders) | ya |
| Nanally (NTE) | 24 | 97 | 459 | 15,0 dtk | 2,31 frame (0,0964 dtk) | 0,264 dtk `finishing` (kedip + set-up slider wajah) | 1,067 dtk (colliders) | ya |
| Laevatain (PMX) | 60 | 241 | 907 | 16,3 dtk | 6,91 frame (0,1152 dtk) | 0,160 dtk `finishing` | 1,071 dtk (colliders) | ya |

Perbaikan malam ini (`cc037ad`, `d34c7fe`): key rambut milik Magic ditulis paling banyak 100 kurva (25 tulang) per langkah. Sebelumnya Laevatain menulis 324 kurva dalam satu langkah 0,25 dtk dan Nanally 77 tulang dalam satu langkah 0,26 dtk.

## 3. Tes yang dijalankan dan hasilnya (26 Nov 2026)

Semua di worktree ini, satu Blender sekaligus (laptop dipakai bersama lane lain, jadi waktu bisa lebih lambat).

| Tes | Hasil | Catatan |
|---|---|---|
| `q_03_idle_blender.py` | 24 / 24 lulus | A1/A9: satu perpindahan ≥ 2 cm di panggul dan sendi pinggul |
| `q_04_magic_blender.py` | 17 / 17 lulus | |
| `q_04_job_blender.py` | 16 / 16 lulus | J1-J9, Esc di 7 fase |
| `q_04_secondary_blender.py` | 9 / 9 lulus tanpa harness; **10 / 10** dengan harness (B3 Laevatain) | B3 diperbaiki malam ini (`48842ad`): sebelumnya 9 lulus / 1 gagal |
| `q_04_job_windowed.py` (berjendela, GPU lock) | **5 / 5 lulus**, dua kali (`b00aaa0`, `d34c7fe`) | M1 klik 4-5 ms; M2 13,2-14,8 gambar/dtk, jeda terpanjang 115-127 ms; M3 Esc 12-22 ms, 0 perubahan hash; M4 Ctrl+Z kembali persis; M5 1 langkah undo |
| `s1_95_guards_blender.py` | 93 / 93 lulus | cek baru "Magic Overlap only"; tanpa wiring: 2 gagal |
| `f2_2_anti_stiff_blender.py` | 17 / 17 lulus | |
| `f2_9_magic_blender.py` | 11 / 11 lulus | |
| `fix_magic_ledger_blender.py` | 13 / 13 lulus | |
| `s1_40_magic_safe_blender.py` | 47 / 47 lulus | |
| `p0_invariants_blender.py -- --fps 24,30,60 --features idle,magic` | **245 lulus, 0 gagal, 16 expected red** (MOTION-04, RELIABILITY-08, SECONDARY-04), 0 XPASS | 173 dtk |
| ruff (`uv tool run --offline ruff check setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi`) | All checks passed | |
| Fast tier (`run_all.py --tier fast --skip-harness --jobs 1`, dengan ruff), 2698 dtk | **104 lulus, 1 gagal, 9 skipped**; expected red 57 cek di 6 temuan (ENG-01, MOTION-04, PERF-12, PRODUCT-04, RELIABILITY-08, SECONDARY-04) | Yang gagal: `s1_02_keyops_blender.py` K1e, cek **waktu** (1,738 dtk vs batas 1 dtk) saat 4-5 Blender lane lain jalan. `keyops.py` tidak disentuh lane ini. Diulang dua kali: 49/49 lulus, lalu K1c 1,013 dtk vs 1 dtk (cek waktu lagi). Batasnya tidak diubah. |

Tes milik fitur lain yang bergantung pada kode ini, semuanya hijau di fast tier malam ini: `fix_jobs` 15, `r2_ux` 162, `s1_05` 61, `s1_30` 48, `s1_80_song_range` 26, `s1_80_song_panel` 25, `s1_80_song_sound` 48, `s1_95_preview_clear` 26, `p0_invariants` (fast) 1110.

Tes lama milik fitur sendiri yang disesuaikan oleh lane (D-run-1, tidak ada cek keamanan data yang dilonggarkan): tabel di `Q-03.md` bagian 3 dan `Q-04.md` bagian 3.

## 4. Wiring UI

- `animate_sections._magic_removal`: **terpasang** di lane ini (`cf3232d`). Integrator tidak perlu menambah apa-apa.
- `activity.py`: tidak diubah (keputusan `"UNDO"` di bagian 1).
- Titik temu dengan lane lain: `magic._hair_steps` memakai `sway_spring.Part(..., sway_spring.PRESETS[feel], ...)`, melewati tulang `sway_spring.layer_bones(rig)` (Q-12) dan menipiskan key lewat `keyops.thin_owned_steps` (Q-06); urutan Q-13 (`chest` sebelum `hair`) ada di `magic._REBUILT`.

## 5. Catatan untuk Kyoushvi (apa yang dicoba di Blender)

1. **Idle yang hidup (Q-03):** buka karakter (misalnya Changli), tab **Animate** → bagian **Motion** → pilih **Idle** → klik **Make Idle** → tekan Space, putar minimal 10 detik. Lihat: berdiri bertumpu di satu kaki, tiap 4-8 detik pindah berat ke kaki sebelah, tarik napas lebih cepat dari hembus, kepala menoleh lembut saat berkedip, jari bergerak tipis.
2. **Satu napas (Q-03b):** selagi Idle ada, buka **Make it alive** → klik **Make Magic**. Di **Activity**: napas Magic dilewati karena Idle sudah bernapas. Urutan sebaliknya: **Clear Idle** → **Make Magic** → **Make Idle**; lalu **Undo Magic**: Idle tetap jalan.
3. **Magic pada lengan IK (Q-04):** key `hand_ik.L` di frame 1 dan 30, biarkan diam sampai frame 90, klik **Make Magic**. Tangan menyusul bahu ~3 frame dan melambat halus sebelum berhenti; key di Dope Sheet tidak bergeser.
4. **Progres dan Esc (Q-04a):** timeline 450-900 frame, klik **Make Magic**: status bar bawah menunjukkan persen dan tahap. Tekan **Esc** di tengah: berhenti, animasi persis seperti sebelum klik. Klik lagi sampai selesai, lalu **Ctrl+Z** sekali: Magic hilang semua.
5. **Undo Magic yang jujur:** di **Make it alive**, matikan semua kecuali **Overlap** → **Make Magic** → klik X (**Undo Magic**) di header. Popup kini menyebut "overlap: N keyframes" (dulu 0).
6. **Rambut ber-spring dan kedip (Q-04):** **Make Spring** di rambut dulu, lalu **Make Magic**: Activity menulis rambut dilewati karena sudah punya spring. Di Laevatain (PMX) kedip Magic memakai `Eye_Ha`, bukan mata tersenyum.

## 6. Masalah terbuka

- Batas yang sudah diketahui: saat Idle memindahkan berat badan, tangan IK (`IK_parent = Root`) diam di ruang dunia, jadi jarak tangan-bahu berubah (lihat tabel harness, kolom "Drift tangan IK"). Itu cakupan Q-02 / MOTION-05, bukan lane ini.
- **Jeda di jendela pada karakter asli (belum memenuhi "redraw ≥ 5 Hz" di semua langkah):**
  - Langkah terpanjang job ada di sub-generator `sway_spring.spring_steps` ("getting the colliders ready", milik G-spring / L-spring2, bukan file lane ini): **0,64-1,07 dtk** di Changli, Yvonne, Nanally, Laevatain (sintetis 0,28 dtk). Di jendela artinya satu jeda gambar sepanjang itu. Perlu dipecah di `sway_spring.py` (lane spring).
  - Di label Magic: `thinning hair keys` Changli 0,35 dtk (kode `keyops.thin_owned_steps`, Q-06: semua key berubah di langkah terakhir), `finishing` Nanally 0,26 dtk (kedip + set-up slider wajah; sengaja setelah yield terakhir agar Esc mengembalikan semuanya). Sintetis 900 frame: langkah Magic maks 0,097 dtk.
  - Cek berjendela M1-M5 hanya memakai karakter sintetis; cek berjendela di karakter asli belum ada.
- `s1_02_keyops_blender.py` K1c/K1e (batas waktu 1 dtk) merah saat beberapa Blender jalan bersamaan (1,013 / 1,738 dtk). Bukan kode lane ini; batas tidak diubah. Integrator: jalankan ulang saat laptop sepi.
- Batas waktu laptop dipakai bersama: semua waktu di sini diukur dengan 4-5 Blender lain jalan.
- Belum dicoba Kyoushvi di karakter asli berjendela (bagian 5).

## 7. Baris STATUS.md (disiapkan; integrator yang menulis di commit merge)

Tempel di bawah baris Q-24 (format tabel STATUS: ID | Fitur | Status | Bukti / catatan | Bug). Hitungan tes ditulis ulang integrator bila merge mengubahnya.

```
| Q-03 | Idle yang hidup: pose contrapposto (pinggul miring 4-6°, bahu berlawanan), pindah berat badan tiap 4-8 dtk, kepala menoleh ≥ 5° saat berkedip, napas tarik 40 % / hembus 60 %, gerak jari tipis, tidak berulang persis dalam 8 dtk, sama di 24/30/60 fps; satu napas per karakter (Idle dan Magic dalam urutan apa pun, Q-03b) | `built` | Baru 26 Nov 2026 (`specs/Q-03.md`, lane L-idle-magic; `q_03_idle_blender.py` 24 cek, sintetis): satu perpindahan pinggul ≥ 2 cm: 1,73 cm (total) → 6,69 cm di panggul / 5,57 cm di sendi pinggul; karakter asli read-only Changli 2,40, Yvonne 4,91, Nanally 4,25, Laevatain 3,61 cm; yaw kepala ≥ 5° 0 → 3 kali, selisih ke kedip ≤ 0,067 dtk; jarak pose ulang 0,00 → 2,27; tarik napas 53,5 → 40,0 %; napas/menit 24/30/60 fps selisih 0,14 %; Idle + Magic 2 → 1 lapisan napas; invariants idle/magic 24/30/60 fps 245 cek hijau. Batas: tangan IK diam di dunia saat berat pindah (jarak tangan-bahu berubah 2,8-4,1 cm, cakupan Q-02 / MOTION-05) | – |
| Q-04 | Magic sebagai polish nyata: overlap lengan IK dan FK + dada-leher-kepala dan Smooth Easing sebagai lapisan delta NLA `Animate Magic Motion` (key user tidak pernah digeser), kurva Copy Motion tetap pas ketukan; Make/Update Magic sebagai job dengan progres dan Esc; rambut yang sudah ber-spring dilewati; kedip lewat kontrol Blink semantik (PMX `Eye_Ha`, ARKit dua mata); popup Undo Magic menghitung lapisan motion | `built` | Baru 26 Nov 2026 (`specs/Q-04.md`, lane L-idle-magic; `q_04_magic_blender.py` 17, `q_04_job_blender.py` 16, `q_04_secondary_blender.py` 9 (+1 harness), `s1_95_guards_blender.py` 93, `q_04_job_windowed.py` 5/5 berjendela): lag tangan IK 0,00 → 3,01 frame @ 30 fps (0,1004 dtk di 24/30/60 fps), karakter asli 0,096-0,125 dtk dengan Undo Magic bit-identik; FK 0,19 → 2,12 frame dengan kurva user bit-identik; dansa 128 BPM puncak kecepatan ±1 frame; kecepatan jelang stop 1,00 → 0,25-0,32; job 900 frame: 1 langkah 28-41 dtk → 2770 langkah, langkah milik Magic ≤ 0,10 dtk; Esc di 7 fase 16-77 ms, 0 perubahan hash; berjendela (sintetis) 13,2-14,8 gambar/dtk, Esc 12-22 ms, 1 langkah undo; popup Undo Magic untuk Magic hanya-Overlap 0 → 3.246 keyframe (= yang dicabut). Belum: di karakter asli satu langkah "getting the colliders ready" (`sway_spring`, G-spring) 0,64-1,07 dtk dan langkah di label Magic 0,16-0,35 dtk (thinning Q-06, kedip + slider wajah), jadi jendela bisa tersendat sesaat; belum dicoba Kyoushvi | – |
```

## 8. Perintah cek ulang

```powershell
$B = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
# tes lane (sintetis) dan fast tier
python tools\kyoushvi\run_all.py --tier fast --skip-harness --jobs 1
# invariants idle/magic di 24/30/60 fps
& $B --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\p0_invariants_blender.py -- --fps 24,30,60 --features idle,magic
# karakter asli (read-only, tidak pernah disimpan); juga Yvonne, Nanally, Laevatain
& $B --background --factory-startup --python-exit-code 1 --python tools\kyoushvi\qa\q_03_idle.py -- --blend E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend
& $B --background --factory-startup --python-exit-code 1 --python tools\kyoushvi\qa\q_04_magic.py -- --blend E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend
& $B --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\q_04_secondary_blender.py
# berjendela, dengan GPU lock (mkdir E:\Keshii\Dev\wt\.gpu.lock, hapus sesudahnya)
$env:BLENDER_USER_CONFIG = "$env:TEMP\animate-windowed"
& $B --factory-startup --enable-event-simulate --python tests\kyoushvi\q_04_job_windowed.py -- out.json
```

# Handoff lane L-vmd (Q-27: VMD saja + kamera VMD)

Branch `ky/L-vmd`, worktree `E:/Keshii/Dev/wt/L-vmd`. Dibuat dari `kyoushvi/main` `5457358`, lalu `kyoushvi/main`
`5e088bf` (R8b) di-merge masuk (`2d27eb7`, tanpa konflik): lane siap `git merge --ff-only` setelah gerbang. Tidak
di-push. Spec: `specs/Q-27.md`. Ditulis 27 Nov 2026 (run Claude Opus, Kyoushvi tidur: semua pilihan = opsi yang
direkomendasikan, dicatat di bagian 8).

## 1. Commit lane (non-merge)
| Commit | Isi |
|---|---|
| `ebba170` wip(vmd) | `vmd_format.py` (pembaca VMD tanpa MMD Tools), `motion_import.py` (skeleton MMD, IK kaki, item library, kamera VMD), kait `copy_motion` / `shorts_ready` / `__init__`, alat ukur `qa/q27_vmd.py` |
| `59f5adc` wip(vmd) | Kontak telapak dari skeleton MMD (item `contacts`), ukuran telapak meluncur |
| `f4a31d3` feat(vmd) | Lengan MMD tetap FK, hanya kaki IK (`ik_limbs`), tes Q-27 |
| `0c32f9b` test(vmd) | `specs/Q-27.md`, cek kamera harness di 1 karakter, lint |
| `2d27eb7` merge | `kyoushvi/main` R8b masuk |

## 2. Yang dibangun
- **Import VMD Motion** (`kyoushvi.import_vmd`, job dengan progress dan Esc): VMD dibaca sendiri (`vmd_format.py`),
  skeleton MMD semi-standar dipose (pembatal 肩C/腰キャンセル, IK kaki dari 足ＩＫ/つま先ＩＫ, IK on/off dari properti),
  lalu ditempel lewat paste Pose & Motion Library (`copy_motion.apply_steps`) sebagai item motion: putaran dicocokkan
  lewat arah rest (lengan MMD 36,7° vs A-pose karakter), pinggul diskalakan panjang kaki, kontak tumit/ball dari skeleton
  MMD sehingga telapak menapak dipegang, kaki berakhir IK, lengan tetap FK, wajah ke face slider lewat nama MMD →
  pencocok wajah Copy Motion. fps scene tidak diubah (upstream memaksa 30 fps). Semua key milik fitur keyops `vmd`.
- **Clear VMD Motion** (`kyoushvi.clear_vmd`): bertanya dulu (jumlah key hilang/kembali, S1-95), lalu
  `keyops.clear_owned(rig, "vmd")`; frame akhir scene yang diperpanjang dikembalikan.
- **Import VMD Camera** (`kyoushvi.import_vmd_camera`): `Camera.vmd` → kamera baru **Animate VMD Camera** (sensor
  vertikal 24 mm, key setiap frame scene, potongan tidak di-blend) di skala dan tempat karakter; scene merekam lewatnya;
  kamera user tidak disentuh. Sama persis dengan impor MMD Tools.
- **Make Shot Ready** dengan kamera VMD: kamera tidak dipindah sama sekali (posisi, putaran, lensa, sensor), ukuran
  video dan MP4 ikut format, safe zone dihitung (wajah dan framing) dan disebut di catatan; Reframe tidak tersedia.
- **Clear VMD Camera** (`kyoushvi.clear_vmd_camera`): kamera VMD dihapus, kamera scene sebelumnya kembali.
- **MMD Tools**: terpasang di laptop Kyoushvi (extension `bl_ext.blender_org.mmd_tools` 4.5.13). Fitur Animate tidak
  membutuhkannya; tes memakainya hanya untuk membandingkan (pembaca, kamera) dan untuk angka "sebelum" (tombol upstream).
  Tidak ada unduhan.

## 3. Angka (NO BATIDÃO `Motion.vmd` + `Camera.vmd`, karakter harness read-only)
"Sebelum" = tombol upstream **Apply VMD Motion** (`utilites/vmd_motion.apply_vmd`, MMD Tools, skala 0,08) diukur sama
persis (`qa/q27_vmd.py --upstream`; upstream memaksa scene 30 fps). "Sesudah" = Animate, run tes harness
`q27_vmd_import_blender.py` di HEAD lane. Telapak meluncur = gerak menyamping tumit/ball karakter selama skeleton MMD
menapakkan titik yang sama (≤ 1 cm dari lantai, < 5 cm/dtk, ≥ 0,08 dtk).

| Karakter (game, fps) | Telapak meluncur sebelum → sesudah | Morph wajah sebelum → sesudah | Clear persis | Wajah keluar safe zone 9:16 (kamera VMD) |
|---|---|---|---|---|
| Changli (WuWa, 60) | gagal (`ValueError: keyframe_insert() path includes index`) → **1,07 cm** | gagal → **10/10** | ya | 93 dari 400 frame |
| Yvonne (Endfield, 60) | 4,38 → **1,38 cm** | 0/10 → **10/10** | ya | 379 dari 400 (run pertama) |
| Elyms (NTE, 24) | 3,15 → **1,63 cm** | 6/10 → **9/10** (`口角上げ` tanpa padanan) | ya | 308 dari 353 (run pertama) |
| Laevatain (PMX/Endfield, 60) | 6,60 → **2,67 cm** (di atas 2 cm) | 6/10 → **10/10** | ya | 159 dari 400 (run pertama) |

- Kriteria Q-27: telapak ≤ 2 cm di 3 karakter ✓ (Changli, Yvonne, Elyms); ≥ 80 % morph di 3 karakter ✓ (4 karakter).
- Skate klasik (Q-05, kepala DEF-foot, pita 1 cm): sumber NO BATIDÃO sendiri 16,5-18,7 cm (dance ber-slide),
  karakter 11,1-16,6 cm; dilaporkan, tidak dinilai.
- Arah lengan (sintetis): lengan atas mengikuti arah lengan MMD dalam 0,23-0,34° (24/30/60 fps); dengan lengan IK
  (versi pertama) 5,6-5,9°, karena itu lengan tetap FK.
- Kamera: NO BATIDÃO `Camera.vmd` vs impor MMD Tools: 0,000000 m, 0,00000°, 0,00000 mm lensa di 147 frame.
- Waktu impor: Changli 18,5 dtk, Yvonne 20,7, Elyms 12,2, Laevatain 19,2 (883/353 frame).

## 4. Tes (angka nyata)
- `python -m unittest tests/kyoushvi/q27_vmd_format_test.py`: **7 tes OK** (termasuk kesamaan dengan pembaca MMD Tools).
- `tests/kyoushvi/q27_vmd_import_blender.py`: sintetis + 1b **54 cek PASS** (`R27_SKIP_HARNESS=1`, 36-55 dtk); dengan
  harness di HEAD `2d27eb7` **58 cek PASS, 0 merah, 526 dtk** (serial; kamera hanya di karakter pertama).
- Regresi file yang disentuh: **18/18 hijau** (bagian 9).
- Lint: ruff bersih untuk file lane. Dua temuan lama di main (bukan lane ini): `rig_settings.py:195` E501,
  `sway_spring.py:1092` S112.
- Dicek ulang 27 Nov 2026 04:35 di HEAD `112ebd4` (kode sama dengan `2d27eb7`, hanya handoff ini yang beda), run
  lanjutan setelah henti kuota: `q27_vmd_format_test` **7 OK**, `q27_vmd_import_blender.py` dengan
  `R27_SKIP_HARNESS=1` **54 PASS, 0 merah, 31,4 dtk**, ruff (ruff 0.17.6 lewat `uv tool run`) bersih untuk 9 file lane.
  Fast tier penuh dengan harness tetap belum dijalankan di lane (gerbang integrator, bagian 9).

## 5. File di luar modul baru (untuk integrator)
- `copy_motion.py`: parameter opsional `feature` (default `"copy"`) di `apply_steps`, `apply_job`, `_prepare_body`,
  `_finish_steps`, `apply_face`, `_follow_jaw`, `clear_own`, `_thin_steps`; `ik_limbs` (default `("leg", "arm")`) di
  `apply_steps`/`apply_job`; `commit_extra` di `apply_job`. Perilaku Copy Motion/Apply tidak berubah (default sama).
- `pose_library.py`: `contact_plan(rig, names, kinds=("leg", "arm"))` / `ContactPlan(..., kinds)`.
- `shorts_ready.py`: `VMD` state, `shot_made` mengenali kamera VMD, cabang kamera VMD di `make_shot_ready` (tidak
  memindah, hanya ukuran/MP4 + catatan safe zone), `camera_state` → `VMD`, `draw_camera_state` satu baris, Reframe
  poll menolak.
- `kyoushvi/__init__.py`: part `motion_import` (register, unregister, judul "VMD motion & camera").

## 6. UI wiring (satu baris, integrator)
Di `setup_wizard/kyoushvi/animate_sections.py`, `KYOUSHVI_PT_AnimateMotion.draw`, setelah `draw_motion(self.layout,
context)`:
```python
        motion_import.draw_motion_import(self.layout, context)   # VMD dance + camera, Beta (Q-27)
```
dengan `motion_import` ditambahkan ke import `from setup_wizard.kyoushvi import ...` di modul itu. Tanpa baris ini
operatornya terdaftar tetapi tidak ada tombol di panel.

## 7. Baris STATUS.md (teks siap tempel)
```
| Q-27 | Dance MMD (VMD) dan kamera VMD (Beta): Import VMD Motion menempelkan dance VMD ke karakter Animate (WuWa/NTE/Endfield/PMX) lewat paste library (arah rest MMD, skala panjang kaki, telapak menapak dipegang, kaki IK, lengan FK, wajah ke slider), Clear persis; Import VMD Camera membuat kamera shot dari Camera.vmd yang tidak pernah dipindah Animate (S1-81), safe zone dilaporkan, MP4 lewat kamera itu. BVH/FBX `cut` | `built` | Baru 27 Nov 2026 (`specs/Q-27.md`, lane L-vmd; `q27_vmd_format_test.py` 7 tes, `q27_vmd_import_blender.py` 58 cek dengan harness, 54 sintetis; angka `qa/q27_vmd.py`, sebelum = tombol upstream Apply VMD Motion): NO BATIDÃO, telapak meluncur Changli/Yvonne/Elyms/Laevatain gagal/4,38/3,15/6,60 -> 1,07/1,38/1,63/2,67 cm (Laevatain di atas 2 cm), morph wajah gagal/0/6/6 -> 10/10/9/10 dari 10, Clear persis 4/4, kamera sama dengan MMD Tools (0 mm, 0°), wajah keluar safe zone 9:16 di 93/400 frame (Changli). Kyoushvi: "vmd saja, bvh tidak perlu", "ikut dibuat kamera vmd" |
```
Riwayat: `27 Nov 2026 — L-vmd (Q-27) merged: Import VMD Motion / VMD Camera (Beta) ...` (integrator mengisi commit).

## 8. Asumsi (Kyoushvi tidur, opsi yang direkomendasikan)
1. Skeleton MMD acuan = rata-rata 5 model MMD resmi di folder aset Kyoushvi (Kuro WuWa ×4, HSR ×1), dicatat sebagai
   konstanta posisi bone (bukan aset). Model MMD pembuat motion biasanya mengikuti pose rest ini.
2. Lengan tetap FK (seperti di MMD); hanya kaki IK. Limbs IK/FK Copy Motion tidak dipakai untuk VMD.
3. Wajah diukur sebagai "morph yang bergerak di VMD (bobot > 0,01) yang menemukan key karakter".
4. Telapak meluncur dinilai di tumit/ball (titik yang menyentuh lantai), bukan di pergelangan: kaki yang berputar di
   tumit menggeser pergelangan tanpa meluncur (pergelangan dilaporkan sebagai `ankle_slide_m`).
5. Safe zone kamera VMD: jumlah frame wajah keluar dilaporkan (kamera dance sengaja crop badan), framing penuh juga
   dihitung; tidak ada yang dipaksa.
6. Kamera VMD = objek kamera baru (bukan "Animate Shot Camera"), supaya kamera milik Kyoushvi tidak pernah diubah;
   Make Shot Ready memakainya apa adanya.
7. Bila dance lebih panjang dari scene, `frame_end` diperpanjang dan dikembalikan saat Clear (hanya bila masih sama).
8. Face slider dibuat bila karakter belum punya (sama seperti Copy Motion); tetap ada setelah Clear.

## 9. Gerbang / regresi
`python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only ...` di HEAD `2d27eb7` (main R8b sudah
masuk): **GREEN 694 dtk, 18 passed, 0 failed**: `p0_03_run_all_test` 10, `q27_vmd_format_test` 7,
`f0_6_branding` 18, `f1_4_animate_ui` 28, `p0_13_diagnostics` 29, `q22_shot_camera` 61, `q_05_retarget` 27,
`q_06_wiring` 24, `r2_ux` 162, `r5_copy_motion` 36, `s1_04_character` 86, `s1_50_copy_bulk` 28, `s1_80_song_panel` 25,
`s1_81_keep_camera` 76, `s1_95_guards` 93, `f1_3_shorts_ready` 42, `f1_3_shot_extras` 22, `q27_vmd_import` 54.
Belum dijalankan di lane ini: fast tier penuh dengan harness (gerbang integrator: tidak ada merah baru vs main; merah
lama s1_02 K1c/K1e beban CPU, s1_20 C1/C3 tetap milik L-spring2). `expected_red.json` tidak diubah.

## 10. Batas dan pertanyaan terbuka
- Laevatain 2,67 cm: kaki berputar di tumit yang dipegang paste (tumit diam 0,1 cm, ball bergeser) — perilaku paste
  Q-05 (`pose_library._stance_shift` memegang satu titik). Perbaikan di pass kontak = lane retarget, bukan lane ini.
- Mata VMD (`両目`/`目`) belum dipakai; morph tanpa padanan disebut di Activity.
- Ortho kamera MMD (jarang) tetap perspektif, jumlah frame-nya dicatat.
- Satu motion per karakter per Clear: Clear menghapus semua impor VMD di karakter itu.
- Tombol perlu wiring (bagian 6) sebelum Kyoushvi bisa mengklik.

## 11. Integrasi (27 Nov 2026, 06:00-07:20, integrator)

**Hasil: di-merge.** `kyoushvi/main` di-fast-forward dari `005a8f3` ke `5e1ba5b` (`git merge --ff-only ky/L-vmd`),
lalu commit `docs(status)` dengan hasil gate. Worktree `wt/L-vmd` dan branch `ky/L-vmd` dihapus setelahnya.

- `80ef715` merge `kyoushvi/main` `005a8f3` (L-alpha Q-25, L-dance Q-02) ke `ky/L-vmd`: tanpa konflik, tidak ada file
  yang diubah kedua sisi; `expected_red.json` = versi main (lane tidak mengubahnya, tidak ada baris yang jadi hijau).
  Dokumen integrator di commit itu: baris STATUS.md Q-27 (`built`, teks bagian 7 plus kolom Bug `–` dan daftar
  **Belum**), `Jumlah:` 73 -> 74 baris (`built` 58 -> 59, `accepted` 2 dari 71 -> 2 dari 72), baris Riwayat; baris tes
  Q-27 di CLAUDE.md; bagian Q-27 di UNTUK-KYOUSHVI.md Fase 2 (Coba 1-4, langkah dari catatan lane).
- `5e1ba5b` wiring UI (bagian 6): `animate_sections.py` mengimpor `motion_import` dan
  `KYOUSHVI_PT_AnimateMotion.draw` memanggil `motion_import.draw_motion_import` setelah `draw_motion`. Tidak perlu hook
  di `animate_ui.py` atau `kyoushvi/__init__.py` (part `motion_import` sudah didaftarkan lane).
- Gate di HEAD `5e1ba5b` (fast tier dengan harness, `--jobs 1`, `--require-lint`, opsi sama di semua panggilan):
  - render, di bawah GPU lock (diambil 06:10, dilepas 06:18): 10/10 lulus (`f1_2`, `f1_3_shorts_ready`,
    `f1_3_shot_extras`, `f3_4`, `p0_journey` 19, `q27_vmd_import` 58 dengan harness 394 dtk, `q_20_look` 35,
    `q_25_alpha` 30, `s1_80_song_sound` 50, `s1_90` 48).
  - 111 item lain termasuk ruff (06:18-07:14, 3323 dtk): 110 lulus, 1 merah, 60 cek expected red dalam 9 temuan (sama
    dengan main), 0 XPASS. `q27_vmd_format_test` 7 OK, `s1_95_guards` 93/93, `r2_ux` 162/162, `f1_4_animate_ui`
    28/28, `s1_81_keep_camera` 76/76, `q_05_retarget` 39/39 (MOTION-15 XFAIL), `s1_50_copy_bulk` 31/31,
    `p0_invariants` 1112, `s1_02_keyops` 49/49, `s1_20` 26/26 (C1 XFAIL PERF-01), `r5_copy_motion` 43/43,
    `s1_60_ragdoll_clear` 86/86.
  - Merah: ruff, 2 temuan sama persis dengan main `005a8f3` (`rig_settings.py:195` E501, `sway_spring.py:1160` S112;
    file yang tidak diubah lane). Cek waktu yang biasa goyah karena beban (s1_20 C3, s1_02 K1c/K1e) lulus di gate, jadi
    tidak perlu dijalankan ulang sendirian.
  - Tidak ada merah baru dibanding main (aturan gerbang 26 Nov 17:35; acuan main = gate L-dance di `cf9afee`, kode
    sama dengan `005a8f3`). `pre_merge.ps1 -Merge` tidak dipakai karena gate-nya merah oleh ruff (juga merah di main);
    fast-forward dengan tangan seperti merge sebelumnya.
- Log dan ringkasan JSON: `E:/Keshii/Dev/wt/_logs/L-vmd-gate/` (`gate.log`, `gate_render.json`, `gate_other.json`).
- Asumsi integrator: permintaan "jika sudah 75" dibaca sebagai syarat mulai run ini, bukan perubahan isi tugas.
- Masih terbuka (tidak berubah oleh merge): bone mata VMD belum jadi arah lirik; kaki Laevatain 2,67 cm (pass kontak
  paste Q-05, lane retarget); `KYOUSHVI_OT_ClearVMDCamera.poll` membaca `context.scene.objects` sedangkan
  `clear_camera()` membersihkan kamera VMD di semua scene (hanya berarti untuk file multi-scene); cek di Blender
  berjendela (kotak VMD di section Motion, file browser dengan Start Frame/Face/Hair & cloth again) belum dilakukan.

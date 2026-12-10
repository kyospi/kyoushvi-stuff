# Handoff lane L-look (Q-24)

Branch `ky/L-look` (dari `kyoushvi/main` 14f637c; merge ke `kyoushvi/main` 0a87d46 bersih menurut
`git merge-tree`), worktree `E:/Keshii/Dev/wt/L-look`. Tidak di-push.
Spec: `specs/Q-24.md`. Temuan: SETUP-12, SETUP-15.

## Selesai
- **Viewport = render (SETUP-12)**: di Full look, setiap 3D view yang menampilkan scene dengan compositor game
  (`look.game_compositor`: compositing nyala dan pohonnya berbuat lebih dari meneruskan render) memakai viewport
  compositor **Camera**; Fast preview mematikannya (**Disabled**, hemat GPU 4 GB). View yang diset user ke Always
  dibiarkan; pilihan user di antara dua switch juga dibiarkan. Mengikuti switch lewat `depsgraph_update_post`
  (switch menulis `ky_perf_enabled` dari Python, message bus tidak melaporkannya: 0 notifikasi, diukur), saat file
  dibuka (`load_post`), dan setelah Set Up Character (`look.apply_changed`, sudah dipanggil `hooks.py`). Glare tidak
  ditambahkan: ΔE sudah di bawah 2 tanpa itu.
- **Tint (SETUP-15 langkah pertama)**: slider Brightness kini bernama **Tint**, 0–1,3 (dulu sampai 3). Identifier
  `ky_look_brightness` tetap. File lama di atas 1,3 diturunkan ke 1,3 saat dibuka (langkah migrasi `look tint`,
  satu baris Activity, sekali saja). Preset Studio 1,3 (dalam batas).
- **Arah cahaya NTE**: tombol **Use Light Direction** muncul di Look → Light bila shader karakter bisa menerima arah
  cahaya tetapi kabelnya lepas (Nanally). Sekali klik (Ctrl+Z membatalkan) menyambungkan kembali kabel shader itu
  sendiri: objek `Light Direction` (dibuat dengan rotasi YH Shader bila setup menghapusnya), nama atribut `FM/FR/LR`,
  Object Info vektor wajah di grup Light Vectors, Face Factor (SDF) ke mix terang/bayangan wajah. File lama tidak
  berubah sampai tombol diklik. Setelah itu Front/Left/Right/Back memutar cahaya NTE lewat `shot_extras`.
- **Rim NTE**: Mix Add di grup shader bersama: `smoothstep(0,8..0,97; 1 − N·V) × clamp(−L·V) × Rim × warna cahaya`
  (tanpa Shader-to-RGB). Slider **Rim** 0–2 (default 1) muncul bila ada rim; Reset Look mengembalikannya ke 1/putih.

## Metrik (sebelum = perilaku `kyoushvi/main`, diukur di run yang sama)
| Ukuran | Sebelum | Sesudah | Target |
|---|---|---|---|
| Changli: viewport vs F12, mean ΔE00 | 4,19 | 0,98 | < 2 |
| Yvonne: viewport vs F12, mean ΔE00 | 1,39 | 1,03 | < 2 |
| Nanally: viewport vs F12, mean ΔE00 | 3,84 | 0,33 | < 2 |
| Nanally: Left vs Right berbeda, % piksel wajah | 0 % (Left/Right ditolak) | 88,0 % | > 20 % |
| Nanally: rim Back, % piksel siluet | 0 % (Back ditolak) | 35,8 % | ≥ 3 % |
| Nanally: Front setelah Use Light Direction vs setup, mean ΔE00 wajah / siluet | - | 0,34 / 0,10 | < 2 |
| Batas slider Brightness/Tint | 3,0 | 1,3 | ±1,3 |

Alat ukur: `tools/kyoushvi/qa/q24_look.py` (CIEDE2000, diuji dengan 11 pasangan Sharma dkk. 2005). Endfield
(fakta, bukan kriteria): Left vs Right 35,6 % siluet (sudah jalan sejak F1.3), rim Back 0,96 % siluet.

## Tes
- `q24_look_blender.py` (40 cek, run_all), `q_24_look_metrics_test.py` (unittest, jalan ulang di Python Blender),
  `q24_light_harness_blender.py` (9 cek, Nanally + fakta Yvonne, merender: run_all tanpa `--skip-harness`, pegang
  GPU lock), `q24_viewport_windowed.py` (berjendela, di luar run_all, per karakter; Changli/Yvonne/Nanally 7/7).
- Hijau: `run_all.py --only q24_* --only q_24_* --only r1_revision_blender.py --only s1_12_shader_look_blender.py
  --only test_p0_metrics.py`. Invariants harness tidak punya skenario Look (Look tidak menulis keyframe).

## Tes yang diubah (D-run-1, commit `test(...)` sendiri: 51331d1)
- `tests/kyoushvi/r1_revision_blender.py` R1.5: tes mengatur Brightness 2,0 dan mengharapkan 2,0 di node ambient
  WuWa; kini Tint 1,2 dan mengharapkan 1,2. Alasan: ROADMAP Q-24 membatasi slider di 1,3 (nilai 2,0 ditahan di 1,3).
  Pengecekan lain R1.5 (preset, warna, glow mata, Reset Look) tidak diubah.
- Entri `expected_red.json`: tidak ada yang dihapus atau ditambah (entri ENG-01 untuk `look.PRESETS` di
  `r1_revision_blender.py` tetap: tes itu masih mengalikan preset sendiri).

## UI wiring
Tidak perlu baris baru. `look.draw` sudah digambar `animate_ui.py` (Look); tombol Use Light Direction dan slider Rim
ada di dalam `look.draw`; operator baru `kyoushvi.use_light_direction` dan handler didaftarkan oleh `look.register()`
yang sudah ada; `hooks.py` sudah memanggil `look.apply_changed` setelah setup (kini ikut menyalakan viewport
compositor).

## Yang perlu dicoba Kyoushvi
1. Buka Changli, Full look, camera view (Numpad 0), shading Rendered: warna dan bloom kini sama dengan F12. Klik
   Fast preview: efek compositor hilang dari viewport (lebih ringan), Full look: kembali.
2. Nanally: Character → Look → Light → **Use Light Direction**, lalu Left / Right / Back. Sisi bayangan wajah pindah;
   Back memberi garis terang di tepi rambut. Geser **Rim** (0 = mati, 2 = kuat). Ctrl+Z membatalkan tombol itu.
3. File lama dengan Brightness > 1,3: dibuka → Tint 1,3, satu baris di Activity.
4. Cek fps di Full look camera view dengan compositor nyala (RTX 3050): bila terasa berat, Fast preview mematikannya.

## Masalah terbuka
- **Rim Endfield**: Back di Yvonne hanya 0,96 % siluet. AKE punya rim sendiri (`Use Rimlimitation?`,
  `Reverse Rimlimitation`, `Rim_DirLightAtten`, `fresnelInsideColor/fresnelOutsideColor`, `ToonfresnelPow`; wajah
  `Rim_Color`) yang belum disetir oleh preset Back. Sisa: ukur input mana yang membuat rim mengikuti arah `Light`, lalu
  setir lewat Look (sasaran ≥ 3 % seperti NTE).
- **Warna cahaya Endfield** (Night/Warm) tetap tint tekstur rata: input `dirLight_lightColor` /
  `AmbientLightColorTint` AKE diukur 0 % perubahan (R1.5). Tidak diubah di lane ini.
- Rim NTE default 1 cukup kuat pada rambut hitam Nanally (putih tegas di tepi helai); turunkan Rim bila terlalu terang.
- Cek SETUP-12 "Eye Glow 3 mengubah ≥ 3 % piksel wajah" bukan kriteria ROADMAP Q-24 dan tidak diukur di lane ini.
- Undo Use Light Direction mengandalkan `bl_options UNDO` (tidak bisa diuji headless).

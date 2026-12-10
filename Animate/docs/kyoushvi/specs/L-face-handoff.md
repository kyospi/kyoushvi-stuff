# Handoff lane L-face (Q-16)

Branch `ky/L-face` (dari `kyoushvi/main` f8eef99), worktree `E:/Keshii/Dev/wt/L-face`. Tidak di-push.
Spec: `specs/Q-16.md`.

## Selesai
- **Kontrol wajah semantik per game** (`character_profile.FACE_CONTROLS`): Blink, Wink left/right, Happy eyes ^ ^,
  Wide eyes, Half-closed eyes, Angry eyes, Sad eyes, Brows up/down, Angry brows, Worried brows, Happy brows, Look
  up/down/left/right, Surprised mouth, ditambah 8 ekspresi mulut yang sudah ada = 23–25 kontrol per karakter game
  (Laevatain PMX 18: tanpa sad eyes dan tanpa look key, matanya digerakkan tulang). Kandidat per game (WuWa,
  Endfield, NTE, lalu MMD/VRoid/ARKit), arti setiap key **diukur** di karakter harness (ke mana vertex-nya bergerak),
  kiri = kiri karakter.
- **8 ekspresi satu wajah penuh** (Happy, Laugh, Sad, Angry, Surprised, Smug, Wink, Sleepy), tombol + Amount + Key
  di kotak **Face**, key user sendiri, klik lagi = mati, tombol menyala sesuai wajah, fallback (setengah kedip untuk
  mata setengah tertutup). 8/8 di Changli, Yvonne, Nanally, Mint; Laevatain 8/8 (minimal 7 diminta).
- **Make Eyes** (kotak **Eyes**): Auto blink (per menit, default 17), Eye darts, **Look at Free | Camera | Object**
  lewat kontrol mata karakter yang diprobe (WuWa EyeTracker, NTE CTRL-Eye-Aim, Endfield/PMX Eye-Track-Master),
  semua dalam detik, key jarang, job dengan Esc, Update menyala bila pengaturan/rentang/fps berubah, Clear Eyes
  bertanya dulu dan mengembalikan key user persis. Kedip user dan kedip Magic tidak pernah ditimpa.
- **Face controls (n)**: daftar lipat semua kontrol dengan nama biasa di atas slider karakter itu sendiri.
- **Tooltip konsonan jujur** (F V, CH SH, L TH, S T K = "approximation") + **key bibir asli** bila ada: W Q
  `mouthPucker`, CH SH `mouthFunnel` (NTE), F V `mouthRollLower`, M B P `mouthClose` / lip rolls. Ekspresi mulut
  tetap didahulukan (Pout Mint tetap `mouthPucker`, W Q Mint lalu memakai `mouthFunnel`).
- **Copy Motion antar game menurut arti**: `mouth_shapes.expressions_for` kini juga mengembalikan kontrol semantik,
  jadi `copy_motion.face_map` yang ada mencocokkan alis, bentuk mata, wink, mulut terkejut tanpa perubahan di
  `copy_motion.py`.

## Metrik (sebelum = `kyoushvi/main` f8eef99, `tools/kyoushvi/qa/q16_face.py --root <main>`; sesudah = worktree ini)
| Ukuran | Sebelum | Sesudah | Target |
|---|---|---|---|
| Copy Motion Changli → Nanally, semua kontrol WuWa dianimasikan: kontrol tidak cocok | 11 (5 alis, 5 bentuk mata, mulut terkejut) | 0 | ≤ 1 |
| Look at Camera, Yvonne (Endfield, bola mata): selisih rata-rata / maks | 13,7° / 21,8° (tidak ada fitur) | 0,42° / 1,19° | ≤ 1,5° / ≤ 3° |
| Look at Camera, Changli (WuWa, EyeTracker) | 13,4° / 21,4° | 0,13° / 0,25° | ≤ 1,5° / ≤ 3° |
| Look at Camera, Nanally (NTE, CTRL-Eye-Aim) | 13,7° / 21,7° | 0,07° / 0,19° | ≤ 1,5° / ≤ 3° |
| Kedip per menit (Changli, 60 dtk, slider 17) | 0 (hanya di Magic) | 15,0 | 10–30, ±25 % slider |
| Lama satu kedip | – | 0,233 dtk, menutup lebih cepat | 0,1–0,4 dtk |
| Eye darts per menit / ukuran / lama (Changli) | 0 | 36 / 1,8–5,6° / 0,033 dtk | 20–75 / 1–6° / ≤ 0,05 dtk |
| Ekspresi satu wajah penuh per karakter | 0 | 8 (Changli, Yvonne, Nanally, Mint, Laevatain) | 8 |
| Kontrol wajah bermakna (mata/alis/arah, tanpa mulut) | 0 | 17/17 (game), 12 (PMX) | ~24 dengan mulut |
| Sintetis 24/30/60 fps: kedip/menit, dart, Look at | – | 20,0–20,1/menit; 35 dart/menit, 3,5–5,6°, 0,033–0,042 dtk (1 frame); 0,06° rata-rata, 0,12° maks | lihat spec |

## Tes yang diubah (D-run-1, commit `test(...)` sendiri)
- `tests/kyoushvi/r4_mouth_blender.py`, cek "R4 tooltip says what the shape is for ...": dulu menuntut tooltip L TH
  berisi `tongue up`; kini menuntut `approximation`, **tanpa** `tongue up`, dan tetap `A 45%` + `E 25%`. Alasan:
  Q-16 / SECONDARY-16 mengganti tooltip yang menjanjikan lidah (tidak ada key game yang menggerakkan lidah).
- Entri `expected_red.json`: tidak ada yang dihapus atau ditambah (tidak ada entri wajah).

## UI wiring (untuk integrator / G-ui, G-core)
1. `setup_wizard/kyoushvi/__init__.py`: di daftar register setelah `("mouth_shapes", "register"),` tambahkan
   `("face_semantic", "register"),  # face expressions, Eyes, face controls (Q-16)`; di `_UNREGISTER` tambahkan
   `"face_semantic"` sebelum `"mouth_shapes"`; di `TITLES` tambahkan `"face_semantic": "Face expressions & eyes"`.
2. `setup_wizard/kyoushvi/animate_sections.py` `draw_face`: tepat setelah `mouth_shapes.draw(layout, context, rig)`
   tambahkan `face_semantic.draw(layout, context, rig)` (dan `face_semantic` di import modul itu). Menggambar kotak
   Face, kotak Eyes dan lipatan Face controls.
3. Opsional (G-core, `results.py`): `MAKERS["kyoushvi.make_eyes"]` / `CLEARERS["kyoushvi.clear_eyes"]` tidak perlu:
   Eyes menyimpan catatannya sendiri (`rig["ky_face_eyes"]`) dan menyalakan Update sendiri.
4. Opsional (G-tools, `tools/kyoushvi/qa/invariants.py`): fitur `"eyes"` bisa masuk `FEATURES` dengan definisi yang
   sama seperti di `tests/kyoushvi/q16_face_semantic_blender.py` (Make/Update/Clear di 24/30/60 + reload).
5. Opsional (G-magic): Magic memakai `magic.BLINK_KEYS`; di PMX itu `Eye_WinkB` (mata tersenyum, diukur), bukan
   kedip (`Eye_Ha`). Sebaiknya `face_semantic.controls(rig).get("BLINK")`.
Sampai baris 1–2 dipasang, tes dan alat ukur memanggil `face_semantic.register()` sendiri.

## Review pack
- Contact sheet per game (shader asli dari file harness, kamera 85 mm 0,6 m di depan mata, nama tercetak di tiap
  sel; sel pertama wajah netral, lalu kontrol, lalu ekspresi `= ...`): `specs/q16-review/q16_Changli.jpg` (WuWa, 32
  sel), `q16_Yvonne.jpg` (Endfield, 33), `q16_Nanally.jpg` (NTE, 34), `q16_Laevatain.jpg` (PMX di rig Endfield, 27;
  mulutnya tertutup masker), indeks di `q16_sheets.json`. Dibuat ulang dengan `tools/kyoushvi/qa/q16_contact_sheet.py`
  (ambil GPU lock dulu; ±1 menit untuk 4 karakter).

## Yang perlu dicoba Kyoushvi
1. Buka contact sheet per game: apakah setiap kontrol dan ekspresi terlihat sesuai namanya (terutama Happy brows
   Endfield yang menurunkan alis, Half-closed eyes Endfield = `eye_disdain_a`, Happy eyes PMX = `Eye_WinkB`)?
   Tanda tangan = kriteria Q-16.
2. Changli: Face & mouth → Face → klik Happy, pindah frame, Surprised, Angry (Key on): tiga ekspresi ter-key; klik
   yang menyala = mati.
3. Eyes: Auto blink + Eye darts → Make Eyes → putar timeline: mata berkedip ±17 kali/menit dan melirik kecil.
4. Look at: Camera → Make Eyes, gerakkan kamera dan putar badan: mata tetap ke kamera. Coba juga Object (Empty).
5. Clear Eyes (X): popup menyebut jumlah key; key gaze/kedip buatan sendiri kembali.
6. Copy Motion dari karakter WuWa ke NTE dengan alis dan mata yang dianimasikan: alis/mata ikut.
7. Tombol mulut W Q / CH SH di NTE (kini `mouthPucker` / `mouthFunnel`): lebih mirip chart mulut?

## Sebagian / belum
- **Tanda tangan contact sheet** oleh Kyoushvi (kriteria Q-16 pertama): butuh Kyoushvi.
- UI belum terpasang di panel (baris wiring 1–2 di file lane lain).
- Kontrol per sisi untuk bentuk mata/alis dan varian per mata WuWa (`E_Anger.L`, `Pupil_*.L`) hanya dicocokkan Copy
  Motion lewat nama yang sama, bukan lewat arti.
- Look at memutar mata saja (kepala tidak); target lebih dari 25° di luar jangkauan mata ditahan di batas.
- Rig tanpa kontrol mata yang dikenal (`EyeTracker`, `CTRL-Eye-Aim`, `Eye-Track-Master`) dan tanpa look key (mis. Hero
  harness, Rigify murni dengan `eye.L/R` + `eyes`): Eye darts dan Look at dilewati dengan alasan; kedip tetap jalan.
- Playblast 3 dtk belum dirender (lihat daftar `playblast` di laporan lane).

## Tes lain yang dijalankan
- `run_all.py --tier full --jobs 1` untuk `q16_face_semantic_test`, `s1_71_*`, `test_p0_metrics`, `s1_70_*`, `s1_95_*`,
  `r2_lipsync`, `r4_mouth`, `r5_copy_motion`, `r5_eyes`, `s1_50_copy_bulk`: 12 hijau, 1 merah = `s1_50_copy_bulk`
  cek MOTION-15 "3600 frame dalam 30 dtk": 42,2 dtk di lane ini, **45,8 dtk di `kyoushvi/main` yang sama** (diukur
  berturut-turut di mesin yang sama, 4 agent berjalan): bukan regresi lane ini (FIX.md: MOTION-15 sebagian).
- `q16_face_semantic_blender.py` langsung (dengan karakter harness): 184 cek hijau.
- Harness invariant `p0_invariants_blender.py -- --fps 24,30,60 --features face,copy,lipsync --no-outcomes
  --no-scenarios`: 231 cek hijau, 0 merah. Eyes sendiri: Make/Update/Clear di 24/30/60 + reload di 30 (di tes Q-16).

## Masalah terbuka
- Endfield `brow_happy_m_*` menurunkan alis 7,7 mm (diukur): mungkin memang gaya "happy" Endfield; Kyoushvi menilai di
  contact sheet.
- `tests/kyoushvi/data/q16_face_keys.json` berisi nama shape key 7 karakter harness (bukan aset); diperbarui bila
  karakter harness berganti.

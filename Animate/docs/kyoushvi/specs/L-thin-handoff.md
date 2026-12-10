# Handoff lane L-thin (Q-06: penipisan key yang mengikuti kurva Bezier Blender)

Tanggal: 21 Nov 2026. Branch `ky/L-thin` (lokal, tidak di-push), sudah di-merge dengan `kyoushvi/main` @ feb505a.
Spec: `specs/Q-06.md` (status `built`). Temuan: PERF-12, MOTION-08. Keputusan: D-5 (key jarang dan bisa diedit,
key setiap frame sebagai pilihan), D-6 (30 fps bawaan).

## 1. Yang selesai

- **`keyops.thin_owned(owner, feature, ...)`** dan **`keyops.thin_fcurves(curves, ...)`**, plus versi job
  `thin_owned_steps` / `thin_fcurves_steps` (satu `yield` per grup, key baru berubah setelah `yield` terakhir; Esc di
  tengah = tidak ada yang berubah, action sementara terhapus). Hasilnya `Thinned(keys_before, keys_after, curves,
  groups, worst, skipped, seconds)`.
- Galat yang dibatasi adalah galat **kurva yang benar-benar dievaluasi Blender setelah key dihapus**: handle setiap
  kandidat dihitung Blender sendiri di action sementara (Auto Clamped + Continuous Acceleration tidak ditiru), lalu
  kurvanya dievaluasi numpy dengan rumus `fcurve_eval_keyframes` (termasuk `correct_bezpart`). Diukur di setiap
  seperempat frame plus margin lengkung, terhadap 0,99 x toleransi. Tes mengukur ulang dari `FCurve.evaluate` dan
  pose yang dievaluasi, setiap 1/8 frame.
- Rotasi: sudut antara dua rotasi (quaternion; Euler di urutan bone/objeknya; axis-angle, sumbu nol = identitas).
  Keempat kanal quaternion satu bone selalu berbagi frame. Lokasi: jarak dalam mm dunia (skala dunia armature untuk
  bone; skala pose bone induk diabaikan, dicatat). Skala, custom property, shape key: hanya dengan `tol_scale` /
  `tol_value` (default: tidak disentuh).
- Yang boleh hilang hanya key Bezier dengan kedua handle Auto Clamped, tipe Keyframe/Generated, di dalam deret >= 3
  key yang berjarak tepat 1 frame; ujung deret tetap. Key lain (Constant, Linear, Vector, Free, Aligned, Auto,
  Breakdown, ...) dan key di luar deret tetap bit demi bit; key penjaga di ujung deret menahan efek smoothing handle.
  Cek akhir: handle kurva nyata harus sama bit demi bit dengan kurva sementara, dan `FCurve.evaluate` sama dengan
  model; kalau tidak, grup dikembalikan persis ("post-check").
- Ledger tidak diubah: key yang dihapus menjadi "lubang" fitur, jadi Clear dan Update tetap persis.
- **Perbaikan terpisah `fix(keyops)`** (799f328): kolom ledger yang berisi 0.0 dan -0.0 tidak lagi kehilangan tanda
  (dulu fingerprint beda setelah fitur lain menulis lalu dibersihkan). Format ledger tetap schema 2, tanpa `migrate`.
  **`perf(keyops)`** (764e157): cek tanda nol dibandingkan sebagai byte, bukan satu panggilan Python per key; tanpa
  itu `s1_02_keyops_blender` K1c/K1e melewati batas 1 s (1,383 / 1,073 s; sekarang 0,885 / 0,854 s, main 0,828 /
  0,829 s).
- Alat ukur redraw Graph Editor berjendela: `tools/kyoushvi/qa/q_06_redraw_windowed.py` (PERF-12 verify, bagian 3).
- Dicoba dan dibuang di lane ini: aturan "deret yang hampir masuk batas tumbuh dari ujungnya" (wip sesi sebelumnya,
  `THIN_GROW_LIMIT`): diukur 92.796 key (5,664x) dan 10,0-10,7 s, lawan 90.016 key (5,839x) dan 6,75-6,81 s tanpa
  aturan itu. Tidak di-commit (spec 4.5).

Commit lane (urut): `e035921 test(qa)`, `15b82e5 docs(spec)`, `799f328 fix(keyops)`, `468bf8d feat(keyops)`,
`3bc337e test(qa)`, merge `kyoushvi/main` (1b18e8d), `764e157 perf(keyops)`, `0bb9783 test(keyops)`,
`425736a test(qa)` (redraw berjendela), lalu `docs(spec)` (spec ini dan handoff).

## 2. Sebagian / belum

- Belum ada tombol yang memanggil penipis: pemanggilnya modul lane lain (bagian 5). Sampai dipasang, Kyoushvi tidak
  melihat perubahan apa pun di UI.
- **PERF-12 verify di Changli: terpenuhi dengan Collide with Body mati (5,654x, < 0,3°), tidak dengan Collide nyala
  (bawaan panel): 2,303x.** Penyebabnya di bake spring, bukan di penipis: dengan Collide nyala rotasi rambut bergetar
  dari frame ke frame (bagian 7). Deviasi tetap < 0,3° di keduanya. Sisanya milik lane spring.
- 24 fps: 4,01x (di bawah band 5-10x yang diukur di 30 fps; dilaporkan apa adanya, gerak uji tidak disetel).
- Waktu 8 s hanya diukur di laptop ini saat dipakai lane lain (median 6,80 s run spring saja; 9,37 s di run tes penuh
  bersamaan agent lain). Median di mesin sepi belum diukur.

## 3. Angka (sebelum -> sesudah; laptop ini, Blender 5.2.3, tier fast)

Sebelum = `kyoushvi/main` (tanpa penipis): semua key setiap frame, rasio 1,0.

| Kasus | Sebelum | Sesudah | Target |
|---|---|---|---|
| Spring 146 bone, 900 frame, 30 fps | 525.600 key | 90.016 key, **5,839x**; 0,29649° di frame, 0,29672° antar frame (1/8), pose 0,29649°; 32-391 key per bone (median 87) | >= 5x, < 0,3° |
| Aturan garis lurus `lipsync._thin` 0,3° (pembanding audit) | - | 132.560 key (3,97x), kurva Blender menyimpang 1,2018° | Q-06 lebih sedikit key dan < 0,3° |
| Waktu menipiskan (30 fps) | - | 6,75 / 6,80 / 6,81 s (median 6,80 s); 9,37 s saat 4 agent jalan | <= 8 s mesin sepi (tier fast: 16 s) |
| Sebagai job | - | 147 langkah, perencanaan terpanjang 0,066-0,104 s, langkah tulis 0,381-0,532 s, hasil sama; Esc di tengah: fingerprint sama, 0 action tersisa | <= 0,25 s / <= 1 s |
| Panggilan kedua | - | 0 key dihapus | <= 1 % |
| Ukuran .blend spring 30 fps | 7.642.990 B | 2.119.642 B | dibandingkan |
| Spring 30 fps, Auto Smoothing NONE (Preferences) | 525.600 key, 7.740.739 B | 101.844 key (5,161x); 0,29661° / 0,29674°; 9,42 s; 2.348.528 B; panggilan kedua 12 key (0,01 %) | >= 5x, < 0,3°, <= 16 s |
| Spring 24 fps | 525.600 | 131.084 (4,010x), 0,29620° / 0,29663° | < 0,3° (rasio dilaporkan) |
| Spring 60 fps | 525.600 | 36.300 (14,479x), 0,29612° / 0,29678°; 9-172 key per bone (median 9) | < 0,3° (rasio dilaporkan) |
| Dance Copy Motion 240 frame, tol 0,5° | 1,0 key/frame | **0,1530** key/frame (bergerak 0,1668), 51.136 -> 8.009 key; quaternion 0,49354°, Euler 0,44057°, lokasi 0,463 mm | <= 0,25; < 0,5° / 0,5 mm |
| Dance, tol 0,3° (D-5) | 1,0 | 0,1754 key/frame (bergerak 0,1915); 0,29682° / 0,29074° | <= 0,25; < 0,3° |
| Ledger 30 / 24 / 60 fps | 5.096 / 4.088 / 10.136 | 1.372 / 1.400 / 1.368; semua cek persis ya (Clear, dua urutan Clear, Update + Clear, sebagian 61-120, tanda nol) | fingerprint sama |
| File lama (ledger pengemas lama) 30/24/60 | - | Clear setelah tipis = Clear tanpa tipis; tipis + Update + Clear = Clear tanpa tipis | persis |
| Kurva polos (`thin_fcurves`) | - | quaternion 960->280 (0,287°), Euler 720->195 (0,296°), axis-angle 960->320 (0,291°), lokasi 720->339 (0,477 mm); skala/custom/shape key default tidak disentuh; dengan tol: skala 720->186 (0,000965), custom 240->30 (0,0092), shape key 240->33 (0,0094); key khusus bit-identik, kurva di sekitarnya 0,0 | < toleransi |
| `s1_02_keyops_blender` K1c / K1e | 0,828 / 0,829 s | 0,885 / 0,854 s | < 1 s |
| Changli (harness, 60 fps), walk 35 langkah, Make Spring 900 frame, Collide **mati** | 525.600 key | 92.956 key, **5,654x**; 0,29677° di frame, 0,29686° antar frame, pose 0,29677°; 8,08 s; .blend 45.011.767 -> 40.144.857 B (tekstur mendominasi) | >= 5x, < 0,3° |
| Changli, Collide **nyala** (bawaan panel) | 525.600 key | 228.176 key (2,303x); 0,29636° / 0,29816°; 9,95 s; .blend 44.930.334 -> 41.900.017 B | dilaporkan (bake bergetar, bagian 7) |
| Redraw Graph Editor, Changli Collide mati (PERF-12 verify) | 542.193 key: kurva 127,2 ms per redraw (125-184 ms), satu putaran event loop 137,0 ms | 109.549 key: kurva 46,4 ms (43,8-47,0 ms), putaran 56,0 ms: **2,74x lebih cepat** | dibandingkan |

Perintah: `python tools/kyoushvi/run_all.py --only "q_06*" --skip-harness` (sintetis, +-5 menit) atau tanpa
`--skip-harness` (ikut Changli, `R206_SKIP_HARNESS=1` = tanpa). Metrik lengkap: `blender --background
--factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_06_thin.py -- --work <folder>` (`--root
<checkout kyoushvi/main>` = kolom "sebelum").

## 4. Tes yang diubah dan entri expected_red

- Tes lama: **tidak ada yang diubah** (`s1_02_keyops_test`, `s1_02_keyops_blender`, `fix_keyops_test`,
  `fix_magic_ledger_blender` dan `p0_invariants_blender` dijalankan apa adanya: semua hijau; invariants 24/30/60 fps 1.107 cek, 38 expected red sama dengan baseline, tidak ada
  yang berubah hijau).
- `tools/kyoushvi/qa/expected_red.json`: tidak ada entri Q-06 / PERF-12 / MOTION-08, **tidak ada yang dihapus atau
  ditambah**.
- Metrik `tools/kyoushvi/qa/q_06_thin.py` (milik lane ini, commit `test(qa)` 3bc337e): `_load()` tidak gagal di
  Windows (`os.getloadavg` tidak ada), dan `measure_spring(job=, linear=)` supaya tes bisa melewati pengukuran job dan
  aturan garis lurus di 24/60 fps (default tetap mengukur semuanya).
- Tes baru: `tests/kyoushvi/q_06_thin_test.py` (unittest; tanpa numpy menjalankan ulang dirinya di Python Blender),
  `tests/kyoushvi/q_06_thin_blender.py` (baris PASS/FAIL per baris spec), `tests/kyoushvi/q_06_reference.py`
  (pengemas ledger lama, untuk tes file lama; bukan tes).

## 5. Wiring UI (dikerjakan lane pemilik file; satu baris per tempat, baris dicek di `kyoushvi/main` feb505a)

1. Pilihan D-5 (lane pemilik pengaturan Animate, `__init__.py`/pengaturan scene):
   `bpy.types.Scene.ky_keys_every_frame = bpy.props.BoolProperty(name="Every-frame keys", default=False, description="Keep a key on every frame, exactly as made. Off: Animate keeps only the keys the motion needs (at most 0.3° or 0.5 mm away), easier to edit and lighter")`
   dan di opsi Hair & cloth serta Poses & library: `layout.prop(context.scene, "ky_keys_every_frame")`.
2. Make Spring, `sway_spring.write_spring` sesudah `writer.commit()` (sway_spring.py:1214):
   `    if not bpy.context.scene.ky_keys_every_frame: keyops.thin_owned(rig, feature, frame_range=(min(p.start for p in sim.parts), max(p.end for p in sim.parts)))`
3. Copy Motion / Apply library, `copy_motion._finish_steps` tepat sebelum `if hair:` (copy_motion.py:839; key
   `copy` sudah ditulis oleh blok `with keyops.Writer(...)` di baris 825), supaya rambut di-bake ulang dari gerak yang
   sudah tipis:
   `    if not context.scene.ky_keys_every_frame: yield from keyops.thin_owned_steps(rig, FEATURE, frame_range=(start, end))`
4. Ragdoll, `ragdoll._make` sesudah `written, statics = _write(...)` (ragdoll.py:965):
   `    if not scene.ky_keys_every_frame: keyops.thin_owned(rig, FEATURE, frame_range=(start - 1, end))`
5. Opsional (lane pemilik teks hasil): `Thinned.keys_before -> keys_after` dan `worst["deg"]` di baris Activity, mis.
   "Spring baked on 146 bones, frames 1-900 · 525600 -> 90016 keys (<= 0.30°)".
Penipis tidak menyentuh key CONSTANT (hold IK/FK Copy Motion), slider wajah/tangan (custom property, `tol_value`
None), atau key "lone" yang dicatat Ragdoll (di luar frame ragdoll).

## 6. Yang perlu dicoba Kyoushvi (setelah wiring)

1. Changli: Hair & cloth -> Make Spring 900 frame (Collide nyala), putar dari depan dan samping: apakah rambut tembus
   badan/wajah lebih sering daripada dengan **Every-frame keys** nyala? (ujung untaian rig uji bergeser sampai
   18 mm (30 fps), karena 0,3° per bone menumpuk di rantai).
2. Buka Graph Editor dengan semua bone rambut: lebih ringan digeser/di-zoom? Dope Sheet: satu deretan berlian per bone.
3. Copy Motion sebuah dance: apakah key yang tersisa enak diedit seperti di After Effects?
4. Clear Spring / Clear Copy setelah itu: animasi kembali persis seperti sebelum Make.

## 7. Masalah terbuka

- **PERF-12 di Changli dengan Collide nyala (bawaan): 2,303x, bukan 5-10x.** Dengan Collide with Body nyala,
  dorongan tabrakan membuat rotasi rambut bergetar dari frame ke frame: sudut antara rotasi satu frame dan rata-rata
  dua tetangganya, persentil 90, 0,689° di bone median (bone terburuk 8,847°); dengan Collide mati 0,017° (terburuk
  4,618°). Kurva zig-zag lebih dari 0,3° per frame tidak bisa kehilangan key tanpa menyimpang lebih dari 0,3°, jadi
  penipis (benar) menyimpannya. Saran untuk lane spring: haluskan dorongan tabrakan antar frame (getaran ini juga
  terlihat sebagai rambut "gemetar"); setelah itu rasio Collide nyala bisa diukur ulang dengan tes yang sama
  (`q_06_thin_blender.py` melaporkannya tanpa menilai; deviasi, kunci asing dan Clear tetap dinilai).
- Rasio 24 fps 4,01x (< 5x). Penipis menyimpan kira-kira jumlah key yang sama per detik gerak; rig uji selalu 900
  frame (37,5 s di 24 fps). Bila band harus berlaku di 24 fps, toleransinya perlu keputusan (bukan disetel diam-diam).
- Margin lengkung adalah perkiraan orde dua; tes mengukur setiap 1/8 frame (semua < 0,3°).
- Skala pose bone induk tidak dihitung untuk batas mm lokasi bone (biasanya 1).
- Make Spring memanggil penipis secara sinkron di commit job (bagian 5 no. 2): status bar diam beberapa detik di
  akhir; bentuk yang lebih baik (Job dengan `guard=[rig]` dan `yield from thin_owned_steps`) untuk lane spring.
- `R206_SKIP_HARNESS` (nama flag tes ini) belum tercatat di CLAUDE.md bagian Tes (file itu bukan milik lane).
  *Sejak merge: tercatat (baris Q-06 di CLAUDE.md).*

## 8. Merge ke `kyoushvi/main` (integrator, 21 Nov 2026)

Wiring yang dipasang (bagian 5, dengan dua perbedaan yang disengaja):
1. Opsi D-5 `Scene.ky_keys_every_frame` ("Every-frame keys", mati secara default, tidak bisa di-keyframe) didaftarkan
   di `animate_ui._SCENE_PROPERTIES` (bagian Animate yang memuat pengaturan panel scene), bukan di `__init__.py`. Nama
   properti satu tempat: `keyops.EVERY_FRAME_PROP`; dibaca lewat `keyops.keeps_every_frame(scene)` (bila bagian panel
   gagal dimuat, default D-5 berlaku). Digambar di **More** pada Hair & cloth, Ragdoll, dan Poses & library (fold baru
   `ky_more_library`), supaya tampilan default section tidak bertambah.
2. Make Spring: `sway_spring.write_spring(..., thin=True)` menjarangkan setelah `writer.commit()` (rentang
   `spring_span(sim)`). Dipakai Make Spring, bake ulang rambut setelah Walk/Dance/Ragdoll/Clear, dan Magic (bagian
   rambut Magic menulis ulang key yang tersisa sebagai miliknya).
3. **Beda 1:** bake ulang rambut di dalam Copy Motion / Apply motion (`secondary.rebake_spring_steps`) menulis dengan
   `thin=False` lalu menjarangkan per langkah (`keyops.thin_owned_steps` lewat `jobs.relabel`, status *fewer hair &
   cloth keys*), supaya Copy Motion 3600 frame tidak membeku di satu langkah; Esc di sana dikembalikan Transaction
   Copy Motion.
4. Copy Motion / Apply motion: `copy_motion._finish_steps` menjarangkan key `copy` per langkah sebelum rambut di-bake
   ulang (`_thin_steps`, status *fewer keys*). **Beda 2:** langkahnya dibungkus `jobs.relabel` (fungsi baru di
   `jobs.py`), karena `yield` polos dari penipis menambah hitungan progress melewati total job.
5. Make Ragdoll: `ragdoll._make` menjarangkan setelah `_write(...)`, rentang `(start - 1, end)`.
6. Teks Activity opsional (bagian 5 no. 5) tidak dipasang.

Tes yang diubah saat merge (D-run-1; semuanya mengunci "key di setiap frame" yang diganti D-5, atau membandingkan bit
demi bit dengan kode lama):
- `tests/kyoushvi/f1_4_animate_ui_blender.py`: `FakeLayout.panel()` ditambahkan (mengembalikan `(header, body)` seperti
  `UILayout.panel`), karena Poses & library kini punya fold More. Tidak ada cek yang dilonggarkan.
- `tests/kyoushvi/f2_3_sway_spring_blender.py` K5: dulu jumlah key sama setelah Feel lain di-bake (hanya benar untuk key
  setiap frame); kini Feel pertama di-bake lagi dan jumlah key-nya harus sama persis dengan bake pertama.
- `tests/kyoushvi/f2_5_ragdoll_blender.py` K1: dulu "satu key per frame"; kini key pada frame utuh dari frame sebelum
  awal sampai akhir jatuh (simpangan diukur di `q_06_wiring_blender.py`).
- `tests/kyoushvi/f2_6_pose_library_blender.py` K8: dulu tepat 121 key; kini key pertama 200, terakhir 320, frame utuh,
  paling banyak 121.
- `tests/kyoushvi/r2_ux_blender.py` R1: dulu jumlah key spring sama setelah walk baru; kini rentang frame sama dan
  nilai berubah.
- `tests/kyoushvi/r5_copy_motion_blender.py` "keyed on every frame (20 keys)": kini key frame 1 dan 20 ada, frame utuh,
  paling banyak 20 (cek arah tulang di frame 5 tetap membuktikan key target diganti).
- `tests/kyoushvi/s1_40_magic_safe_blender.py` B1: dulu > 10 key di untaian pinyin; kini untaian dimiliki bagian rambut
  Magic dan berputar (selisih nilai > 0,001).
- `tests/kyoushvi/s1_60_ragdoll_clear_blender.py` A (dada Euler): dulu tepat `length + 1` key; kini 2 sampai
  `length + 1` key, buku kunci memiliki seluruh rentang, dan kurvanya bergerak.
- `tests/kyoushvi/s1_20_spring_one_pass_blender.py` dan `tests/kyoushvi/s1_50_copy_bulk_blender.py`: scene dibuka dengan
  *Every-frame keys* nyala, karena keduanya membandingkan key bit demi bit dengan bake sebelum S1-20 / kode sebelum
  S1-50 (yang diukur adalah algoritme bake, bukan kepadatan key).
- `tools/kyoushvi/qa/q_06_thin.py` (`keep_every_frame` di `_open_base`) dan `tests/kyoushvi/q_06_thin_blender.py`
  (Changli): skenario dibangun padat seperti dibuat lalu dijarangkan oleh pengukuran, seperti sebelum wiring.
- Tes baru `tests/kyoushvi/q_06_wiring_blender.py` (24 cek, sintetis 30 fps): lihat angka di bawah.
- `expected_red.json`: tidak berubah. Tes keamanan data (invariants, hash asing, Clear/Undo persis) tidak diubah.

Angka wiring (sebelum = opsi nyala, sesudah = default), `q_06_wiring_blender.py`:
- Make Spring, rig sintetis 7 bone, 180 frame: 5.096 -> 1.372 key (3,71x), 0,29101°; Clear Spring persis.
- Make Ragdoll (Limp) 24 frame: 2.300 -> 2.224 key (1,03x; 32 dari 116 kurva dijarangkan, sisanya ditahan atau
  bergerak tidak mulus), 0,25750°; Clear Ragdoll persis.
- Copy Motion 180 frame: key `copy` 39.858 -> 10.840, 0,29582° / 0,4891 mm; rambut yang di-bake ulang 5.096 -> 760 key.
  Rambut itu disimulasikan ulang di atas badan yang sudah dijarangkan, jadi selisihnya dengan rambut versi padat
  (0,925°) adalah simulasi baru, dilaporkan, tidak dinilai. Esc saat *fewer keys* dan saat *fewer hair & cloth keys*:
  karakter kembali persis, tidak ada action sisa.

Yang tetap terbuka setelah merge: penjarangan di commit Make Spring dan di commit job rambut setelah
Walk/Dance/Ragdoll masih sinkron (status bar diam beberapa detik di akhir); `s1_02_keyops_blender` K1c/K1e di laptop
yang sedang dipakai 4 agent sempat 1,005 / 1,023 dtk (batas 1 dtk), diam 0,784 / 0,846 dtk.

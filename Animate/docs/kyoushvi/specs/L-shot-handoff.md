# Handoff lane L-shot (Q-22, Q-23)

Branch `ky/L-shot` (dari `kyoushvi/main` 20bb034), worktree `E:/Keshii/Dev/wt/L-shot`. Tidak di-push.
Spec: `specs/Q-22.md`, `specs/Q-23.md`.

## Putaran kedua (21 Nov 2026): Q-23 untuk semua karakter WuWa harness
Putaran pertama sudah di-merge (`45469ca`). Putaran ini melanjutkan butir "sebagian" Q-23: kalibrasi garis hanya
diukur di Changli. Diukur ulang di Jinhsi dan Carlotta (harness `runs2`): Carlotta close-up **4,9 px** (target
1,5–2,5), Jinhsi 2,4–2,5 px (batas atas). Penyebab (dilacak dari node `WW - Outlines`): dorongan outline = hijau warna
vertex × Outline Thickness × 0,01 × M, dan hijau di pipi berbeda per karakter (Changli ±0,40, Jinhsi ±0,38, Carlotta
±0,79), sedangkan versi pertama memakai satu konstanta dari Changli.

Dikerjakan (branch `ky/L-shot`, di atas `kyoushvi/main` feb505a):
- `shorts_ready.line_weight`: bobot garis tiap mesh = median hijau vertex garis luar pipi seperti dilihat kamera Shot
  (12 irisan tinggi pipi, vertex paling kiri/kanan per irisan, pose kepala sekarang) × Outline Thickness.
  `line_multiplier` membagi dengan bobot itu (`LINE_GAIN` 1,02, `LINE_NODE_SCALE` 0,01), jadi Outline Thickness kini
  ikut dihitung. Tanpa warna vertex/material wajah: cadangan 0,07 (= pipi Changli, perilaku lama).
- Alat ukur `qa/q23_line_weight.py`: lebar sub-piksel (16 sampel, EXR linear, bagian merah per piksel dijumlah),
  hanya outline wajah sendiri (outline lain magenta; ukuran lama tetap dicetak sebagai `px_all`), pilihan
  `--character` dan `--thickness`. Alasan di `specs/Q-23.md` bagian 3.

| Karakter | Sebelum Q-23 (20bb034) Full / Half / Face | Q-23 v1 (7940e4c) | Sesudah | Target |
|---|---|---|---|---|
| Changli | 0,75 / 0,88 / 2,54 px | 1,87 / 2,33 / 2,37 | 1,66 / 2,00 / 1,98 | 1,5–2,5 |
| Jinhsi | 0,81 / 1,00 / 2,65 px | 2,51 / 2,54 / 2,43 | 2,21 / 2,32 / 2,12 | 1,5–2,5 |
| Carlotta | 1,96 / 2,01 / 5,97 px | – (0 baris) / 2,44 (6 baris) / 4,87 | 1,50 (9 baris) / 2,44 / 2,00 | 1,5–2,5 |
| Changli, tebal 0,4 (Half / Face) | – | – | 2,00 / 1,98 | 1,5–2,5 |

Tes yang diubah (commit `test(...)` sendiri, D-run-1):
- `tests/kyoushvi/q23_line_weight_harness_blender.py`: dari Changli saja menjadi Changli, Jinhsi, Carlotta + Changli
  dengan Outline Thickness 0,4; rentang 1,5–2,5 px dan minimal 6 baris tidak berubah. Ukuran memakai alat ukur
  sub-piksel yang hanya menghitung outline wajah sendiri (alasan di atas). Tidak ada pengecekan yang dilonggarkan:
  rentang dan jumlah baris sama, karakter bertambah.
- `tests/kyoushvi/q23_line_weight_blender.py`: ditambah L6 (bola sintetis dengan hijau yang diketahui). L1–L5 tidak
  berubah dan tetap hijau (tanpa warna vertex, M sama persis dengan versi pertama).
- `expected_red.json`: tidak ada entri Shot, tidak ada yang dihapus atau ditambah.

Sebagian / belum (putaran kedua):
- `LINE_GAIN` dikalibrasi pada tiga karakter yang juga dites; Carlotta Full Body (1,50 px, 9 baris) dan Half Body
  (2,44 px) dekat batas. Belum ada karakter WuWa keempat di harness untuk uji di luar data kalibrasi.
- Headless: Outline Thickness yang ditulis dari Python baru terlihat di render setelah Make Shot Ready berikutnya
  sesudah render pertama (alat ukur memakai satu render buangan; `specs/Q-23.md` bagian 4). Perlu dicek di Blender
  berjendela.
- Mengubah Outline Thickness setelah Make Shot Ready: garis berubah sampai Make Shot Ready ditekan lagi.

Yang perlu dicoba Kyoushvi (tambahan):
6. Carlotta dan Jinhsi: Make Shot Ready di Full, Half, Face → F12: garis pipi sama tipisnya dengan Changli (±2 px
   pada 1080 × 1920), Carlotta close-up tidak lagi tebal.
7. Ubah Outline Thickness di modifier `WW - Outlines` (mis. 0,4) → Make Shot Ready → F12: garis tetap ±2 px.

---
Putaran pertama (20–21 Nov 2026):

## Selesai
- **Q-22 framing**: Make Shot Ready membingkai *semua karakter di render* di *semua frame* rentang scene (bukan satu
  karakter di satu frame). Kotak karakter = deform bone berbobot + margin rest-pose (rambut, sol, rok); rig tanpa
  deform bone memakai bounding box mesh. Safe zone 9:16 asimetris (kanan 18 %, bawah 23 %, atas 12 %, kiri 7 %).
  Penempatan dengan rumus tertutup (kamera sedekat mungkin, semua titik masuk safe zone), untuk sudut apa pun.
- **Angle**: Auto (Full → Hero, Half → Mid, Face → Close-up), Hero, Mid, Close-up, Low 3/4, Flat (tampak lama).
- **Move** (`camera_moves.py`, baru): Auto (Follow bila karakter berpindah > 0,6 m), Still, Push In, Orbit, Follow,
  plus toggle Handheld dan Beat Zoom (ketukan dari slot Song, atau BPM Dance). Key jarang dan bisa diedit; semua
  waktu dalam detik (sama di 24/30/60 fps). Key kamera milik fitur keyops `"shot"`: kurva yang diedit user = kamera
  milik user (KEYED, S1-81), Animate tidak menyentuhnya lagi.
- **In render: This Character | All** + tombol **Side by Side** (`shot_extras.set_cast`, `place_beside`).
  `place_beside` memindahkan karakter yang berdiri di dalam karakter lain ke kanannya (lebar + 0,3 m).
- **Q-23**: setiap outline yang punya input Camera membaca kamera Shot; outline WuWa (`WW - Outlines`) mendapat pengali
  jarak tetap (switch layar + kedua clamp pada satu nilai) dari jarak kamera ke wajah, lens dan ukuran render (garis
  pipi ±2 px); `Outline Thickness` tidak disentuh (diukur: tidak mengubah garis pipi). Toggle **Even Line Weight** di
  Shot options (off = kembali persis), nilai yang diubah tangan dibiarkan.
- Sampling cepat: selama sampling, mesh karakter yang dibingkai lewat tulang dikeluarkan sementara dari evaluasi
  viewport (`hide_viewport`) dan dikembalikan persis.

## Metrik (sebelum = `kyoushvi/main` 20bb034 diukur dengan `tools/kyoushvi/qa/q22_framing.py --root <main>`)
| Ukuran | Sebelum | Sesudah | Target |
|---|---|---|---|
| Changli Walk Forward: frame di safe zone 9:16 | 0/150 (0 %) | 150/150 (100 %) | 100 % |
| Changli Dance: frame di safe zone | 0/150 (0 %) | 150/150 (100 %) | 100 % |
| Changli + Jinhsi berdansa: frame di safe zone | 0/150 (0 %) | 150/150 (100 %) | 100 % |
| Kotak dua karakter berpotongan setelah append | ya | tidak (place_beside 1,10 m) | tidak |
| Make Shot Ready, karakter nyata | 0,03–0,12 dtk (1 frame saja) | 0,9–1,4 dtk (150 frame) | ≤ 10 dtk |
| Garis pipi Changli 1080 × 1920, Full / Half / Face | 1,0 / 1,0 / 2,0 px (Face: run 2–5) | 2 / 2,0 / 2,0 px | 1,5–2,5 px |

Sintetis (Hero/Twin): semua gerak (Still, Push In, Orbit, Follow, Handheld, Beat Zoom, kombinasi) dan Low 3/4, dua
karakter, This Character: 100 % frame di safe zone; key orbit/beat zoom pada detik yang sama di 24/30/60 fps.

## Tes yang diubah (D-run-1, commit `test(...)` sendiri)
- `tests/kyoushvi/f1_3_shorts_ready_blender.py` K2: di 9:16 karakter kini di tengah **safe zone**
  (`qa.metrics.SHORT_SAFE_ZONE`, x 0,45), bukan di tengah frame (0,5). Alasan: Q-22 meminta safe zone 9:16 asimetris
  (kolom tombol kanan); format lain tetap dicek di tengah frame.
- `tests/kyoushvi/s1_81_keep_camera_blender.py` E1: sebelum Reframe tes memilih Angle **Flat** (tampak depan datar
  kini preset Flat; Auto memakai Hero 35 mm, yang juga bentrok dengan "lens 35 mm by hand" di F1), dan "centres the
  character" dicek terhadap tengah safe zone 9:16. Pengecekan data-safety S1-81 (kamera tetap ±1 mm, lens/shift user
  persis, batch) tidak diubah.
- Entri `expected_red.json`: tidak ada yang dihapus atau ditambah (tidak ada entri untuk Shot).

## UI wiring (untuk integrator / G-ui)
1. `setup_wizard/kyoushvi/hooks.py`, di `after_append` setelah langkah "the light direction" (satu baris, G-setup):
   `placed = [_step(context, "placing the character beside the others", shot_extras.place_beside, scene, rig) for rig in rigs]; done += [p for p in placed if p]`
   (import `shot_extras` di baris import fungsi itu). Tanpa baris ini karakter kedua tetap muncul di dalam karakter
   pertama; tombol Side by Side tetap bisa dipakai manual.
2. Tidak perlu wiring lain: baris Angle/Move/Handheld/Beat Zoom dan In render digambar oleh `shorts_ready.draw`
   (sudah di-wire di `animate_ui.py`), Even Line Weight oleh `shorts_ready.draw_advanced`; properti dan operator
   baru didaftarkan oleh `shorts_ready.register` / `shot_extras.register` yang sudah ada (`camera_moves.py` tidak
   punya kelas Blender sendiri).
3. Invariants harness (`tools/kyoushvi/qa/invariants.py`, G-tools): skenario `second_setup` sebaiknya mengizinkan
   lokasi objek karakter baru berubah setelah baris (1) dipasang.
4. Opsional (lane Copy Motion): setelah Copy Motion di scene yang sama, Activity menyarankan "In render: This
   Character" (PRODUCT-V2).

## Yang perlu dicoba Kyoushvi
1. Changli: Make Walk (Forward) → Make Shot Ready: kamera ikut (Follow), karakter tidak menabrak lensa, tidak tertutup
   tombol kanan/caption. Bandingkan dengan Move = Still.
2. Dance → coba Angle Hero / Low 3/4 / Mid, Move Push In / Orbit, Handheld, Beat Zoom dengan lagu di slot Song.
3. Set Up karakter kedua (setelah wiring 1): berdiri di samping; In render This Character / All.
4. Face close-up: garis outline tipis, sama dengan Full Body; Even Line Weight off/on.
5. **Blind-rank** (kriteria Q-22): render 3 dtk default baru vs lama (Angle Flat + Move Still ≈ lama, tanpa safe zone
   asimetris) tanpa tahu mana yang mana; nilai mana yang lebih bagus.

## Sebagian / belum
- Blind-rank Kyoushvi (butuh Kyoushvi).
- Wiring 1 (hooks.py) belum terpasang: di luar file lane.
- Gerak kamera hanya untuk kamera milik Animate; kamera user (KEPT/KEYED) tetap hanya lens/shift (S1-81, sengaja).
- Rentang frame/fps berubah setelah gerak dibuat: panel memberi tahu "press Make Shot Ready again", tidak otomatis.
- Motion diubah setelah Shot (mis. Make Walk setelah Make Shot Ready): framing tidak otomatis diperbarui; tekan Make
  Shot Ready lagi.
- Q-23 untuk grup outline game lain (tanpa Screen Space Switch): hanya input Camera yang disambungkan, tebal tidak
  diatur per framing. Kalibrasi diukur di Changli (WuWa); karakter WuWa lain belum diukur (dikerjakan di putaran
  kedua, lihat atas).

## File lama
Tidak ada format tersimpan yang berubah, jadi `migrate.py` tidak disentuh: catatan baru (`ky_shot_move` di kamera,
`ky_outline_base` di mesh, `ky_shot_solo` di scene) hanya ditambahkan. Kamera dari versi sebelum Q-22 (tampak depan
datar, tanpa catatan) tetap dikenali sebagai milik Animate dan ditaruh ulang dengan framing baru; kamera yang
digeser user tetap milik user (S1-81).

## Masalah terbuka
- Blender 5.2 headless mengembalikan mesh evaluasi **kosong** (0 vertex) untuk mesh game ber-shape-key (Changli,
  Jinhsi), juga dengan semua modifier mati; render tetap benar. Alat ukur Q-22 karena itu menghitung kotak mesh
  dengan skinning linear dari vertex rest (shape key diabaikan). Tes lain yang memakai `evaluated_get().to_mesh()`
  pada karakter nyata di headless kena hal yang sama.
- Outline Changli punya driver scripted `show_render` (`pos < 0.0125`); di headless tanpa auto-run script driver itu
  tidak jalan, jadi alat ukur Q-23 menyalakan outline secara eksplisit.

# R4 — Tombol mulut: bentuk mulut + ekspresi sekali klik (19 Nov 2026)

Permintaan Kyoushvi (dengan tiga gambar contoh mouth chart: A/I/U/E/O, M B P, F V, W Q, L, TH, ekspresi =D =p):
"tambahkan fitur untuk mengatur gerakan mulut, akan sulit dan memakan waktu jika menggeser slider satu persatu".
Dari empat usulan Claude Code, Kyoushvi memilih **tombol bentuk mulut** dan **ekspresi mulut** (tidak dipilih: ketik
kata → mulut, dua slider Buka + Lebar↔Bulat).

## Alur pakai
1. *Animate > Face & mouth*: **Make Face Sliders** (sekali per karakter, seperti biasa).
2. Kotak **Mouth** muncul di atas daftar slider:
   ```
   Mouth: one click sets the whole mouth
   [Amount ━━━━━━━━ 1.00][Key]
   [ A ][ I ][ U ][ E ][ O ]
   [ M B P ][  F V  ][  W Q  ]
   [ CH SH ][  L TH ][ S T K ]
   Expression
   [Smile][Grin][Sad][Angry]
   [Pout][Cat ω][Smirk][Tongue]   <- hanya yang punya shape key di karakter ini
   ```
3. Geser ke frame, klik bentuk → seluruh slider mulut diatur sekaligus dan (Key menyala, default) di-key di frame itu.
   Frame lain, klik bentuk lain. Antar key Blender menghaluskan sendiri.
4. Ekspresi adalah lapisan terpisah: klik **Smile** lalu tetap klik A/I/U... → karakter tersenyum sambil bicara. Klik
   ekspresi yang menyala sekali lagi → mati. Satu ekspresi pada satu waktu.
5. **Amount** mengecilkan bentuk/ekspresi (0.5 = setengah). **Key** mati = hanya pratinjau tanpa key.
6. Tombol yang menyala = bentuk/ekspresi yang ada di wajah pada frame ini (ikut berubah saat timeline digeser).
7. Bisa dipakai untuk **memperbaiki hasil lipsync**: di frame yang meleset, klik bentuk yang benar; hanya frame itu
   diganti.

## Cara kerja
- `kyoushvi/mouth_shapes.py`. Bentuk = campuran key vokal yang sudah dipakai lipsync (`lipsync.mouth_keys_for`),
  jadi **setiap karakter punya semua 11 bentuk**: M B P = semua 0; F V = I 30 % + E 10 %; W Q = U 100 % + O 20 %;
  CH SH = I 50 % + U 35 %; L TH = A 45 % + E 25 %; S T K = I 45 % + E 20 %. Karakter tanpa key untuk satu vokal
  meminjam key buka (A) dengan bukaan lebih kecil (sama seperti lipsync; contoh PMX Laevatain).
- Rahang/gigi bawah ikut seperti lipsync (`mouth_follow`, slider **Jaw Follow** di kotak Lipsync): Endfield/PMX
  kontrol face rig, rig dengan bone jaw diputar, WuWa/NTE tidak perlu (shape key-nya sudah menggerakkan gigi).
  Rencana rahang diukur sekali per karakter per sesi.
- Ekspresi = shape key ekspresi mulut milik karakter; nama berbeda per game. Kandidat dipilih dengan **merender mulut**
  karakter uji untuk tiap kandidat (19 Nov 2026):

  | Ekspresi | WuWa | NTE | Endfield | AKE PMX |
  |---|---|---|---|---|
  | Smile | `M_Smile_L` + `M_Smile_R` | `LPSmouthSmile` | `mouth_happy_m` | `にっこり` |
  | Grin (=D) | `M_Laugh` | `daxiao_zui` / `daxiao` | `mouth_laugh_a` | `ワ` |
  | Sad | `M_Ennui_L` + `M_Ennui_R` | `beishang` | `mouth_sad_m` | `∧` |
  | Angry | `M_Anger` | `fennu_zui` | `mouth_angry_m` | – |
  | Pout | – | `buman_zui` / `mouthPucker` | `mouth_tsundere_a` | – |
  | Cat ω | – | `maozui` | – | `Mouth_Neko02` |
  | Smirk | `M_Smile_L` | `deyi_zui` (Mint) | `mouth_confidence_a` | `にやり２` |
  | Tongue (=p) | – | `TD_LickMouth_R` (lidah di sudut mulut) | – | – |

  Tidak dipakai karena mesh-nya rusak atau berupa stiker: NTE `TD_Pout`, `jawOpen_Angry_01_CLO`,
  `jawOpen_CatMouth_CLO`. Ekspresi tidak pernah memakai key yang dipakai bentuk (supaya dua lapisan tidak saling
  menimpa).
- Semua ditulis ke slider wajah (`kyf_*` di bone kepala) sebagai keyframe biasa, grup "Face". Satu klik = satu langkah
  Undo; tidak ditulis ke Activity (diklik puluhan kali per detik animasi).

## Kriteria berhasil (terukur)
- Satu klik mengatur semua slider vokal (yang lain 0) dan meng-key kelimanya di frame sekarang; rahang ikut dan di-key.
- Campuran konsonan sesuai tabel; Amount mengalikan; Key mati = tanpa key.
- Klik di atas key lipsync mengganti frame itu saja; frame lain tetap.
- Ekspresi: satu pada satu waktu, klik ulang mematikan, tidak mengubah bentuk; tombol tanpa key tidak tampil.
- Tombol yang menyala mengikuti frame.
- Di karakter uji: ekspresi yang tersedia sama dengan tabel; A membuka mulut, ekspresi bisa dipasang tanpa error.

## Tes
- `tests\kyoushvi\r4_mouth_blender.py` (49 cek): nama key per game, rig sintetis dengan bone jaw (klik, key, Amount,
  Key mati, ekspresi, di atas key lipsync), panel (FakeLayout), tooltip, dan 5 karakter harness bila ada
  (`R4_SKIP_HARNESS=1` = tanpa harness).
- Tes lain yang disentuh tetap lulus: `r2_ux` 162, `r2_lipsync` 25, `r3_lyrics` 23, `r1_revision` 77,
  `f1_4_animate_ui` 28, `f0_6_branding` 17, `r3_panels` 12.
- Screenshot panel (NTE Nanally, Properties editor): `docs/kyoushvi/ui/r4_mouth.png`.

## Belum / batas
- Render pemeriksaan pakai Workbench (warna abu-abu): pilihan Grin Endfield (`mouth_laugh_a`) dan Tongue NTE perlu
  dilihat Kyoushvi dengan shader asli.
- Ekspresi berganti dengan transisi Bezier biasa antar key; belum ada pilihan "langsung ganti" (stepped, gaya anime 2s/3s).

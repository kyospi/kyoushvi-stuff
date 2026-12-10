# R3 — Lipsync dengan lirik (18 Nov 2026)

Permintaan Kyoushvi: "untuk lypsinc masih agak miss, apakah bisa menambahkan 1 fitur lainnya yang katamu pakai lyric
itu? apakah hasilnya lebih akurat?" (Pilihan "audio + lirik" pernah ditawarkan saat R2; waktu itu dipilih audio saja.)

## Kenapa lebih akurat
Lipsync dari audio saja harus menebak **vokal mana** di setiap frame dari resonansi suara. Tebakan itu yang paling
sering salah: suku kata pendek, nada tinggi, transisi antar-vokal, dan vokal yang mirip (O/U, E/I). Dengan lirik,
**urutan vokal sudah pasti**; audio hanya dipakai untuk menentukan **kapan** tiap suku kata dinyanyikan. Selain itu
lirik memberi hal yang tidak bisa didengar sama sekali: bibir tertutup pada **m / b / p** (dan kana ma/ba/pa, ん).
Batasnya: kalau lirik tidak sama dengan yang dinyanyikan (lirik versi lain, ad-lib), bagian itu meleset.

## Alur pakai
1. Simpan lirik sebagai file `.txt` (satu baris per baris lagu). Bisa: **romaji**, **bahasa Indonesia**, **pinyin**,
   **hiragana/katakana**; bahasa Inggris dibaca per huruf vokal (perkiraan). Huruf Kanji/Hanzi tidak terbaca: tulis
   bacaannya (romaji/pinyin); laporan menyebut berapa karakter yang dilewati.
2. *Animate > Face & mouth*, kotak Lipsync: isi **Lyrics** (opsional) dengan file `.txt` itu.
3. **Make Lipsync...** dan pilih file vokal seperti biasa. Tanpa lirik: cara lama (audio saja).

## Cara kerja
- `kyoushvi/lyrics.py` (tanpa bpy): lirik → token suku kata: vokal A/I/U/E/O (huruf vokal; huruf vokal ganda
  "aa" = satu vokal panjang; "y" sebelum konsonan/akhir kata = I; kana per kolom vokal, ゃゅょ menggabung, ー
  memanjangkan), **M** (bibir tertutup) untuk m/b/p sebelum vokal dan baris kana ma/ba/pa, **N** (mulut hampir
  tertutup) untuk ん. Tanda akhir baris = kemungkinan jeda.
- Penyelarasan **Viterbi**: state berurutan [jeda?, vokal 1, jeda?, vokal 2, ...]; setiap vokal minimal 2 frame;
  jeda boleh dilewati. Skor tiap frame dari audio yang sudah dianalisis (`vowels.measure`): kemiripan resonansi ke
  vokal itu (log-share), keras-pelan suara (vokal = bersuara, jeda/bibir tertutup = pelan).
- Hasil: bobot vokal per frame dari state, bukaan mulut dari keras-pelan suara (seperti sebelumnya); frame bibir
  tertutup ditutup cepat. Lalu sama seperti biasa: slider wajah, rahang/gigi ikut, keyframe biasa.

## Kriteria berhasil (terukur)
- Frasa nyanyian sintetis (suku kata pendek bersambung, konsonan di antaranya, suara pria/wanita, nada tinggi):
  vokal benar per frame dengan lirik **≥ 90 %** dan lebih baik dari audio saja.
- Bibir tertutup pada m/b/p: frame tengah konsonan itu bukaan mulut < 0,15.
- Tokenisasi: romaji, Indonesia, kana, vokal panjang, ゃゅょ, ん, karakter tak terbaca dihitung.
- Lirik lebih panjang dari yang bisa muat di audio: pesan jelas, tidak ada keyframe rusak.
- Tanpa lirik: sama dengan sebelumnya, kecuali bentuk vokal kini muncul sekitar 1 frame sebelum suaranya
  (antisipasi, dipakai juga dengan lirik; lihat Hasil).

## Tes
- `python -m unittest tests/kyoushvi/test_r3_lyrics.py` (numpy; jalan ulang di Python Blender bila perlu).
- `tests\kyoushvi\r2_lipsync_blender.py` tetap lulus (jalur audio saja tidak berubah).

## Hasil (18 Nov 2026)
Frasa sintetis 4 baris romaji (56 token, 7 kali bibir tertutup), 30 fps, vokal benar per frame di tengah suku kata
(`test_r3_lyrics.py`); kolom kedua dan ketiga dengan antisipasi 1 frame untuk keduanya:

| Kasus | Audio saja | Dengan lirik |
|---|---|---|
| Pria, bersih | 1,00 | 1,00 |
| Wanita, bersih | 0,96 | 1,00 |
| Sopran 300-620 Hz, vokal melebur 25-50 %, sisa musik 15 % | 0,91 | 0,95 |
| Pria rendah, vokal melebur 25-50 %, sisa musik 15 % | 0,93 | 1,00 |
| Wanita, vokal melebur 35-60 %, sisa musik 25 % | 0,71 | 0,98 |
| Pria, vokal melebur 35-60 %, sisa musik 25 % | 0,82 | 0,97 |

"Vokal melebur" = formant tiap suku kata bergeser ke vokal netral (schwa), seperti suku kata pendek di lagu cepat;
"sisa musik" = akor + desis yang tertinggal di stem vokal hasil pisah. Bibir tertutup tepat pada ketujuh m/b/p di
semua kasus (bukaan < 0,15 dalam satu frame dari celahnya).

Yang dipelajari saat menyetel:
- Bentuk vokal 1 frame lebih awal dari suaranya (`vowels.lead`) menaikkan 2-4 % frame benar, dengan dan tanpa
  lirik: dipakai untuk keduanya.
- Bibir tertutup = **lekukan** keras-pelan (jauh lebih pelan dari nyanyian di sekitarnya, ±4 frame), bukan sunyi
  mutlak: dengan sisa musik celahnya tidak pernah sunyi. Di tengah napas panjang tidak ada lekukan.
- Bibir tertutup tepat 1 frame; jeda setelah akhir baris lirik diutamakan sebagai napas. Tanpa itu, pada "kimi"
  (dua I dipisah m) bibir tertutup pindah ke napas sebelumnya.
- "Sunyi" diukur dari lantai bising rekaman itu sendiri (persentil 10 + 0,08), bukan angka tetap: dengan sisa musik
  25 % napas tidak terdeteksi dan penyelarasan tergeser satu suku kata.
- Batas yang tersisa: frame salah hampir semuanya di tepi suku kata (≤ 2 frame). Lirik yang tidak sama dengan yang
  dinyanyikan (versi lain, ad-lib) tetap meleset di bagian itu. Belum diuji dengan stem dan lirik asli Kyoushvi.

Tes: `test_r3_lyrics.py` 12 (tokenisasi + penyelarasan), `r3_lyrics_blender.py` 10 (file lirik → keyframe, bibir
tertutup, pesan galat, pengaturan Update, slider wajah di bone kepala); `r2_lipsync_blender.py` dan `test_r2_vowels.py` tetap lulus.

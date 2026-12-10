# Panduan Animate (untuk pemula)

Animate adalah add-on Blender untuk menyiapkan dan menganimasikan karakter gacha (Wuthering Waves, NTE, Arknights
Endfield). Panduan ini dalam bahasa Indonesia. Nama tombol ditulis dalam bahasa Inggris dengan huruf tebal, persis seperti
di layar. Menu bawaan Blender ditulis *miring*. Arti setiap istilah ada di [GLOSSARY.md](GLOSSARY.md).

Isi:
1. Pasang dan update
2. Dari scene kosong sampai video MP4
3. Sidebar Animate: bar atas dan 5 tab
4. Kartu Next
5. Template short
6. Fast preview dan Full look
7. Render dan hasilnya
8. File dari Animate versi lama
9. Kalau ada yang terlihat aneh

## 1. Pasang dan update

Pasang pertama kali:
1. Siapkan file zip Animate (misalnya `animate-0.9.0-1a2b3c4.zip` dari folder `E:\Keshii\Dev\releases`).
2. Buka Blender 5.2. Klik *Edit > Preferences > Add-ons*.
3. Klik panah kecil di kanan atas, lalu *Install from Disk...*. Pilih file zip tadi.
4. Centang Animate di daftar add-on. Tutup jendela Preferences.
5. Di viewport 3D tekan tombol N. Sidebar muncul di kanan. Klik tab Animate.

Update ke versi baru:
1. Ulangi langkah *Install from Disk...* dengan zip yang lebih baru.
2. Tutup Blender lalu buka lagi (restart). Versi yang aktif tertulis di *Edit > Preferences > Add-ons > Animate*.
3. Versi baru bermasalah? Pasang lagi zip yang lama dengan cara yang sama, lalu restart. Kurang dari 1 menit.

## 2. Dari scene kosong sampai video MP4

Yang perlu disiapkan: folder karakter (hasil rip game), file lagu (wav/mp3/ogg), dan bila ingin lipsync, file vokal
saja (acapella). Kartu Next di atas sidebar selalu menunjukkan langkah berikutnya, jadi cukup ikuti kartunya.

1. Buka Blender, *File > New > General*. Tekan N, klik tab Animate.
2. Di tab **Character**, klik **Set Up Character...**. Pilih folder karakter, klik *Accept*. Tunggu sampai
   selesai (status bar di bawah menunjukkan progresnya). Bila game tidak dikenali dari nama file, Animate
   menanyakannya di bawah tombol itu: pilih game, setup lalu berjalan.
3. Kartu menulis **Next: frame rate (fps)**. Klik 30 (sudah menyala, bawaan untuk short). Pilih 24 atau 60 hanya
   bila memang perlu. Pertanyaan ini muncul sekali saja.
4. Kartu menulis **Next: add the song**. Klik **Add Song...**, pilih file lagu, klik *Accept*.
5. Bila kartu menulis **Next: fit the scene to the song**, klik **Fit to Song**: panjang scene jadi sama dengan
   lagu. Biasanya langkah ini sudah beres sendiri setelah Add Song, dan kartu langsung melompatinya.
6. Kartu menulis **Next: make it dance**. Klik **Make Dance**: karakter bergerak mengikuti ketukan lagu.
7. Kartu menulis **Next: lipsync the vocal**. Klik **Lipsync from Vocal...**, pilih file vokal, klik *Accept*.
   Tidak ada vokal? Klik tombol X di sebelahnya untuk melewati langkah ini.
8. Kartu menulis **Next: frame the character**. Klik **Make Shot Ready**: kamera dibuat dan ukuran video
   (vertikal untuk short) diatur.
9. Kartu menulis **Next: save the file**. Klik **Save**. File baru: jendela simpan muncul, beri nama, klik
   *Save As*.
10. Kartu menulis **Next: render the video**. Klik **Render Video**. Jendela render muncul dan menghitung frame
    demi frame. Tombol Esc menghentikannya.
11. Selesai: kartu hilang. Di tab **Shot**, section **Render**, klik **Play** untuk menonton MP4-nya, atau
    **Open Folder** untuk membuka foldernya di Explorer.

Salah klik? Ctrl+Z membatalkan langkah terakhir. Setiap tombol Animate adalah satu langkah undo.

## 3. Sidebar Animate: bar atas dan 5 tab

Bar atas (selalu terlihat, di semua tab):
- Logo Animate, lalu tombol **Full look** | **Fast preview** (lihat bagian 6).
- Ikon play: **Auto Fast on Play** (Fast preview menyala sendiri selama animasi diputar).
- Ikon jendela: **Reference**. Klik **Add Reference...** dan pilih video atau gambar acuan. Video itu tampil di
  samping viewport. **Hide Reference** dan **Show Reference** menyembunyikan dan memunculkannya lagi.
  **Remove Reference** membuangnya.
- Ikon roda gigi: pilihan **Fast Preview**.
- Lima tab, lalu pemilih karakter (bila ada lebih dari satu karakter di scene), lalu kartu Next.

Lima tab:

| Tab | Isinya |
|---|---|
| **Character** | **Set Up Character...**, kartu karakter (nama bisa diketik ulang), **Setup Report**, **Look**, **Shader** |
| **Body** | **Motion** (**Walk**, **Dance**, **Idle**), **Hands**, **Poses & library**, **Ragdoll (Beta)** |
| **Face** | **Expressions & eyes** (slider wajah, ekspresi, kedip), **Lipsync** |
| **Polish** | **Make it alive** (tombol **Make Magic**), **Hair & cloth** (rambut dan baju ikut bergerak: tombol **Physics** atau **Damped Tracking**), **Easing** |
| **Shot** | lagu, **Templates**, kamera (**Make Shot Ready**), **Render**, **Batch formats** |

Hal yang sama di semua tab:
- Setiap section punya satu tombol utama (misalnya **Make Walk**; **Hair & cloth** punya dua, lihat di bawah). Bila
  pilihan di panel berubah setelah hasil dibuat, tombolnya menyala dan berbunyi "Update ...": klik untuk membuat
  ulang dengan pilihan baru.
- Pilihan jarang dipakai ada di lipatan **More** (tertutup dulu, klik untuk membuka).
- **Activity** ada di bagian paling bawah setiap tab: catatan apa yang baru dikerjakan Animate.
- Tab selain Character perlu karakter dulu. Belum ada karakter? Klik **Go to Character**.

**Hair & cloth** punya dua tombol utama. Keduanya membuat rambut dan baju ikut bergerak, lalu menyimpannya sebagai
key (bisa diputar mundur dan dirender):
- **Physics**: rambut dan baju disimulasikan. Baris **Engine** memilih caranya: **Animate Spring** (semua karakter)
  atau **PMX Physics** (karakter dari file PMX). **Body** dan **Objects** menjaga rambut dan baju tidak menembus badan
  dan benda.
- **Damped Tracking**: cara damped tracking MikuMikuRig. Tiap tulang tertinggal sedikit dari gerak lalu menyusul:
  tenang, tidak pernah liar. Berjalan maju tidak menyeret rambut ke belakang; yang membuatnya berayun adalah langkah,
  naik-turun badan, dan putaran kepala. **Tracking Softness** (di **More**) mengatur seberapa lemas: 0 = persis
  gerak di bawahnya, makin besar makin lambat. **After Physics** (di **More**, bawaannya nyala): Physics dibuat dulu
  (dengan **Engine**, pilihan Feel, **Body** dan **Objects**), lalu damped tracking di atas hasilnya. Matikan untuk damped
  tracking saja di atas animasi: lebih ringan, tapi tidak bertabrakan, jadi rok dan kain panjang lebih baik dengan
  **Physics** atau **After Physics**.
- **Limit Distance** (di bawah **Body** dan **Objects**) menjaga rambut tidak masuk ke wajah, untuk kedua tombol.
  **Body** mati dan **Limit Distance** nyala: hanya penjaga itu yang bekerja (lebih ringan, tapi rambut bisa menembus
  bahu). Dengan **Damped Tracking** biarkan **Limit Distance** nyala: tanpa itu poni bisa masuk ke wajah.
- Pilihan berubah setelah hasil dibuat? Tombol yang terakhir dipakai tampil tertekan dengan ikon panah melingkar:
  klik lagi untuk membuat ulang.

## 4. Kartu Next

Kartu kecil di bawah baris tab. Isinya selalu satu langkah saja: langkah pertama yang belum beres, dengan satu
tombol untuk membereskannya. Langkah yang sudah beres tidak pernah muncul lagi. Urutannya sama dengan bagian 2:
karakter, frame rate, lagu, panjang scene, gerak, lipsync, kamera, simpan, video. Semua beres: kartu hilang.

## 5. Template short

Tab **Shot** > lipatan **Templates** (di bawah lagu). Satu klik menekan beberapa tombol Animate berurutan:

| Template | Hasilnya |
|---|---|
| **Dance** | karakter menari ikut ketukan lagu, dengan sentuhan Magic, kamera siap |
| **Sing** | karakter menyanyi (lipsync dari vokal), bernapas dan berkedip, kamera di wajah |
| **Showcase** | karakter berdiri dan bernapas, kamera pelan berputar mengelilinginya |
| **Pose reveal** | karakter bernapas, lalu masuk ke pose pilihan di **Poses & library** pada detik terakhir |

1. Pilih karakter yang sudah di-setup.
2. Klik salah satu template. Bila perlu file (lagu, vokal), jendela kecil muncul: klik ikon folder, pilih file,
   lalu klik tombol konfirmasi (misalnya **Make Dance**).
3. Tunggu. Status bar menunjukkan langkahnya. Tombol Esc menghentikan dan mengembalikan semua yang sudah dibuat
   template.
4. Klik **Render Video** di section **Render**.

Hasil yang sudah ada (misalnya Dance yang kamu buat sendiri) dipertahankan, tidak ditimpa.

## 6. Fast preview dan Full look

- **Full look**: tampilan lengkap (shader game, outline). Indah, tapi berat di laptop 4 GB.
- **Fast preview**: tampilan ringan supaya animasi diputar lancar. Hanya di viewport: render selalu memakai
  tampilan lengkap.
- Pindah dengan satu klik di bar atas. **Auto Fast on Play** menyalakan Fast preview sendiri saat animasi diputar.
- Masih tersendat? Klik ikon roda gigi (**Fast Preview**) untuk pilihan lain.

## 7. Render dan hasilnya

Semua ada di tab **Shot**, section **Render**:
1. File belum disimpan atau ada perubahan? Klik **Save .blend now** dulu (muncul sendiri di atas Render Video).
2. **Render Video**: membuat file MP4 dari seluruh shot.
3. **Preview Video (50%)**: video cepat ukuran setengah, untuk mengecek gerak.
4. **Render Image**: buka lipatan **More**, klik **Render Image**. Frame yang sedang tampil dirender dan langsung
   tersimpan sebagai gambar PNG di folder yang sama dengan video.
5. Setelah ada hasil, muncul **Open Folder** (Explorer terbuka, file hasil terpilih) dan **Play** (hasil dibuka di
   pemutar bawaan Windows).
6. Memori kartu grafis sempit saat render? Nyalakan **Memory Saver** sebelum render.

## 8. File dari Animate versi lama

Membuka file .blend yang dibuat Animate versi lama? Di tab **Face** (section **Expressions & eyes**) atau tab
**Body** (section **Hands**) muncul tombol **Upgrade this file** dengan satu baris keterangan.
1. Klik **Upgrade this file** sekali.
2. Tunggu beberapa detik. Slider wajah dan tangan diperbarui. Nilai dan key yang sudah kamu buat tetap ada.
3. Tombolnya hilang sendiri setelah selesai.

## 9. Kalau ada yang terlihat aneh

Coba urutan ini:
1. Lihat **Activity** di bawah tab. Baris merah menjelaskan apa yang gagal dan apa yang dikembalikan. Tombol yang
   gagal tidak meninggalkan perubahan setengah jadi.
2. Ctrl+Z membatalkan tombol terakhir.
3. Hasil setup aneh (wajah tidak bergerak, rambut tidak ikut, mulut diam)? Tab **Character** > kartu karakter >
   **Setup Report**. Di bagian Readiness, Animate menulis apa yang ditemukan pada karakter: slider wajah, bentuk
   mulut, kedip, dada, rambut dan baju, jari, mata. Baris bertanda merah berarti bagian itu tidak ada, jadi tombol
   terkait tidak akan berbuat apa-apa (misalnya tidak ada bentuk mulut: lipsync diam). Teks lengkapnya ada di
   *Text Editor* dengan nama *Animate Setup Report*.
4. Ada bagian karakter yang hilang atau teksturnya rusak? Di daftar peringatan Setup Report, klik **Show** untuk
   melihat bagian itu. Tombol perbaikan tekstur muncul di kartu karakter bila ada tekstur yang rusak.
5. Masih aneh? Kirim laporan ke Kyoushvi dengan **Copy Debug Info**: tombol ini ada di panel **About**. Panel About
   tersembunyi bila *Show legacy panels* mati: nyalakan dulu di *Edit > Preferences > Add-ons > Animate*, lalu
   panel **About** muncul di sidebar Animate. Klik **Copy Debug Info**, lalu tempel (Ctrl+V) di pesan. Laporan juga
   tersimpan sebagai file. Setelah itu matikan lagi *Show legacy panels*.
6. Ingin mengosongkan daftar Activity? Klik **Clear Activity**. Catatan untuk Copy Debug Info tetap tersimpan.

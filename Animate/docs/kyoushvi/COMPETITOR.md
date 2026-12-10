# Bedah pesaing: Gacha Animation Kit 2.0.0

Sumber: `Gacha-Animation-Kit-main.zip` dari Kyoushvi (15 Nov 2026). Isinya satu file,
`gacha_animation_kit.py`, 4.390 baris. Dibaca saja, tidak dijalankan dan tidak disalin.
Penulis di `bl_info`: "Yolu, Claude", dengan dua add-on pihak ketiga ditanam di dalamnya.

## 1. Apa isinya
35 operator, 9 panel. Tab sidebar: *Gacha Animation Kit* dan *Map Proxy*.

| Bagian | Yang dilakukan |
|---|---|
| **Animation Proxy** | Menyalin mesh karakter, membuang modifier outline, men-decimate (rasio 0,2; wajah/mata dilindungi lewat nama material), mengganti shader dengan Principled + tekstur diffuse (akhiran `_D`), pindah viewport ke Solid + Texture. Mesh asli bisa disembunyikan |
| **Pose library** | Simpan/terapkan pose sebagai JSON di folder pengguna. Hanya bone terpilih, blend 0–1, sisipkan keyframe, **flip kiri/kanan**, filter nama bone, *rotation only* |
| **Animation library** | Simpan/muat keyframe sebagai JSON: seluruh action, rentang timeline, atau frame pilihan. Muat di frame sekarang, flip kiri/kanan, hanya bone terpilih |
| **Lintas rig** | Pencocokan nama bone "berdasarkan makna" (`f_index.01.L` = `Index1_L` = `Bip001 L Index1`) + `name_map.json`. *Hand Fix*: rotasi dikonversi lewat orientasi rest tiap bone |
| **Motion Paths** | Hitung/perbarui/hapus motion path bone terpilih, dengan *Live Update* berbasis timer |
| **Map Proxy** | Untuk environment: memecah scene jadi chunk, decimate, scene proxy terpisah, kembalikan area tertentu, kelola lampu |
| **Animation Layers 2.3.4** (Tal Hershkovich, GPL-2.0+) | Ditanam sebagai teks terkompresi, dimuat dari memori |
| **Animation Auto Offset** (Marek Zajac, GPL-3.0+) | Sama, ditanam |

## 2. Apa yang TIDAK ada
- Setup karakter (import, shader, rig). Add-on ini mengandaikan karakter sudah jadi.
- Kurva gaya After Effects (influence/speed, preset ease).
- Walk generator.
- Spring bone / sway.
- Idle / breathing generator.
- Ragdoll.
- Kamera, format short video, setting render.
- Laporan error setup.

## 3. Bandingan dengan yang sudah ada di Animate
| Topik | Gacha Animation Kit | Animate |
|---|---|---|
| Preview ringan | Salinan mesh ter-decimate + Solid/Texture. Ada dua mesh; pose, shape key, dan perubahan di mesh asli tidak otomatis ikut ke proxy | Performance Mode: mesh yang sama, satu tombol, render tidak terpengaruh, kembali persis. Terukur 46–47 fps di RTX 3050 |
| Yang dikurangi | Jumlah vertex **dan** shader | Shader, modifier, shadow. Jumlah vertex tetap |
| Lintas game | Menebak nama bone | Semua rig hasil setup sama-sama Rigify, jadi nama kontrol sudah seragam |

Ide yang layak diambil **konsepnya** (bukan kodenya):
1. **Decimate opsional** untuk Performance Mode pada karakter sangat berat (lewat modifier khusus
   viewport, bukan salinan mesh).
2. **Flip kiri/kanan** dan **hanya bone terpilih** di pose/motion library: wajib ada di F2.6.
3. **Konversi lewat orientasi rest** untuk pose antar karakter: pendekatan yang benar untuk F2.6.
4. **Rentang frame pilihan** saat menyimpan motion.
5. **Backup `.bak` dan konfirmasi** sebelum menimpa/menghapus item library.

## 4. Dampak ke rencana P2
| Fitur PRD | Tumpang tindih | Saran |
|---|---|---|
| F2.1 Kurva gaya AE | Tidak ada | **Pembeda murni.** Tetap pertama |
| F2.4 Walk Generator | Tidak ada | **Pembeda murni.** Layak dinaikkan |
| F2.3 Sway + Spring | Tidak ada | Pembeda |
| F2.5 Passive Ragdoll | Tidak ada | Pembeda |
| F2.2 Anti-Stiff | Sebagian: *Auto Offset* sudah menggeser keyframe antar bone | Jangan buat ulang offset keyframe. Fokus ke **idle/breathing generator** dan overlap rantai bone satu klik yang tahu rantai rambut/baju hasil setup |
| F2.6 Pose & Motion Library | **Besar**: fitur inti mereka | Tetap dibuat, tapi menang di hal yang mereka tidak punya: thumbnail, tanpa tebak nama (rig seragam), blend in/out untuk motion, IK disesuaikan, pakai Asset Browser Blender. Prioritas paling akhir sudah tepat |

Usulan urutan P2 (keputusan Kyoushvi): F2.1 → **F2.4** → F2.3 → F2.2 → F2.5 → F2.6.
Alasannya: dua fitur yang tidak dimiliki siapa pun dikerjakan lebih dulu, dan F2.4 memenuhi
kriteria sukses terakhir PRD (walk cycle ≤ 1 menit). Urutan PRD sekarang: F2.1 → F2.2 → F2.3 →
F2.4 → F2.6 → F2.5.

## 5. Catatan lisensi
- Zip tidak berisi file LICENSE. Dua add-on yang ditanam berlisensi GPL-2.0+ dan GPL-3.0+.
- Animate tidak menyalin kode dari file ini (aturan kode 7). Yang diambil hanya konsep di bagian 3.
- Animation Layers versi asli adalah add-on berbayar; itu alasan tambahan untuk tidak menanam atau
  menyalinnya.

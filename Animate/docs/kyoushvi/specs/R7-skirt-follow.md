# R7 — Rok/kain ikut paha (21 Nov 2026)

Laporan Kyoushvi (21 Nov 2026, screenshot Elyms duduk, file `NOVEMBER\13`): "coba bantu atasi cloth yang tidak sesuai
ini". Keputusan Kyoushvi: **ikut paha di rig** (bisa dinyalakan/dimatikan di Hair & cloth), dibangun di atas spring
L-spring yang diselesaikan dulu.

## Bukti (file 13, dibuka tanpa disimpan)
- Panel rok depan (`Bn_qunbai_fl_*`, `Bn_qunbai_fr_*`) menembus paha atas ±7 cm di setiap frame, dengan atau tanpa
  Make Spring. Paha naik ±80° saat duduk, rok tergantung lurus dari pinggul; spring hanya boleh mengayun 50° dari arah
  tergantung (`MAX_SPRING_ANGLE`, mengeras setelah 20°), jadi tidak bisa menutupkan rok ke paha.
- B-29 (diperbaiki terpisah): kapsul paha bawah Elyms 29 cm karena radius diukur dari vertex mantel/rok, bukan kulit.

## Alur pakai
1. Hair & cloth → tombol **Skirt Follows Legs** (menyala = ikut). Sekali klik: rantai kain yang tergantung di dekat
   paha langsung ikut paha sebagian, terlihat saat memposekan kaki (tanpa Make Spring).
2. **Make Spring** membangunnya otomatis bila belum (kecuali dimatikan di karakter itu); spring berayun di sekitar
   posisi rok yang baru.
3. Klik lagi = mati: rok kembali tergantung dari pinggul persis seperti dulu.

## Cara kerja (`kyoushvi/skirt_follow.py`)
- Pola Rigify (SwitchParentBuilder): bone pertama tiap rantai kain dekat paha digantung ke bone bantu
  `MCH-skirt_follow.<nama>` (rest sama, tanpa parent) yang punya constraint Armature: parent lama (1 − bagian) +
  `ORG-thigh` (bagian). Bagian 0 = parenting lama persis (key bone itu tetap berarti sama, objek rig boleh dipindah).
- Bagian per rantai dari posisi rest ujung-ujung tulangnya: dekat kulit paha (radius kapsul, B-29) sampai `FALLOFF`
  15 cm; depan paha `FRONT` 0,75, samping/belakang `SIDE` 0,15; panel di antara dua paha berbagi (jumlah ≤ 0,9).
- Mati = semua bagian 0 (bone bantu tetap, tidak perlu Edit Mode lagi). Pilihan per karakter di rig `ky_skirt_follow`.

## Kriteria berhasil (rig sintetis)
- Pose rest dan gerak pinggul/objek rig: bone rok sama persis dengan sebelum dibangun (≤ 0,01 mm, ≤ 0,01°).
- Paha diangkat 80°: rok depan ikut ≥ 0,6 × 80° di sendi pinggul; rok belakang ≤ 0,2 ×; lengan/pita jauh dari paha tidak.
- Mati: bone rok sama persis dengan sebelum dibangun pada paha yang diangkat.
- Key rotasi user di bone pertama rok tetap bekerja sama.
- File Elyms (duduk, Dance + Make Spring Soft + Collide): sampel kain di dalam kulit paha turun jauh dari sebelumnya.

## Tes
- `tests\kyoushvi\r7_skirt_follow_blender.py`; tetap lulus tes spring (Q-10/11/12, S1-20/21, B-24, B-29) dan `r2_ux`.

# R6 — Dance: Side (X) dan Up-down (Y) yang bisa di-key (21 Nov 2026)

Permintaan Kyoushvi (21 Nov 2026): "buat aku agar bisa mengatur X dan Y dari dance, agar aku dapat menentukan kapan
harus ada gerakan ke kanan/kiri, kapan hanya memantul atas bawah saja". Dikerjakan bersama B-27 (kaki duduk Elyms
berubah saat Make Dance), karena keduanya mengubah cara lapisan Dance dibuat.

## Alur pakai
1. Tab Animate → Motion → **Dance** → pilih gaya → **Make Dance** (seperti biasa).
2. Setelah Make, kotak Dance menampilkan dua slider milik karakter itu:
   - **Side (X)**: seberapa besar gerak kiri-kanan (goyang pinggul, geser badan, dada dan kepala miring).
   - **Up-down (Y)**: seberapa besar pantulan atas-bawah (badan turun, angguk, dada condong, bahu naik).
   Nilai 0–2, 1 = gaya aslinya. Sebelum Make, baris itu berbunyi "Make Dance first".
3. Ingin hanya memantul mulai frame 60: ke frame 59, klik ◆ di Side (X) (mengunci 1 di situ); ke frame 60, geser
   Side (X) ke 0, klik ◆. Tombol utama berubah jadi **Update Dance**; klik → dari frame 60 hanya atas-bawah.
4. Key Side/Up-down tetap milik Kyoushvi: Clear Dance tidak menghapusnya; Make Dance berikutnya memakainya lagi.

## Cara kerja (`kyoushvi/bounce.py`)
- Properti `ky_dance_x` / `ky_dance_y` di pose bone `torso` (rig tanpa `torso`: di objek rig), dibuat saat Make
  Dance (draw panel tidak boleh menulis data). Dibaca per key Dance (6 per ketukan) lewat F-curve action rig
  (bisa pecahan frame), atau nilai tetapnya bila tidak di-key.
- `_pose_at(..., x, y)`: X mengalikan geser torso ke samping (`sway`, `side_beat`), putar pinggul dan dada ke samping,
  kepala miring (`head`, `head_beat`); Y mengalikan turun torso (`bob`), angguk/condong (`nod`, `lean`) dan bahu.
- Dada (Chest Bounce) dihitung dari gerak badan yang sama (`swing["axes"]`, diinterpolasi per frame), jadi ikut X/Y.
- Kaki FK (B-27) diukur dari rig yang dievaluasi, jadi ikut X/Y dengan sendirinya.
- `results._settings` DANCE memuat sidik X/Y (`bounce.axes_fingerprint`) hanya bila X/Y bukan 1 tetap, jadi tarian
  lama tidak tiba-tiba minta Update; mengubah/menambah key X/Y menyalakan **Update Dance**.

## Kriteria berhasil (terukur, rig Rigify sintetis)
- Setelah Make: properti ada, nilai 1, tarian sama persis dengan sebelum fitur ini (hash lapisan sama dengan X=Y=1).
- Key X = 1 di frame 59 dan 0 dari frame 60: geser samping torso di frame 70–170 < 0,1 mm, pantulan atas-bawah sama
  dengan tarian X=1 (selisih < 0,1 mm); sebelum frame 55 sama dengan tarian X=1.
- Y = 0: pantulan atas-bawah < 0,1 mm, geser samping tetap.
- Mengubah X setelah Make → `results.changed` True ("Update Dance"); Make lagi → False.
- Kaki FK duduk + X/Y di-key: telapak tetap di tempat (≤ 2 mm) di setiap frame.
- Clear Dance tidak menghapus key X/Y.

## Tes
- `tests\kyoushvi\r6_dance_xy_blender.py`; tetap lulus `s1_31_dance`, `f2_7_bounce`, `f2_8_chest_bounce`, `r2_ux`.

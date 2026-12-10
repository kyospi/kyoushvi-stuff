# W-04/W-05 riset: physics MikuMikuRig (MMR) 2.00, untuk Kamis 3 Des 2026

Permintaan Kyoushvi (2 Des 2026): "disini ada fitur damping tracking, physics, dan assign physics yang dimana hasil
dari ketiganya terutama untuk assign physics sangat bagus, coba pelajari ini untuk hari kamis besok".
Sumber: `C:\Users\Raid\Downloads\MikuMikuRig.4.5-2.00.LTS.zip` (penulis 小峰峰哥l, Bilibili; tanpa file lisensi).
Aturan kode 7: **hanya konsep**, kode Animate ditulis sendiri. Zip dibaca dari scratchpad, tidak dipasang/dijalankan.

## Yang dilakukan MMR (konsep)
1. **Assign physics** (`Physics.py`, Assign_Rigidbody) memakai **rigid body dan joint buatan modeler PMX** (diimpor
   mmd_tools ke koleksi `rigidbodies` / `joints`):
   - Tipe 0 (statis, ikut tulang): di-parent ke tulangnya (kolider badan: badan atas, bahu, lengan, kaki, kepala, dada).
   - Tipe 1 (dinamis): Bullet menggerakkan rigid body; sebuah empty Child Of rigid body itu, tulang diberi Copy
     Transforms ke empty. Tipe 2: sama, tapi Copy Rotation (posisi tetap dari tulang).
   - Joint (Generic Spring, batas sudut/geser + pegas dari PMX) dipindah ke pose saat ini sebelum simulasi.
   - Pasangan rigid body yang berdekatan (jarak < 1,5 x rata-rata ukurannya) dan grup-tabraknya saling kena diberi
     constraint Generic "disable collisions" (di file teman ~20.600 empty), supaya rantai tidak meledak karena saling
     tabrak di awal. Collision margin 1e-6.
   - Simulasi Bullet di `rigidbody_world` (cache mulai frame awal).
2. **Damping Tracking**: per rantai tulang terhubung, tiap tulang diberi constraint Damped Track ke tulang anaknya
   (tulang target tambahan di ujung), influence = Softness. Gerak mengikuti lebih lembut.
3. **Physics / MMD Rigidbody to MMR Rigidbody**: menyalin `mmd_rigid` (bone, type, collision group, mask) ke
   properti MMR sebelum Assign.

## Fakta yang diukur (2 Des 2026)
- PMX Kay `E:\Keshii\Ngedit\3D Asset\ENDFIELD\CHARACTER\PMX\Kay\kay\小刻.pmx` (mmd_tools, PHYSICS): **30 rigid body
  statis** (bone: 下半身, 上半身, 上半身1, 上半身2 x3, 首, 頭, 足D/ひざD/足首D L-R, 肩/腕/腕捩/腕捩1/ひじ/手捩/手捩1 L-R,
  おっぱい調整), **534 dinamis**, **737 joint**. Grup tabrak: 0 = badan (30), 4 = 266, 5 = 168, 6 = 9, 7 = 91.
- File teman (MMR sudah Assign): 564 rigid body (553 kapsul, 11 bola), 737 Generic Spring + 20.621 Generic (non-collision).
- **Animate membuang semua ini**: `mmd_rig.import_pmx` mengimpor `types={'MESH','ARMATURE','MORPHS','DISPLAY'}` tanpa
  `'PHYSICS'`, lalu Hair & cloth memakai kapsul buatan sendiri dari tulang DEF. Ini penjelasan kuat untuk W-04
  (rambut tembus bahu/punggung: kolider modeler menutup area itu, kapsul kita tidak) dan W-05 (kain lengan: rantai
  lengan baju di PMX punya batas sudut joint; spring kita tidak).

## Rencana Kamis (dievaluasi dengan ukuran, Kay + 1 karakter PMX lain)
- **A. Data PMX untuk solver Animate (utama, usul):** impor PHYSICS juga (disimpan, disembunyikan), lalu:
  kolider badan = rigid body tipe 0 (bentuk dan ukuran modeler, ikut tulang); batas sudut per tulang dari joint
  (rot limit), pegas/peredaman sebagai Feel per rantai; grup/mask tabrak menentukan rantai mana menabrak bagian badan
  mana. Tetap bake ke key (cepat, Update/Copy/Clear tetap jalan), tanpa ribuan constraint.
- **B. Mode "PMX physics (Bullet)" opsional:** seperti Assign MMR (rigid body + joint modeler di Bullet, lalu bake ke
  key), untuk hasil paling mirip MMD; non-collision diatur lewat collision collections Bullet bila bisa, bukan 20.000
  empty.
- **C. Batas jarak otomatis** (ide Kyoushvi, lihat W-04.md) sebagai pengaman terakhir untuk karakter tanpa data PMX
  (FBX/uemodel game) dan sisa kebocoran.
- Ukur: titik rambut/kain > 1 cm di dalam kulit per frame (BVH, seperti W-04.md), sudut maksimum rantai, waktu bake;
  bandingkan Animate sekarang vs A vs B vs MMR (file teman sebagai acuan visual, hanya dibaca).

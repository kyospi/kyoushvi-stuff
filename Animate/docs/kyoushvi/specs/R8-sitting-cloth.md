# R8 — Kain karakter duduk: rok PMX, tabrakan dengan objek (27 Nov 2026)

Laporan Kyoushvi (27 Nov 2026, screenshot file `NOVEMBER\17\17.blend`, Laevatain PMX duduk bersilang kaki di sayap
belakang mobil): "perbaiki physics, collision, dan skirt dari ini".

## Bukti (salinan file 17, dibuka tanpa disimpan, frame 1–420)
- Rok Laevatain = 128 bone `スカート_<baris>_<kolom>` (16 rantai × 8 di sekeliling pinggul) dan kain mantel = bone
  Endfield `spring_base__*_jnt` / `spring__jnt`: semuanya di koleksi **Other**. Make Spring, Collide with Body dan
  Skirt Follows Legs tidak pernah menyentuhnya (Clothes hanya berisi 2 rantai ekor mantel). Rok diam kaku di pinggul:
  paha bersilang menembus rok ±170 vertex sampai 4,9 cm (B-31).
- Skirt Follows Legs memasang helper di tiap rantai: `skirt_rings` mengelompokkan rantai per parent, jadi rok yang
  mengikuti paha kehilangan cincinnya (B-32).
- Tidak ada tabrakan dengan objek lain: bagian belakang rok dan ekor mantel 22 cm di dalam mobil (±680 dan ±280
  vertex sampel).

## Perubahan
1. `physics_bones.kind_of`: スカート / ｽｶｰﾄ / skirt / 裙, リボン / ribbon, ネクタイ, マント, `spring_*` Endfield = CLOTHES;
   髪 / 髮 dan kata rambut Mandarin = HAIR; ornamen (飾, 饰) tetap kaku. Rig lama dirapikan otomatis saat Make Spring
   dan sekarang juga saat Skirt Follows Legs (`skirt_follow.apply` memanggil `file_unfiled`).
2. Cincin rok (`skirt_rings`) dikelompokkan per parent lama helper (`ky_follow_parent`); jarak cincin diambil dari
   ujung bone yang dianimasikan tiap langkah (bukan rest), supaya rantai yang ikut paha menyebar di pangkuan tanpa
   kusut.
3. **Collide with Objects** (baru, default nyala, per karakter, di samping Collide with Body): rambut/kain tidak masuk
   ke objek lain di scene (mobil, kursi, bangku, meja, lantai). `sway_spring.SceneObstacles`: mesh yang terlihat,
   padat (bukan wire/bounds), diam sepanjang shot (tanpa animasi/constraint/parent bone/rigid body/modifier deform)
   dan bukan bagian karakter; satu BVH dunia berisi segitiga di sekitar jangkauan rantai (dikumpulkan ulang bila
   rantai keluar wilayah). Solver: per level rantai dari akar, ray kepala→ujung tiap bone; masuk lewat sisi depan
   face = ditahan (ujung kembali ke bidang face + 1,2 cm), keluar boleh (pangkal yang terbenam di jok tidak
   terkunci). Bone yang menempel boleh menekuk sampai 110° (rok rebah di jok) dan pegas batas lunaknya tidak
   menekannya kembali.
4. Dicoba lalu dibatalkan: helper memutar rantai di kepalanya sendiri (pangkal tetap di pinggang). Rok berdiri
   seperti tutu dan robek di pinggang; ikut paha penuh di sendi pinggul (R7) yang membuat rok rebah di pangkuan.

## Hasil (salinan file 17, Skirt Follows Legs ulang + Make Spring, frame 102; vertex sampel)
| Ukuran | Sebelum | Sesudah |
|---|---|---|
| Rok (PartCloth2) di dalam mobil | 682, 22,3 cm | 231, 7,8 cm |
| Rok dalam (裙内) di dalam mobil | 99, 21,5 cm | 9, 4,0 cm |
| Ekor mantel di dalam mobil | 277, 21,7 cm | 180, 12,0 cm |
| Rok PartCloth1 di dalam kulit | 177, 5,0 cm | 15, 3,1 cm |
| Rok PartCloth2 di dalam kulit | 169, 4,7 cm | 233, 5,0 cm (baris pinggang yang ikut paha, tertutup sabuk) |
| Make Spring | 22 dtk, 4 rantai kain | 57 dtk, 46 rantai kain + tabrakan objek |

Bone yang masih masuk mobil: 6 dari 251 (maks 4,7 cm); sisa vertex di dalam mobil adalah mesh di antara bone (ekor
mantel lebar), bukan bone.

## Tes
- `tests\kyoushvi\r8_sitting_cloth_blender.py` (9 cek: nama, Skirt Follows Legs merapikan rok sendiri, cincin rok
  yang mengikuti paha, papan diam vs papan ber-key vs mesh karakter, rok di atas jok dengan/ tanpa Collide with
  Objects). Tetap lulus: Q-10/11/12, R7, B-23, B-24, B-29, F2.3, S1-20/21, R1, R2.

## Belum
- Objek yang bergerak/berubah bentuk tidak dihitung (dilewati, bukan error).
- Ekor mantel lebar masih tampak masuk mobil di beberapa vertex; batas mesh di antara bone.
- Biaya: ray cast per bone di Python (Make Spring file 17: 29 → 57 dtk).

## R8b (27 Nov 2026, laporan Kyoushvi berikutnya)
1. "kenapa malah jadi riak air berantakan" (Make Spring, range 100-175, Collide with Objects): ujung rok yang
   bertumpu di sayap bergetar. Diukur di salinan file 17 (percepatan ujung rok, p95 per frame²): tanpa objek 1,6 mm,
   dengan objek 142 mm. Penyebab: (a) bone bertumpu terus ditarik pegasnya ke arah menggantung, merayap ke tepi dan
   jatuh-naik; (b) cincin rok menarik tetangga ke jarak yang tidak dibolehkan sayap (gigi gergaji 10-18 cm tiap
   ±5 frame). Perbaikan di `spring_solver`: gesekan statis (bone bertumpu tidak bergerak selama tarikannya ke dalam
   permukaan, status bertumpu 0,1 dtk + diperpanjang selama ditahan), gesekan luncur 0,8, cincin rok dilewati untuk
   pasangan yang ujungnya (atau bone di atasnya) bertumpu, sampai 0,5 dtk setelah lepas. Bone yang menabrak di dekat
   tepi diputar melewati titik tabrakan (menggantung di tepi), bila tidak bisa: diproyeksikan ke bidang. Hasil: 2,1 mm.
2. "aku buat sway tapi rok nya keangkat terlalu tinggi ... dan tidak bisa kuatur": ayunan Breeze naik 35 % per
   kedalaman (untuk rambut 3-4 bone); rantai rok 8 bone menumpuk ±70°. Kini satu rantai paling banyak berayun
   sebesar rantai 4 bone, rok berayun sebagai satu cincin (fase menurut posisi di keliling pinggul), dan slider
   Strength/Speed langsung mengubah sway yang sudah dibuat (sway di dalam lapisan spring tetap lewat Make Sway).
   Sway yang dibuat sebelum R8b: klik Make Sway sekali lagi.
- Tes `r8_sitting_cloth` kini 13 cek (E: rok diam di atas jok < 0,5 mm/frame², F: batas ayunan rantai, cincin, slider).

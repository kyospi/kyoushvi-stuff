# Daftar bug — fork Kyoushvi

Sumber: smoke test aktivasi add-on dan tes runtime 14 Nov 2026 (Blender 5.2.3, headless lewat
`isolated_runner`, harness `E:\Keshii\Dev\test-runs\`). Angka dihitung dari `blender.log` dan
`inspect.json` tiap game. ID bug tetap; kolom status diperbarui saat bug dikerjakan.

Tingkat: **Kritis** = hasil rusak atau user tertipu · **Sedang** = satu langkah hilang diam-diam ·
**Rendah** = noise/kosmetik · **Perlu cek** = ada di log, dampaknya belum dibuktikan.

## Ringkasan

| ID | Tingkat | Game | Bug | Fitur PRD | Status |
|---|---|---|---|---|---|
| B-01 | Kritis | Semua | Updater upstream bisa menimpa fork dengan rilis upstream | F0.1 | Diperbaiki, tes lulus |
| B-02 | Sedang | Semua | `WinError 183`: add-on gagal aktif karena membuat folder lewat junction | F0.1 | Diperbaiki, tes lulus |
| B-03 | Kritis | Semua | Status **SUCCESS palsu**: setup melapor sukses walau tekstur/material hilang | F0.2 | Diperbaiki untuk mode Isolated, tes lulus |
| B-04 | Kritis | NTE | Tekstur karakter hanya dicari di satu folder → wajah pink, badan hitam | F0.3 | Diperbaiki untuk wajah, tes lulus. Badan hitam: tekstur tidak ada di rip |
| B-05 | Kritis | NTE | `YH Shader.blend` menunjuk 27 file yang tidak ada di repo | F0.4 | Diperbaiki pada hasil setup (image terpakai yang hilang 4 → 0), tes lulus |
| B-06 | Perlu cek | WuWa, Endfield | Tekstur shared shader dicari di folder yang salah → ratusan warning | F0.2 | Terbuka |
| B-07 | Sedang | WuWa | Langkah *merge eye highlight* gagal diam-diam (`self.context` tidak ada) | F0.5 | Diperbaiki, tes lulus |
| B-08 | Sedang | Endfield | `Child Of` inverse objek `HC` tidak diset, error ditelan | F0.5 | Diperbaiki, tes lulus. Hasil akhir ternyata tidak terdampak (Blender mengisi inverse belakangan) |
| B-09 | Rendah | Endfield | Importer FBX native Blender 5.2 gagal; fallback Python yang dipakai | F0.2 | Tercatat di report sebagai catatan |
| B-10 | Perlu cek | Endfield | 193 warning *Invalid driver* saat face rig digabung | F0.2 | Sudah dicek: sementara. Audit menemukan 0 driver invalid di hasil akhir |
| B-11 | Tidak berbahaya | Endfield, NTE | `ID user decrement error` pada node tree compositor | F0.2 | **Ditutup** (16 Nov 2026): sebab ditemukan, tidak merusak hasil; di Setup Report jadi catatan |
| B-12 | Perlu cek | Endfield, NTE | Bone wajah Rigify (`DEF-jaw`, `DEF-eye.L/R`) tidak ditemukan | F0.2 | Terbuka |
| B-13 | Kritis | NTE | Memilih folder outfit selain yang dasar (`Mint/Mint swimsuit`) mematikan seluruh pencarian tekstur F0.3 → wajah salah | F0.3 | Diperbaiki 16 Nov 2026, tes lulus |
| B-14 | Sedang | NTE, PMX | Spring: cabang rambut bergoyang dua kali (induk + cabang) → tulang melenceng sampai 100° | F2.3 | Diperbaiki 16 Nov 2026, tes lulus |
| B-15 | Sedang | WuWa, PMX | Spring/sway ikut menggoyang tulang mata yang tercatat sebagai rambut/baju | F2.3 | Diperbaiki 16 Nov 2026, tes lulus |
| B-16 | Kritis | NTE | Material tanpa file data memakai tekstur material lain (wajah) dan report tetap `SUCCESS` | F0.2, F0.3 | Diperbaiki sebagian 16 Nov 2026: diisi dari nama tekstur bila ada, sisanya jadi warning |
| B-17 | Sedang | Endfield, PMX | Shorts Ready framing Face memotong wajah di hidung pada karakter bertanduk/bertelinga tinggi | F1.3 | Diperbaiki 16 Nov 2026, tes lulus |
| B-18 | Kritis | Semua | Bake Spring dengan tabrakan: poni tetap masuk ke wajah, rambut/hood mencuat menembus hood | R1.7 | Diperbaiki 16 Nov 2026, tes lulus, dicek di 8 karakter |
| B-19 | Sedang | Semua | Dance dengan Chest Bounce mati menghapus kunci dada hasil Bake Chest di rentangnya | F2.8, R2 | Diperbaiki 17 Nov 2026 (merge R2), tes lulus |
| B-20 | Rendah | Semua | Setelah Clear Chest / Clear Hair & cloth, tombol Motion tetap "Make Dance" walau dada dance sudah hilang | R2 | Diperbaiki 17 Nov 2026, tes lulus |
| B-22 | Sedang | Endfield, NTE (Mint) | Hand sliders: pada Fist kelingking menekuk ke belakang di pangkal, jempol menekuk ke belakang (driver Rigify negatif) atau berdiri tegak | F2.10 | Diperbaiki 18 Nov 2026, tes lulus |
| B-36 | Sedang | Endfield (Yvonne), karakter lain dengan empty lampu | Fast preview: menggeser atau memutar empty `Light` tidak mengubah shading karakter; rambut Endfield tidak ikut arah lampu di Full look | F1.2 | Diperbaiki 3 Des 2026, tes lulus (`b36_fast_preview_light` 28/28), menunggu dicek Kyoushvi |
| B-37 | Sedang | Endfield, shader NoTables | Apply NoTables: kartu bilang file shader tidak ketemu padahal file ada di `Downloads` | X-11 | Diperbaiki 4 Des 2026, tes lulus (`x_11_notables_shader`), menunggu dicek Kyoushvi |
| B-38 | Sedang | Endfield PMX dengan preset XIYAG sendiri, model diedit/diekspor ulang | Apply XIYAG: "Shader switch failed, built-in shader kept: RuntimeError: Error: Face__面: mesh positions/topology order differ..." | X-04, X-08 | Diperbaiki 4 Des 2026, tes lulus (`b38_xiyag_mesh_corrections` 6/6), menunggu dicek Kyoushvi |
| B-39 | Rendah | Kartu Character setelah membuka file yang disimpan dengan pesan gagal lama | Pilih NoTables + Apply berhasil, kartu tetap "Shader switch failed, built-in shader kept: RuntimeError: Error: Face__面: mesh..." | X-07, X-11 | Diperbaiki 4 Des 2026, tes lulus (`b39_shader_message` 4/4), menunggu dicek Kyoushvi |
| B-40 | Sedang | Semua (Chest nyala, rambut/baju sudah pernah di-bake) | Physics atau Damped Tracking dengan Chest nyala: error "Animate is still busy with Chest: hair & cloth" di setiap klik ulang, dan rambut di-bake ulang dengan nilai lama (Softness baru tidak terpakai); klik saat bake masih berjalan juga memunculkan traceback | Q-13, W-09 | Diperbaiki 4 Des 2026, tes lulus (`b40_hair_button_chest` 9/9), menunggu dicek Kyoushvi |
| B-41 | Sedang | Endfield + XIYAG (dan menurut Kyoushvi juga NoTables), `testt.blend` Yvonne PMX | Memutar empty `Light` tidak mengubah arah lampu XIYAG | X-04, B-36 | Diperbaiki 4 Des 2026 untuk XIYAG, tes lulus (`b41_xiyag_light` 14/14); NoTables tidak rusak: dengan slider X-14 ikut berubah (Kyoushvi, 4 Des 2026); XIYAG dicek Kyoushvi 4 Des 2026 ("ya sudah"): selesai |
| B-42 | Sedang | Endfield + NoTables (Tangtang dari FBX) | NoTables di Blender 5.2 masih seperti AKE, beda dari file Tangtang di Goo Engine | X-11, X-12, X-13, X-14 | Diperbaiki 5 Des 2026 di branch `ky/notables-exact` (material NT = material file), tes lulus (`b_42_notables_exact` 0 gagal, 10 merah sebelum); belum sama persis dengan Goo: sisa arah cahaya dan node Goo; menunggu Kyoushvi melihat gambar dan memilih langkah berikut |
| B-43 | Tinggi | XIYAG + karakter NoTables dengan Cast shadows | Karakter XIYAG jadi sangat terang (pucat) bila ada karakter NoTables dengan Cast shadows nyala di scene yang sama | X-15, B-41 | Diperbaiki 5 Des 2026 di branch `ky/xiyag-shadow`, tes `b_43_xiyag_shadow_sun` lulus; menunggu Kyoushvi |
| B-44 | Rendah | File Animate (AKE/NoTables) yang disimpan di Blender 5.2 lalu dibuka di Goo Engine | Node Goo (`Shader Info`, `Screenspace Info`) tetap `NodeUndefined` di Goo, jadi `goo_standins.sync()` tidak bisa mengembalikan link asli; janji X-13 "dibuka di Goo kembali ke node aslinya" tidak berlaku untuk file yang sudah disimpan | X-13, X-16 | Ditemukan 5 Des 2026 (harness X-16, 6 karakter). Harness `truth` membuat ulang node itu; perbaikan di Animate belum (tidak menghalangi tujuan Blender) |
| B-45 | Sedang | NoTables + Cast shadows (X-15), 6 karakter uji | Shell outline (inverted hull) ikut melempar bayangan Sun X-15 ke badannya sendiri: pita bergaris di perut Kay, pola di rambut; Sun dibuat lembut 40° untuk menutupinya, jadi bayangan lebih banyak dari Goo | X-15, X-16 | Diperbaiki 5 Des 2026 di branch `ky/s2-ambient` (shell tanpa bayangan, Sun tajam seperti file NoTables), tes `b_45_hull_shadow` lulus; selisih rata-rata 6 karakter vs Goo 8,95 → 5,10 |
| B-46 | Sedang | Endfield/WuWa sesudah Apply shader lain (NoTables, Jonn), file disimpan lalu dibuka lagi | Material asli (AKE / WW) tidak punya pengguna lagi sesudah Apply dan tidak ikut tersimpan; kembali ke shader bawaan mengosongkan slot material (`ky_shader_slots` menunjuk nama yang hilang) | X-11, X-20 | Ditemukan 6 Des 2026 (scene Tangtang Kyoushvi yang disalin: `M_actor_tangtang_hair_01.001` hilang). Diperbaiki 6 Des 2026 di branch `ky/b46-keep-originals` (asli diberi fake user bertanda selama diganti; file lama: slot tidak dikosongkan, pesan Shader memberi tahu), tes `b46_keep_originals_blender.py` |
| B-47 | Rendah | Shot background Solid/Gradient atau XIYAG di scene yang world aslinya tidak dipakai benda lain, file disimpan lalu dibuka lagi | World asli hanya dicatat dengan nama (`ky_original_world`, `ky_shader_scene_look`), tanpa pengguna, jadi hilang saat simpan; Keep tidak mengembalikannya dan keluar dari XIYAG membuat scene tanpa world | Shot background, XIYAG bridge, X-23 | Ditemukan 6 Des 2026 (review X-23). X-23 menjaga fake user world sebelumnya selama keduanya menunggu; jalur di luar NoTables belum |
| B-48 | Sedang | Endfield, material dengan dua node grup AKE yang inputnya sama (iris file XIYAG: dua irisBase) | Eyes Brightness memberi node kedua nilai dasar node pertama (iris XIYAG 5,5 dan 1,5 jadi 5,5 dan 5,5: mata terlalu terang); warna mode Default juga | X-25, X-26 | Diperbaiki 8 Des 2026 di branch `ky/x26-hair-cast` (nilai dasar per node, `kyoushvi/ake_bases.py`), tes `x_26_xiyag_hair_cast` lulus (merah sebelum); material yang sudah kena di file lama: pilih AKE lalu XIYAG lagi (salinan baru dari file) |
| B-30 | Perlu cek | Semua (tes ragdoll) | Flake di `tests/kyoushvi/s1_60_ragdoll_clear_blender.py` cek `C limp@30/60` (139,9 / 135,9 cm vs 154,8 cm; juga gagal tanpa handler depsgraph `look`, lalu 3 run berturut-turut lulus; lane L-ragdoll) | S1-60 | Terbuka |
| B-32 | Sedang | Rok yang mengikuti paha (Skirt Follows Legs) | Tiap rantai mendapat helper sendiri, `skirt_rings` mengelompokkan per parent: cincin rok hilang | R7, Q-11 | Diperbaiki 27 Nov 2026 (R8), `r8_sitting_cloth` C |
| B-31 | Tinggi | PMX/MMD dan Endfield (Laevatain) | Bone rok `スカート_*` (128) dan `spring_base__*` di Other: tidak ada spring/tabrakan/ikut paha untuk rok, paha menembus rok 4,9 cm | F2.3, R7 | Diperbaiki 27 Nov 2026 (R8), `r8_sitting_cloth` A, B |
| B-29 | Sedang | Semua dengan kain panjang di kaki (Elyms, Changli) | Kapsul kaki untuk tabrakan rambut/kain diukur dari vertex kain: paha bawah Elyms 29 cm (kulit 5 cm), betis Changli 11 cm; kain didorong jauh atau tidak bertabrakan sama sekali | F2.3, Q-11 | Diperbaiki 21 Nov 2026, tes lulus, dicek di file Kyoushvi |
| B-28 | Sedang | NTE dengan kaki lurus saat rest (Elyms; Nanally dan Mint tidak kena) | Kaki IK menekuk ke samping dan memendek: Rigify mengambil engsel lutut dari tekukan kaki saat rest, dan kaki yang hampir lurus (Elyms 0,3 mm) memakai roll paha Bip001 yang sumbu X-nya depan-belakang; Walk (lutut tidak pernah menekuk) dan kaki IK manual ikut kena | Setup NTE, F2.4 | Diperbaiki 21 Nov 2026, tes lulus (Elyms di harness); rig yang sudah di-setup tidak diubah: Set Up ulang untuk IK/Walk |
| B-27 | Sedang | Semua (terlihat di NTE Elyms duduk) | Make Dance mengubah kaki FK ke IK: lutut Elyms yang duduk berayun 36-45 cm dan kaki memendek | F2.7, S1-31 | Diperbaiki 21 Nov 2026, tes lulus, dicek di file Kyoushvi |
| B-26 | Sedang | Antar game (Endfield → NTE, juga sebaliknya) | Copy Motion tidak membawa arah lirik mata sama sekali | R5 | Diperbaiki 20 Nov 2026, tes lulus, dicek di file Kyoushvi |
| B-25 | Rendah | Semua (terlihat di Elyms) | Rambut sedikit bergetar di tempat ia menyentuh wajah/dada | F2.3, B-18, B-24 | Diperbaiki 19 Nov 2026, tes lulus, dicek di file Kyoushvi |
| B-24 | Sedang | Semua (terlihat di NTE Elyms) | Rambut terlalu liar (satu Feel untuk rambut dan rok: Soft) dan menembus dada (kapsul payudara hanya 2 cm) | F2.3, R1.7 | Diperbaiki 19 Nov 2026, tes lulus, dicek di file Kyoushvi |
| B-23 | Kritis | NTE (Elyms; juga Nanally, Mint sebagian) | Rambut tidak bergerak dan tidak bertabrakan: bone rambut bernama pinyin (liuhai, houfa, binfa, suifa, dingfa) masuk koleksi Other, bukan Hair | Setup NTE, F2.3, R1.7 | Diperbaiki 19 Nov 2026, tes lulus, dicek di file Kyoushvi |
| B-21 | Sedang | Semua (scene 60 fps) | Walk Generator menghitung panjang siklus dalam frame tanpa fps scene: di scene 60 fps (hasil setup) jalan diputar 2x terlalu cepat | F2.4 | Diperbaiki 20 Nov 2026 (S1-30), tes lulus, dicek agent di Changli/Yvonne/Nanally; menunggu dicek Kyoushvi |

## Detail

### B-01 — Updater upstream bisa menimpa fork
- Bukti: `addon_updater_ops.register()` mengarahkan engine ke `PaoloESAN/gacha-setup`; panel
  *Add-on info* punya *Check for Updates* / *Update Now*. Tes sebelum perbaikan: 9 operator updater
  terdaftar, dan pengecekan background memanggil `api.github.com/repos/PaoloESAN/gacha-setup/releases`.
- Perbaikan: saklar `setup_wizard/kyoushvi/fork.py`; lihat `specs/F0.1.md`.

### B-02 — `WinError 183` lewat junction
- Bukti: `os.makedirs` lewat junction di dalam `%APPDATA%\Blender Foundation\` gagal dengan
  error 183 walau folder belum ada; lewat path asli berhasil. Tabel reproduksi di `specs/F0.1.md`.
- Hanya terbukti pada proses yang dijalankan dari Claude. Blender yang dibuka normal belum diuji.
- Perbaikan: updater tidak lagi membuat folder saat register; path updater memakai path asli;
  kode baru memakai `setup_wizard.kyoushvi.paths.ensure_dir()`.

### B-03 — Status SUCCESS palsu
- Bukti (ketiga run berstatus `SUCCESS` / "Setup completed successfully."):

  | Game | `[MAT] NOT FOUND` | `[MAT] PNG NOT FOUND` | Warning "Could not find" (file berbeda) | Image terpakai yang hilang di hasil |
  |---|---|---|---|---|
  | WuWa (Changli) | 8 | 0 | 78 (18) | 0 |
  | Endfield (Yvonne) | 0 | 0 | 74 (21) | 0 |
  | NTE (Nanally) | 9 | 3 | 106 (27) | 4 |

- Worker sendiri sudah tahu: di run NTE ia mencetak `Unresolved texture files` berisi 47 image,
  lalu tetap menulis `SUCCESS`.
- Lokasi: `setup_wizard/services/isolation/isolated_runner.py:246-248` (daftar `missing` hanya
  dicetak) dan `:283-289` (status ditulis tanpa melihat `missing`).
  Sisi Blender utama: `services/isolation/isolation_service.py:361-364` hanya membedakan
  `rig_ui_errors`.
- Akar yang lebih luas: error ditelan (`except ...: pass` atau `print("... Notice ...")`), jadi tidak
  ada yang sampai ke status akhir. Contoh nyata: B-07, B-08.

### B-04 — NTE: tekstur dicari hanya di folder karakter
- Bukti: `[MAT] PNG NOT FOUND` untuk `T_player_010_nanally_face_d.png`,
  `T_player_010_nanally_eyes_d.png`, `T_player_010_nanally_hair_02_d.png`.
  Rip NTE 1.4 menaruh `face_d` di `Nanally swimsuit/`, `eyes_d` di `Nanally fashion 3/`, matcap di
  `Texture/CoreMaterials/MATCAP/`. `hair_02_d` tidak ada di zip sama sekali.
- Lokasi: importer UEFormat (add-on terpisah) `io_scene_ueformat/importer/logic.py:1311`, dan
  `setup_wizard/utils/texture_utils.py:151` (`fix_missing_textures` hanya memindai folder karakter,
  plus folder induk bila namanya `textures`/`materials`).

### B-05 — Shader NTE bawaan menunjuk file yang tidak ada
- Bukti: 27 nama file berbeda dicari dan tidak ketemu, antara lain matcap
  `164114drymnrry3mcl3zwc.png`, `223748y0gzz6qqs0upd52p.png`, `Matcap05.png`,
  `T_Matcap_Silk_2.hdr`, `T_ramp_019_night_dusk.hdr`; 18 tekstur karakter lain
  (`T_player_019_mint_*`); `Avatar_Griseo_C2_Texture_Body_Lightmap.tga`; dan `common_face_d.png`
  dengan path absolut pembuat shader (`M:\...`).
- Di file hasil, 4 image yang benar-benar dipakai material tetap hilang.
- Lokasi: `setup_wizard/shaders/nte/YH Shader.blend`.

### B-06 — Tekstur shared shader dicari di folder yang salah
- Bukti: Blender `file.find_missing_files` (dipanggil di `utils/texture_utils.py:182`) mencari image
  milik shader di folder karakter: WuWa 18 file (SDF wajah, `T_*XingStar_D`, highlight, `T_HDMF*_EM`,
  `Face_Blush`), Endfield 21 file (matcap, `PreIntegratedFGD`, HDRI, `*_RD`). Sebagian pencarian
  bahkan diarahkan ke `setup_wizard\character_rig_setup` (Endfield 61 baris, NTE 55 baris).
- Hasil WuWa dan Endfield tetap bagus dan 0 image terpakai yang hilang, jadi kemungkinan besar
  noise. Belum dibuktikan bahwa tidak ada efek yang hilang (highlight mata, bintang resonator).

### B-07 — WuWa: merge eye highlight gagal diam-diam
- Bukti: `[WUWA HEAD] Notice merging eye highlight: 'WW_OT_SetUpHeadDriver' object has no attribute 'context'` (2×).
- Lokasi: `setup_wizard/set_up_head_driver.py:729` memakai `self.context`; error ditelan di `:730-731`.
- Dampak visual belum dicek.

### B-08 — Endfield: `Child Of` inverse `HC` tidak diset
- Bukti: `[AKE SETUP] Notice setting HC Child Of inverse: Error: Object 'HC' cannot be selected because it is not in View Layer 'ViewLayer'!`
- Lokasi: `setup_wizard/set_up_head_driver.py:968-973` (jalur `bpy.ops` + seleksi; error ditelan).
- Belum dicek apakah hanya terjadi di mode headless.

### B-09 — Endfield: importer FBX native gagal
- Bukti: `io.fbx ERROR Failed to import FBX file '...Yvonne.fbx': 'Failed to load'`, lalu
  `[FBX IMPORT] Imported with Python FBX fallback`. Fallback bekerja; user tidak diberi tahu.

### B-10 — Endfield: warning Invalid driver
- Bukti: 193 baris `anim.driver WARNING Invalid driver` (`isaac FaceRig` 109, `rig.002` 84) dan
  4× `Failed to add relation "Child Of"` saat face rig digabung ke rig utama.
- Belum dicek apakah driver invalid tersisa di file hasil. Terkait: 0 driver shape key padahal mesh
  wajah punya 237 shape key (PRD bagian 9).

### B-11 — `ID user decrement error` pada compositor
- Bukti: `lib.id ERROR ID user decrement error: NTCompositing Nodetree...` (Endfield 2×, NTE 1×).
- Hitungan user datablock salah saat setup compositor. Risiko: datablock yatim atau hilang saat
  simpan. Lokasi persis belum dicari.
- **Hasil penelusuran (16 Nov 2026).** Dilacak per pemanggilan fungsi pada setup Endfield. Sumbernya
  `services/compositor_sources.py: copy_scene_compositor` (dipanggil `misc_final_steps.py:175`): compositor
  shader lama disimpan pada scene, jadi satu scene dimuat sementara dengan `bpy.data.libraries.load`,
  node-nya disalin, lalu scene itu dihapus. Node tree milik scene sementara itu tiba dengan **0 user**
  (hitungan Blender sendiri saat memuat file lama), sehingga penghapusan scene memicu pesan tersebut.
- Tidak ada yang rusak: tree itu hanya milik scene sementara, compositor scene user adalah tree lain
  (`Compositing Nodetree.001`, 1 user) dan tetap utuh. Tree yatim tidak ikut tersimpan.
- Dicoba: menghapus tree lebih dulu sebelum scene. Tree yatim hilang, tetapi pesannya tetap muncul
  (pelepasan pointer juga mengurangi hitungan), jadi perubahan di file inti itu dibatalkan. Dari Python
  hitungan user tidak bisa dibetulkan.
- Tindakan: di Setup Report pesan ini sekarang **catatan** (`compositor_import`), bukan peringatan.
  `ID user decrement error` untuk datablock lain tetap peringatan. Endfield kini berstatus `SUCCESS`.

### B-12 — Bone wajah Rigify tidak ditemukan
- Bukti: `jaw DEF-jaw not found` (Endfield, NTE); `left_eye DEF-eye.L not found`,
  `right_eye DEF-eye.R not found` (NTE).
- Kemungkinan noise, karena wajah memakai face rig/shape key sendiri. Belum dibuktikan.

## Putaran uji kedua (16 Nov 2026): karakter lain
Setup + semua fitur Animate dijalankan pada karakter yang belum pernah diuji: WuWa **Jinhsi** dan
**Carlotta**, Endfield **Laevatain** (model PMX, jalur impor berbeda), NTE **Mint swimsuit**; lalu ketiga
karakter lama diulang. Skrip: `E:\Keshii\Dev\test-runs\run_tests.py WUWA_JINHSI ...` (hasil di
`test-runs\runs2\`) dan `smoke_features.py` (Performance Mode, Shorts Ready 5 format × 3 framing,
cahaya/background, walk, AE easing, sway, spring, ragdoll, idle, pose library antar karakter, batch).
FPS diukur di Blender berjendela (viewport Rendered, walk diputar):

| Karakter | Setup | Report | FPS mode ringan mati → nyala (+ spring) | Uji fitur |
|---|---|---|---|---|
| Jinhsi | 27 dtk | 3 warning (tekstur shared shader) | 9 → 65 (60) | 19/19 |
| Carlotta | 32 dtk | 1 warning | 8 → 59 (54) | 19/19 |
| Laevatain (PMX) | 48 dtk | SUCCESS | 4 → 42 (40) | 20/20 |
| Mint swimsuit | 31 dtk | 3 warning (material tanpa data) | 6 → 40 (39) | 20/20 |
| Changli, Yvonne, Nanally (ulang) | 26–37 dtk | sama seperti sebelumnya, Nanally kini 5 warning (lihat B-16) | - | 19–20 |

Catatan cara uji: putaran pertama memakai `rig.animation_data_clear()` untuk mereset pose. Itu ikut
menghapus driver IK/FK Rigify, sehingga beberapa "kegagalan" (pose library 34°) ternyata salah skrip,
bukan bug add-on. Reset yang benar: `rig.animation_data.action = None`.

### B-13 — Folder outfit selain yang dasar mematikan pencarian tekstur
- Bukti: setup `Mint/Mint swimsuit` → log `Missing images looked up in the rip: 43 wanted, 0 files found`,
  padahal `T_player_019_mint_face_d1.png` ada di folder saudara `Mint/Mint`.
- Sebab: `texture_search._character_parent` hanya mengenali outfit bila folder saudara diawali nama folder
  terpilih (`Nanally` → `Nanally swimsuit`). `Mint swimsuit` tidak menjadi awalan `Mint`.
- Perbaikan: folder juga dianggap outfit bila namanya dan nama saudaranya diawali nama folder karakter
  induk. Setelahnya: 5 file dipinjam, warning tekstur Mint 6 → 0. Tes: `test_f0_3_texture_search.py`.

### B-14 — Cabang rambut bergoyang dua kali
- Bukti: setelah Bake Spring pada walk, tulang `Bn_l_hairBB_005` (Mint) dan `Hair_base_F_002_jnt錘`
  (Laevatain) melenceng 94–100° dari posisi tanpa spring, padahal batasnya 50°.
- Sebab: rantai cabang disimulasikan terhadap induk yang *diam*, tetapi saat diputar induknya ikut
  bergoyang (sampai 50°), sehingga kedua belokan menumpuk. Rig WuWa jarang bercabang, jadi tidak terlihat.
- Perbaikan: cabang dihitung dari matriks induk yang sudah disimulasikan pada frame yang sama.
  Tes: `f2_3_sway_spring_blender.py` (rantai bercabang, 97,5° → 50,0°).

### B-15 — Tulang mata ikut bergoyang
- Bukti: `+EyeBone L/R A01` (Laevatain PMX) ada di koleksi `Clothes`; `ORG-EyeEffectCase` (Changli) di `Hair`.
  Spring/sway akan menggoyang mata. Penggolongan ini dari setup upstream.
- Perbaikan (modul fork): `sway_spring.chains` melewati tulang bernama mata (`eye`, 目, 瞳). Di tujuh rig
  yang diuji tidak ada tulang rambut/baju sungguhan bernama demikian.

### B-16 — Material tanpa file data, report tetap SUCCESS
- Bukti: rip Mint swimsuit tidak punya `MI_player_019_mint_swimsuit_01/02/03.json`. Pencocokan longgar
  importer NTE (per kata, mis. "mint") memberi material baju renang data material bulu mata, yang
  memakai tekstur **wajah**. Report: `SUCCESS`, hanya catatan "material file not found".
- Perbaikan: (1) bila tekstur bernama sesuai pola ada (`MI_x` → `T_x_d/_m/_n/_id`), `texture_search`
  membuat file data material pengganti di folder temp (bukan di rip); `swimsuit_03` kini memakai
  teksturnya sendiri, dan mata Nanally kini memakai tekstur matanya sendiri. (2) Material yang tetap tanpa
  tekstur dasar dan dipakai mesh karakter menjadi **warning** "Material without data". Nanally kini
  menampilkan 4 warning ini: itulah sebab badannya hitam (tekstur memang tidak ada di rip).
- Sisa: `swimsuit_01`, `swimsuit_02`, `swimsuit_hair_01` (Mint) tetap bertekstur salah karena teksturnya
  tidak ada di rip; report memberi tahu.

### B-17 — Framing Face memotong wajah
- Bukti: render uji lipsync (R1.8) Yvonne dengan framing **Face**: bingkai berisi tanduk dan dahi, wajah
  terpotong di hidung sehingga mulut tidak terlihat. Penyebab: framing Face = 16 % teratas bounding box mesh;
  tanduk Yvonne menambah sekitar 30 cm di atas kepala (Laevatain: telinga/rambut sekitar 20 cm).
- Perbaikan (`shorts_ready._face_box`): framing Face diletakkan di **tulang mata** (`eye.L/R`, `Eye.L/R`,
  `Bon_eyeball_*` di NTE): dari dagu sampai ubun-ubun, dengan tinggi kepala = tinggi mata / 6,5 (proporsi
  anime sekitar 7 kepala, mata di tengah kepala). Rig tanpa tulang mata memakai cara lama.
  Mata karakter NTE lebih rendah dari tengah kepala, jadi batas atas juga mencakup ujung kontrol `head` bila
  tulang itu membentang di kepala (ditemukan lewat smoke test Nanally/Mint, 16 Nov 2026).
- Dicek di 7 karakter (Changli, Yvonne, Nanally, Laevatain, Jinhsi, Carlotta, Mint), rasio 9:16 dan 1:1: wajah
  utuh dari dagu sampai atas kepala. Tes F1.3 tetap 39/39; smoke test 7 karakter 0 gagal.

### B-18 — Poni masuk ke wajah, rambut menembus hood (laporan Kyoushvi, Fluorite)
- Laporan: "apakah collision masih belum berfungsi? kenapa rambut masih tembus kekepala?" (Fluorite, Endfield,
  setelah Bounce + Bake Spring dengan *Collide with Body* menyala).
- Terukur di salinan file Kyoushvi: 301 vertex poni masuk kulit wajah sampai 1,6–2,2 cm di frame 385 (saat pose rest
  hanya 7–18 vertex akar rambut). Di frame 379 helai rambut mencuat di atas hood dan pinggiran hood melorot menutupi mata.
- Penyebab:
  1. Tulang kepala Rigify (`DEF-spine.006`) hanya 4,1 cm, jadi kapsul kepala hanya bola kecil di pangkal kepala.
     Dahi dan wajah tidak tercakup.
  2. Helai yang berakar di dalam kapsul (semua poni) memang dilewati kapsul itu, supaya akarnya tidak terdorong.
     Jadi poni tidak pernah bertabrakan dengan kepala sama sekali.
  3. Mesh yang menjulur ke belakang titik putar bone (akar poni di atas kulit kepala, hood yang membungkus kepala)
     berputar ke arah berlawanan saat bone berayun 20–27°, menembus kulit kepala/hood.
- Perbaikan (`sway_spring.py`):
  1. **Collider wajah**: kulit wajah dan mata karakter sendiri (poligon bermaterial face/skin/eye, atau mesh
     ber-shape-key yang berbobot penuh ke kepala), tanpa poligon rambut, hanya di sekitar kepala. Mata ikut supaya
     rongga mata tidak jadi lubang. Bekerja untuk mesh wajah terpisah (Endfield, NTE) dan satu mesh seluruh
     karakter (WuWa, PMX). Bone kepala dipilih dari bobot vertex (`DEF-spine.006`, `ORG-head`, `頭`, ...). Uji di
     dalam/luar: sinar dari pusat kepala ke titik, dibanding permukaan terluar ke arah itu.
  2. **Yang dijaga**: ujung dan tengah tiap bone (minimal 1,2 cm dari wajah) dan sampai 8 titik mesh helai itu
     sendiri, sisi yang paling dekat ke wajah (minimal 4 mm). Helai rambut lebih lebar dan tebal dari bone-nya dan
     ikut berputar, jadi bone saja tidak cukup (poni tengah Fluorite tetap masuk 2,3 cm walau ujung bone-nya 2,6 cm
     di luar). Titik mesh hanya diambil dari bagian luar helai (≥ 40 % panjang bone): titik dekat pivot memaksa
     seluruh helai berputar jauh dan melemparnya menembus pinggiran hood (terlihat di render, lalu diperbaiki).
     Tidak ada jarak yang lebih besar dari jaraknya saat rest, jadi kepala yang diam tidak mendorong apa pun.
  3. **Batas ayunan**: bone yang mesh dominannya (bobot ≥ 0,5) jelas berada di belakang titik putar hanya boleh
     berayun sejauh menggeser mesh itu 1,2 cm (bobot × jarak). Bobot transisi biasa antar-bone tidak dihitung
     (percobaan pertama ikut menghitungnya dan membatasi rok Changli ke 4°).
  4. Dorongan keluar dari badan/wajah tidak lagi menambah kecepatan (tidak memantul dari kulit).
- Hasil (walk Happy, Bake Spring preset Hair, rambut + baju; vertex mesh rambut/baju yang masuk wajah melebihi posisi
  rest + 3 mm, 1 dari 4 vertex, tiap 2 frame). Wajah terdeteksi di kedelapan karakter; di karakter yang walk-nya
  memang tidak membuat rambut masuk wajah, hasilnya tidak berubah:
| Karakter | Collider wajah (bone) | Bone dibatasi ayunannya | Masuk wajah tanpa → dengan tabrakan | Terdalam | Waktu bake |
|---|---|---|---|---|---|
| Changli (WuWa) | ya (`ORG-head`) | 0 dari 146 | 0 → 0 | 0,00 → 0,00 cm | 21,8 → 27,6 dtk |
| Jinhsi (WuWa) | ya (`ORG-head`) | 4 dari 94 | 0 → 0 | 0,00 → 0,00 cm | 14,0 → 17,3 dtk |
| Carlotta (WuWa) | ya (`ORG-head`) | 7 dari 143 | 0 → 0 | 0,00 → 0,00 cm | 14,5 → 18,5 dtk |
| Yvonne (Endfield) | ya (`DEF-spine.006`) | 11 dari 90 | 4609 → 3 | 6,70 → 0,35 cm | 11,4 → 15,2 dtk |
| Fluorite (Endfield) | ya (`DEF-spine.006`) | 4 dari 42 | 10513 → 0 | 5,26 → 0,00 cm | 8,8 → 11,1 dtk |
| Nanally (NTE) | ya (`DEF-spine.006`) | 2 dari 85 | 0 → 0 | 0,00 → 0,00 cm | 16,1 → 20,8 dtk |
| Mint (NTE) | ya (`DEF-spine.006`) | 6 dari 124 | 0 → 0 | 0,00 → 0,00 cm | 16,8 → 21,2 dtk |
| Laevatain (Endfield PMX) | ya (`DEF-spine.006`) | 3 dari 81 | 0 → 0 | 0,00 → 0,00 cm | 40,8 → 45,1 dtk |
- Fluorite dengan animasinya sendiri (Bounce + Lipsync, 614 frame, preset Soft), diukur terpisah dengan jarak
  terdekat ke kulit + mata (bukan dengan collider itu sendiri), tiap 3 frame: poni masuk wajah di 132 → 5 dari 205
  frame, terdalam 1,72 → 0,07 cm. Render 8 frame sepanjang animasi + frame 379: helai yang mencuat di atas hood
  (frame 379, 550) hilang, tidak ada helai menembus pinggiran hood. Bake 9 → 10 detik.
- Tes: `r1_revision_blender.py` bagian B-18 (kepala bola ber-shape-key dengan tulang kepala pendek seperti Rigify,
  kepala mengangguk cepat): tanpa tabrakan poni masuk 1,7 cm, dengan tabrakan 0,0 cm; helai tebal yang mesh-nya
  0,8 cm lebih dekat ke wajah daripada bone-nya: 2,3 → 0,0 cm; kepala diam tanpa gravitasi tidak mengubah apa pun;
  mesh 6 cm di belakang pivot membatasi ayunan ke 11,5°. R1 77/77.

## Revisi R2 (17 Nov 2026)

### B-19 — Dance dengan Chest Bounce mati menghapus kunci dada hasil bake
- Ditemukan saat menggabungkan cabang R2 (dada di lapisan bounce) ke `kyoushvi/main`: setelah setiap Make Dance,
  `secondary.refresh_after_motion` memperlakukan dance seperti walk. Dengan Chest Bounce mati ia "membersihkan" dada di
  rentang dance, sehingga kunci dada hasil *Bake Chest* di frame itu hilang tanpa pesan.
- Perbaikan (`abcec2e`): dance tidak lagi membake ulang atau menghapus dada; ayunan dadanya ada di lapisan bounce,
  pegas dada mengikuti action rig sendiri. `results.chest_span()` membaca rentang bake dari tag `ky_chest` tiap kontrol,
  `results.layer_chest_span()` dari lapisan dance.
- Tes: `r2_ux_blender.py` B3 ("a dance made with Chest Bounce off leaves the baked chest keys alone").

### B-20 — Update Dance tidak menyala setelah dada dance dihapus
- Bukti: Make Dance (Chest Bounce menyala) → *Clear Chest* atau *Clear Hair & cloth* → ayunan dada lapisan hilang,
  tetapi catatan dance masih `chest: true`, jadi tombol Motion tetap "Make Dance" (tidak menyala) dan user tidak tahu
  dance-nya kini tanpa dada.
- Perbaikan (`aef5679`): `results.chest_left_dance()` menandai catatan dance "tanpa dada" setelah kedua Clear itu;
  dengan Chest Bounce menyala tombol menjadi **Update Dance**, dan menekannya mengayunkan dada lagi.
- Tes: `r2_ux_blender.py` B4 (untuk `clear_hair_cloth` dan `clear_chest`).

### B-21 — Walk 2x terlalu cepat di scene 60 fps
- Ditemukan 17 Nov 2026 saat mengukur Chest Bounce R3 di harness (scene hasil setup 60 fps).
- `walk_generator.py`: *Cycle Length* (`ky_walk_cycle`, default 26; Happy 20, Cute 18) dan nilai `cycle` per gaya adalah
  frame untuk dua langkah, ditulis dengan anggapan 30 fps. Di 60 fps, Happy melangkah sekitar 6 kali per detik dan
  badan naik-turun 3,4 cm dalam 5 frame; dada (F2.8) ikut bergerak sekeras itu.
- Arah perbaikan: simpan panjang siklus dalam detik (atau kalikan fps / 30) dan tampilkan frame yang dipakai. Ditunda
  atas keputusan Kyoushvi ("Later").
- Perbaikan (20 Nov 2026, S1-30, D-6): `ky_walk_cycle`, `ky_idle_breath` dan `ky_overlap_delay` kini dalam detik
  (Casual 26/24 dtk, napas 4 dtk, Delay 2/30 dtk). Di bawah slider tertulis frame dan langkah/napas per menit di fps
  scene. File lama diubah saat dibuka (migrate). Terukur: Casual 110,8 langkah/menit dan 14,6 napas/menit di 24, 30
  dan 60 fps (selisih 0 %); dulu 138,5 di 30 fps dan ±277 di 60 fps. Tes: `tests\kyoushvi\s1_30_walk_idle_blender.py`,
  `specs/S1-30.md`.

### B-22 — Kelingking dan jempol salah arah saat Fist (laporan Kyoushvi, Fluorite)
- Laporan: "ada error di jari kelingking dan jempol ketika ku geser ke genggam" (Fluorite, tangan kanan, Fist 1).
- Penyebab dan perbaikan: `specs/F2.10.md`, bagian "Perbaikan: kelingking dan jempol salah arah". Arah tutup kini dibaca
  dari kurl Rigify sendiri; posisi kepal jempol dicari di rig. Slider lama: tombol *Update Hand Sliders*.

### B-23 — Rambut NTE tidak bergerak dan tidak bertabrakan (laporan Kyoushvi, Elyms)
- Laporan (19 Nov 2026): "untuk char NTE, physics dan collision dari rambutnya tidak bekerja" (file 12, Elyms).
- Bukti: koleksi bone `Hair` rig Elyms berisi 0 bone; 131 bone rambut `Bn_liuhai_*` (poni, 刘海), `Bn_binfa_*` (鬓发),
  `Bn_suifa_*` (碎发), `Bn_houfa_*` (后发), `Bn_dingfa_*` (顶发) ada di `Other`. Spring/sway/tabrakan (`sway_spring.chains`)
  hanya membaca koleksi Hair/Clothes, jadi rambut tidak tersentuh; hanya rok (`qunbai`) yang bergerak.
- Penyebab: classifier NTE (`nte_rig_script.py`) hanya mengenali `hair`, `headline`, `bone00`, `ahoge`. Juga terlewat:
  Nanally `Bn_m_hariB*` (salah ketik "hair" di file game), Mint `Bn_*_piaodai_*` (pita), Elyms `hudiejie`/`huajie`/`jie`
  (pita/simpul).
- Perbaikan: `kyoushvi/physics_bones.py` (`kind_of`: kata pinyin rambut/kain; bagian kaku seperti `bijia`, `lalian`,
  `gongpai`, `tuishi` sengaja tidak). Setup NTE memakainya; rig lama dirapikan otomatis (`file_unfiled`) saat Make
  Spring / Make Sway / bake ulang. Tes: `tests\kyoushvi\nte_hair_bones_blender.py`. Di file Kyoushvi: 131 bone rambut
  (29 rantai) + 52 bone pita masuk Hair/Clothes; dengan badan diam rambut tenang (median 2,7°), saat kepala berputar
  rambut mengayun dan tidak menembus wajah (render sebelum/sesudah).

### B-24 — Rambut terlalu liar dan menembus dada (laporan Kyoushvi, Elyms)
- Laporan (19 Nov 2026, setelah B-23): "rambutnya terlalu liar", "ada rambut yang tembus ke dada".
- Liar: rambut dan rok memakai satu Feel (`ky_spring_preset`); Kyoushvi memilih Soft untuk rok, jadi rambut ikut Soft.
  Diukur di animasinya (ujung untaian vs posisi tanpa spring, semua untaian dan frame): Soft median 9,2° (p99 45),
  Hair 13° (p99 63). Uji gerak yang sama di Nanally/Changli: sama liarnya, jadi bukan khas Elyms. Dua percobaan mengubah
  model (redaman relatif ke gerak badan, kekakuan per panjang bone) justru lebih buruk (median 17-25°) dan dibatalkan.
  Penenang utama: redaman (redaman 0,3 lebih liar walau lebih kaku).
- Perbaikan (keputusan Kyoushvi: Feel terpisah + Calm): preset **Calm** (kaku 0,5, redam 0,65; median 3,6°, p99 20,5);
  Feel rambut sendiri `ky_spring_preset_hair` (default Calm), `ky_spring_preset` kini Feel baju. Make Spring dengan
  Bones = Both mem-bake tiap bagian dengan Feel-nya; catatan per bagian. Magic memakai Feel rambut.
- Dada: kapsul `DEF-breast` hanya 1,9 cm, kapsul dada 6,3 cm; 196 dari 575 titik rambut dekat badan masuk > 5 mm
  (median 1,2 cm). Kini permukaan terluar dada/punggung (kulit atau baju, poligon yang ber-weight ke spine.001-003 /
  breast) jadi collider seperti wajah (B-18): `sway_spring.torso_shell`. Hasil: 0 dari 575.
- Tes: `tests\kyoushvi\b24_hair_calm_blender.py` (8 cek). `r2_ux` diperbarui (baris Hair feel / Cloth feel).

### B-25 — Rambut sedikit bergetar (laporan Kyoushvi, Elyms, setelah B-24)
- Laporan (19 Nov 2026): "rambut masih agak sedikit jittery".
- Bukti (file 12, Calm): animasi badan tidak menambah getaran (rotasi kepala sumber dan hasil Copy Motion sama halus).
  Getaran cepat (periode < 5 frame; rasio RMS beda-2 / beda-1 deviasi > 1,2) hanya pada bone yang menyentuh collider:
  poni `liuhai_m_Ac02` / `liuhai_r_B01` (wajah, B-18) dan rambut samping `binfa_l_A03` (dada, B-24). `binfa_l_A03`
  berkedip masuk-keluar kontak, dengan lonjakan dorongan 9-12 mm saat titiknya melewati tepi lengkung dada (permukaan
  terluar yang dilihat dari dalam dada melompat).
- Perbaikan: (1) saat kontak, kecepatan ke arah permukaan dibuang (dulu tetap disimpan: menekan lalu didorong lagi tiap
  frame); (2) filter 1-2-1 pada rotasi hasil bake (`_smoothed`): getaran 2-3 frame hilang, ayunan 8 frame tetap 85 %.
  Hasil: bone terburuk 1,44 -> 1,00, wobble p99 4,8 -> 3,3 mm; tembus dada tetap 0 dari 575.
- Tes: `tests\kyoushvi\b24_hair_calm_blender.py` (dada dua lengkung berayun menyentuh rambut: rasio < 1,0).

### B-26 — Copy Motion: mata tidak ikut (laporan Kyoushvi, Fluorite → Elyms)
- Laporan (20 Nov 2026): "motion mata tidak tercopy sama sekali".
- Penyebab: tiap game menggerakkan mata dengan cara sendiri, dan Copy Motion hanya menyalin kontrol badan + shape key
  wajah. Endfield memutar bola mata (`ORG-eye.L/R`) ke bone target `Eye-Track-Master` (5 cm di depan wajah,
  sumbu Z lokal = -Z rig); NTE menggeser kontrol face rig `CTRL-Eye-Aim` (±1 cm, sumbu X lokal = -X rig) yang
  men-drive key `look_*`. Bone target dan kontrol itu bukan kontrol badan, dan tidak ada key bernama sama.
- Perbaikan (`kyoushvi/eye_gaze.py`): arah lirik disimpan per frame (samping, atas) dalam sumbu rig, dibaca dari bola
  mata (putaran dari rest di ruang kepala; 25° = lirik penuh) atau dari key look (arah tiap key diukur dari gerak
  vertexnya; hanya key yang searah sumbu, ≤ 14°: key diagonal Elyms hanya 23° dari samping dan menambah dua key
  sumbu). Di tujuan kontrol matanya diuji (digeser sedikit ke dua arah dari 0, mata dibaca) lalu lokasi tiap frame
  diselesaikan. Key look sumber tidak disalin dua kali.
- Hasil di file asli (dibuka tanpa disimpan): Fluorite → Elyms selisih ≤ 0,01 lirik penuh (frame 110: diminta
  0,56/0,10, didapat 0,56/0,10); Elyms → Fluorite ≤ 0,01 (sebelum probe dari 0: +7 %).
- Tes: `tests\kyoushvi\r5_eyes_blender.py` (17 cek, termasuk Yvonne → Nanally).

### B-27 — Make Dance: kaki duduk berubah (laporan Kyoushvi, Elyms, file `NOVEMBER\13`)
- Laporan (21 Nov 2026, dua screenshot): "setelah ku beri motion dance kenapa kakinya langsung begitu?" Elyms duduk di
  lantai (kaki FK, lutut naik dan terbuka); setelah Make Dance kakinya berubah di frame 1.
- Bukti (file 13, dibuka tanpa disimpan): sejak S1-31 Make Dance mengubah kaki FK yang diam ke IK dan menaruh
  `foot_ik` di kaki FK. Telapak tetap (0 cm), tetapi **lutut bergeser 36-45 cm**: arah lutut IK (`thigh_ik`, pole
  mati) tidak disamakan. Tiga perbaikan jalur IK dicoba (samakan putaran `thigh_ik`; tahan `IK_Stretch`; mulai solver
  dari tekukan FK); rig sintetis jadi tepat, Elyms tetap 2-4 cm dan memendek 3-8 %. Penyebab dasarnya: engsel IK
  Elyms menekuk **ke samping** (B-28), jadi pose FK-nya tidak bisa diulang di IK.
- Perbaikan (arsitektur): kaki **tetap FK**. Lapisan Dance menambah putaran paha, betis dan telapak di setiap frame
  supaya telapak tetap di tempat: diukur pada grid key Dance (6 per ketukan) tanpa dan dengan lapisan, gerak pinggul
  diinterpolasi seperti kurva auto-clamped Blender, lalu dua tulang diselesaikan tepat (panjang tulang tetap, lutut di
  bidang tekuknya sendiri, telapak menghadap seperti semula). Kaki FK yang beranimasi kini juga bisa (dulu Make
  ditolak). Strength diubah: key kaki dipakai ulang (selip Elyms 0,3-1,1 mm di Strength 0,5-2).
- Hasil Elyms (Chill, 280 frame): telapak bergeser ≤ 0,53 mm, bidang lutut ≤ 1,6°, panjang tulang 0,000 mm, Make 2,3
  dtk (sebelum sampling 5,5 dtk).
- Tes: `tests\kyoushvi\s1_31_dance_blender.py` L3-L7 (diperbarui: kaki tetap FK) dan N1-N4 (pose duduk).

### B-28 — Kaki IK NTE menekuk ke samping (ditemukan saat B-27)
- Bukti (Elyms, file 13, pose rest, `foot_ik` diangkat 25 cm): lutut kiri bergeser +17,4 cm di X, kanan -18 cm (ke
  samping, bukan ke depan), panjang paha 0,34 vs 0,42 m (IK Rigify selalu `use_stretch`, `ik_stretch` 0,1). Sumbu X
  tulang kaki Elyms menghadap ±Y (depan-belakang), sedangkan Rigify mengunci `MCH-shin_ik` di y/z (engsel X).
- Penyebab: leg Rigify `automatic` mengambil engsel dari bidang kaki saat rest (`rigify.utils.bones.compute_chain_x_axis`).
  Bila lutut menyimpang kurang dari ±panjang paha/100 dari garis pinggul-pergelangan (±2 mm), Rigify memakai sumbu X
  paha metarig, yaitu roll Bip001 yang ditinggalkan Expykit. Lutut Elyms hanya 0,3 mm di depan garis itu. Nanally
  (10,8 mm) dan Mint (7,9 mm) cukup menekuk ke depan, jadi tidak kena (diukur: maju 23,7 / 25,0 cm, samping 0,0 cm).
  Roll yang benar saja tidak cukup: IK Blender tidak bisa menekuk rantai yang benar-benar lurus (kaki 0 mm memendek ke
  74 % tanpa menekuk), dan lutut yang menekuk ke samping (X-leg) tetap memberi engsel samping apa pun roll-nya.
- Dampak ke Walk (rig Elyms lama): lutut tidak pernah maju (0,0 cm), bengkok ke samping 1,6-2,4 cm; Changli maju 16,4 cm.
- Perbaikan: `kyoushvi/leg_hinge.ensure_forward_knees`, dipanggil `nte_rig_script.py` pada metarig sebelum Rigify
  generate. Kaki yang tekukan depannya < 0,5 % panjang pinggul-pergelangan, atau menekuk > 10° ke samping, mendapat
  lutut di depan garis itu pada tinggi yang sama (hanya lutut yang bergeser, Elyms 4,1 mm; pinggul, pergelangan dan
  bone lain tetap) dan roll paha/betis ke engsel depan. Kaki yang sudah menekuk ke depan tidak disentuh: rig Nanally
  dan Mint dari setup ulang identik dengan hasil lama (843 / 935 bone). WuWa/Endfield tidak lewat kode ini.
- Hasil Elyms (setup harness `runs2\NTE_ELYMS`, kasus baru di `run_tests.py`): lutut IK maju 25,6 cm, samping 0,0 cm,
  paha 93 % (WuWa/Endfield 94-96 %); Walk maju 16,3 cm, samping 0,6 cm.
- Rig yang sudah di-setup tidak diperbarui otomatis (keputusan dan alasannya di `UNTUK-KYOUSHVI.md`): Set Up ulang.
- Tes: `tests\kyoushvi\b28_nte_knee_blender.py` (sintetis + harness Nanally, Mint, Elyms, Changli, Yvonne;
  `R28_SKIP_HARNESS=1` = sintetis saja).

### B-29 — Kapsul kaki membengkak karena kain (laporan Kyoushvi, Elyms duduk, file `NOVEMBER\13`)
- Laporan (21 Nov 2026, screenshot): "coba bantu atasi cloth yang tidak sesuai ini".
- Bukti (file 13, dibuka tanpa disimpan): `sway_spring.body_colliders` mengambil radius kapsul tiap tulang badan dari
  persentil ke-25 jarak vertex terdekat di **semua** mesh. Di sekitar paha bawah Elyms mantel/roknya lebih banyak
  daripada kulit: `DEF-thigh.L.001` = 29,1 cm (kulit 5,2 cm). Changli: betis 11,2 cm (kulit 4,1), paha bawah 10,0 cm.
  Kain di situ didorong sampai 30 cm dari kaki, atau (pangkalnya "di dalam" kapsul saat rest) tidak bertabrakan sama
  sekali.
- Perbaikan: radius kaki (`DEF-thigh*`, `DEF-shin*`) paling besar 1,4 × permukaan terdalam di sekeliling tulang
  (vertex terdekat per 16 sektor sudut × 4 ruas, median). Kaki tanpa kain tidak berubah (rasio 0,8–1,4 di karakter
  harness); kepala/badan tidak disentuh (permukaan terdalamnya mulut atau lapisan dalam).
- Tes: `tests\kyoushvi\b29_skirt_leg_radius_blender.py` (paha dalam mantel 30 cm → kapsul ≤ 1,4 × kulit;
  kaki telanjang tetap; ekor mantel bertabrakan dengan paha). Rok yang menembus paha saat duduk: R7.

### B-30 — Flake ragdoll limp `C limp@30/60` (ditemukan saat merge L-look)
- Bukti (21 Nov 2026): `tests/kyoushvi/s1_60_ragdoll_clear_blender.py` cek `C limp@30/60` sesekali gagal (139,9 / 135,9
  cm vs 154,8 cm).
- Pemeriksaan: dengan handler `depsgraph_update_post` milik `look.py` dicabut, cek itu tetap gagal; 3 run berturut-turut
  lulus (flake kontak Bullet, bukan dari L-look).
- Tindak lanjut: ditugaskan ke lane **L-ragdoll**; tingkat **Perlu cek**, status **Terbuka**.

### B-31 — Setup PMX bergaya MMD gagal di Rigify: "Bone 'spine': chain of 3 or more bones" (laporan Kyoushvi)
- Bukti (1 Des 2026): `小刻_运动服.pmx` (Endfield, nama tulang standar MMD: センター, 下半身, 上半身, 上半身1, 上半身2,
  首, 頭) gagal di `rig_character`: `RIGIFY ERROR: Bone 'spine': Input to rig type must be a chain of 3 or more bones`.
  Import PMX sendiri berhasil (23 dtk); Setup Report menandai semua langkah gagal karena setup berhenti di rig.
- Penyebab: di rig MMD, `下半身` mulai di pinggang (titik yang sama dengan `上半身`) dan mengarah ke bawah ke pinggul.
  `utils/mmd_model_adapter._normalize_armature` menamainya `Bip001 Pelvis` apa adanya; `ake_rig_script` lalu memasang
  ekor pelvis ke kepala spine = kepalanya sendiri, tulang panjang 0 dibuang Blender, rantai spine putus.
- Perbaikan: `_normalize_armature` membalik pelvis yang mengarah ke bawah (dari pinggul naik ke kepala spine); pelvis
  yang sudah tegak tidak disentuh. Tes `tests/kyoushvi/pmx_pelvis_blender.py` (3 merah sebelum, 5/5 sesudah); setup
  penuh 小刻 headless: SUCCESS, rig dengan torso/hips/chest/IK, 13 mesh terikat; harness Laevatain PMX tetap SUCCESS.
- Status: **Diperbaiki, menunggu dicek Kyoushvi**.

### B-33 — Setup Endfield PMX: wajah, mata dan kulit memakai tekstur baju (laporan Kyoushvi)
- Bukti (1 Des 2026): 小刻_运动服 (kode tekstur `sweetpie`) setelah setup: wajah rusak, 面/目白/Pupil/皮肤 memakai
  `T_actor_sweetpie_cloth_01_D/N/P`. Laevatain PMX ternyata sama (wajah dan kulit memakai `laevat_cloth_01`).
- Penyebab: bagian PMX yang bukan nama wajah/rambut/mata yang dikenal memakai template Body AKE, yang node gambarnya
  berlabel `cloth_01_D/N/P`; impor tekstur Endfield memilih file berdasarkan label itu. Replacer AKE juga menyalin
  template sebagai `Avatar_PMX_<part>.001` tanpa tag PMX, jadi `apply_pmx_textures` (jalur Genshin) tidak berlaku.
  Bagian tanpa tekstur di PMX (发影, 目影: hitam alpha 0,2) jadi hitam pekat.
- Perbaikan: `mmd_model_adapter.apply_pmx_textures_endfield` dipanggil di akhir impor tekstur Endfield: tiap material
  PMX model itu memakai diffuse dari PMX-nya dan peta lain (_N, _P, _E, _M) dari file bernama sama dengan akhiran
  itu (juga `T_fx_<nama>_M`); yang tidak ada dikosongkan dan normal map dimatikan. Bagian tanpa tekstur memakai
  gambar 1x1 berwarna dan ber-alpha MMD. Tes `tests/kyoushvi/pmx_endfield_textures_blender.py` (merah sebelum,
  11/11 sesudah); setup penuh 小刻 dan Laevatain PMX headless dirender: wajah benar.
- Status: **Diperbaiki, menunggu dicek Kyoushvi**.

### B-34 — Reference video: hanya suara, gambar tidak muncul (laporan Kyoushvi)
- Bukti (2 Des 2026, Blender Kyoushvi, dibaca lewat MCP): klip `jalan jalan.mp4` terbaca (576x1024, 374 frame,
  25 fps), Movie Clip Editor di kiri memuatnya dengan `proxy_render_size = PROXY_50`, tetapi folder `BL_proxy` di
  samping video tidak ada: proxy 50 % belum/tidak pernah dibuat, panel kosong; suara tetap jalan (strip terpisah).
- Penyebab: `reference.apply_proxy_size` memasang PROXY_50 untuk setiap video tanpa melihat `proxy_ready`; pembuatan
  proxy di background (`build_proxy`, X-06) untuk klip ini tidak menghasilkan file.
- Sementara: panel diubah ke FULL di Blender Kyoushvi (video tampil).
- Perbaikan yang perlu: pakai FULL sampai proxy benar-benar ada, pindah ke 50 % setelah selesai dibuat (cek periodik
  atau saat file dibuka); catat ke Activity bila pembuatan proxy gagal; cari kenapa rebuild_proxy tidak menulis file
  untuk video ini (path dengan spasi? job background berhenti?). Tes headless: klip tanpa proxy -> FULL.
- Status: **Diperbaiki, menunggu dicek Kyoushvi** (lane ref-proxy, `tests/kyoushvi/b_34_reference_proxy_blender.py` 14/14).

### B-35 — XIYAG di Kay (file hasil lama): rambut biru, bukan pirang (laporan Kyoushvi)
- Bukti (3 Des 2026): `test-runs\ARKNIGHTS_ENDFIELD\Kay_result.blend` -> XIYAG: preset Catcher dipinjam (X-08), tapi
  rambut dan baju tetap tekstur Catcher, padahal pesan bilang "Catcher's preset with this character's textures".
  Kyoushvi: "kemarin aku coba XIYAG di KAY normal saja".
- Penyebab: penukaran tekstur donor (`_own_textures`) mencari file karakter di folder `ky_source_path`; file hasil
  yang dibuat sebelum rig menyimpan path itu tidak punya, jadi 0 gambar ditukar. Teks kartu tidak melihat jumlahnya.
- Perbaikan: `shader_choice._texture_folder`: tanpa `ky_source_path`, folder bersama gambar game karakter itu sendiri
  di disk (Kay: `kay\other tex` + `kay\textures` -> `kay`). Jumlah tukar disimpan di rig (`ky_shader_donor_swapped`);
  bila 0 kartu menulis "its own textures (this character's texture files were not found)". Tes
  `tests/kyoushvi/xiyag_donor_blender.py` (3 cek merah sebelum, 18/18 sesudah). Kay_result.blend tanpa path: 34
  gambar ditukar, rambut pirang (render `test-runs\ARKNIGHTS_ENDFIELD\renders\X-11_kay_three_shaders.png`).
- Status: **Diperbaiki, menunggu dicek Kyoushvi**.

### B-36 — Fast preview: arah lampu (empty Light) tidak mengubah shading (laporan Kyoushvi)
- Bukti (3 Des 2026): Yvonne (Endfield), "bone untuk mengatur arah lighting karakter, ketika digeser/rotate,
  lighting pada karakter harusnya berubah, tapi itu tidak". Headless di `test-runs\ARKNIGHTS_ENDFIELD\Yvonne_result.blend`:
  render Fast preview dengan lampu di depan dan di belakang sama persis (cek T3 di tes, merah sebelum perbaikan).
  Full look: modifier GN `Light` menyimpan `LightDirection = normalize(LC - LF)` (empty `LF`/`LC` anak `Light`, LF di +Z
  lokalnya), jadi arah = sumbu -Z `Light`; memutar `Light` (manual, parent, keyframe) mengubah atribut itu dan badan
  ikut berubah (Left vs Right: 56 % piksel badan Yvonne, 67 % Kay). Rambut tidak: Left vs Right hanya 5-6 % piksel
  rambut, atribut `LightDirection` rambut kosong (Yvonne; Kay dan 小刻 juga tanpa modifier `Light` di rambut).
- Penyebab: (1) Fast preview mengganti semua material karakter dengan emission rata tekstur dasar (`KY_Low_*`) dan
  menyembunyikan modifier NODES termasuk `Light`, jadi empty lampu tidak bisa mengubah apa pun di viewport. (2) Setup
  AKE upstream (`game_default_material_replacers.py`) sengaja tidak memasang modifier `Light` pada mesh rambut, padahal
  shader rambut Endfield juga membaca `LightDirection` (AKE SetUp sendiri memasangnya di semua mesh).
- Perbaikan: (1) `performance_mode`: material ringan karakter yang punya empty lampu (`light_of` =
  `shot_extras.light_objects`) melewati grup shader bersama `KY Fast Light` (satu per empty, 8 node, 4 di antaranya
  hitungan): tekstur dasar di sisi terang, tekstur x `SHADOW_TINT` (0,72; 0,66; 0,80) di sisi bayangan, dibagi
  `dot(normal dunia, arah lampu)` dengan smoothstep sempit (±0,05). Arah lampu = -Z empty lewat 3 driver simple
  expression (`-z`, tanpa Python) pada grup itu, bukan per material, jadi ikut saat digeser/diputar/dianimasikan.
  Tanpa empty lampu (NTE sebelum Use Light Direction) tetap emission rata. Full look menghapus grup + drivernya
  bersama material ringan; render tetap Full look. Pada Yvonne, arah Fast preview = `LightDirection` game (sudut
  miring, 3 komponen), Back/Front Fast preview 0,90/0,84/0,91 vs Full look 0,91/0,88/0,90, Left vs Right 51 % vs 53 %
  piksel siluet. Biaya (EEVEE headless, Yvonne, 1 sampel, tanpa bayangan): 2560x1440 median 605 ms (toon) vs 609 ms
  (rata) vs 616 ms (lampu beranimasi; tidak ada kompilasi shader ulang per frame); 1280x720 364 vs 358 ms; `frame_set`
  ±3 ms di semua mode (driver tidak terukur). (2) Setup AKE memasang `Light` di semua mesh termasuk rambut; untuk file
  lama, Look > **Use Light Direction** sekarang juga memasang modifier lampu yang dimiliki bagian lain
  (`look.unlit_meshes`), tepat setelah Armature. Rambut Front sedikit berubah (ΔE rata-rata 3-4 di piksel rambut).
  Tes `tests/kyoushvi/b36_fast_preview_light_blender.py` (16 dari 28 cek merah sebelum, 28/28 sesudah).
- Status: **Diperbaiki, menunggu dicek Kyoushvi**.

### B-37 — NoTables: "the NoTables shader file was not found", file ada di Downloads (laporan Kyoushvi)
- Bukti (4 Des 2026): Kyoushvi membuka `Downloads\Tangtang TO DISTRIBUTE.blend` di Goo Engine 5.2 dan shadernya ada,
  tapi Apply NoTables di Animate bilang tidak ada shader. Di config Blender 5.2 belum ada `notables_shader_file.json`.
- Penyebab: `notables_shader.find` hanya mencari di folder preferensi, folder di atas karakter, dan file yang pernah
  dipilih lewat Find NoTables File. Downloads, tempat file itu diunduh, tidak dicari. Bukan karena Goo Engine: grup
  shader-nya terbaca di Blender 5.2 biasa (`looks_like_notables` = True); hanya rim light yang butuh Goo Engine.
- Perbaikan: `find` mencari juga di folder `Downloads` pengguna (`NoTables*.blend`, `Tangtang*.blend`) setelah file
  yang dipilih. Tes `tests/kyoushvi/x_11_notables_shader_blender.py` (1 cek merah sebelum, 0 gagal sesudah); tes
  memakai `USERPROFILE` sementara agar tidak membaca Downloads Kyoushvi.
- Status: **Diperbaiki, menunggu dicek Kyoushvi**.

### B-38 — XIYAG gagal: "Face__面: mesh positions/topology order differ" (laporan Kyoushvi)
- Bukti (4 Des 2026, screenshot kartu Character): "Shader switch failed, built-in shader kept: RuntimeError: Error:
  Face__面: mesh...". Teks lengkap dari bridge XIYAG (`character_material_bridge_user/mesh_state.py`): posisi atau
  urutan topologi mesh berbeda dari mesh referensi preset, jadi koreksi mesh preset tidak bisa dipulihkan; bridge
  menyarankan mematikan "Restore Final Package Mesh Corrections" untuk model lain.
- Penyebab: Animate mematikan opsi itu (dan Source UV) hanya untuk preset pinjaman (X-08). Karakter yang preset-nya
  ditemukan sebagai preset sendiri, tapi modelnya diedit atau diekspor ulang (mesh `Face` alih-alih nama asli),
  gagal total dan tetap AKE. Tidak muncul di Kay, Laevatain, Xiaoke di harness (mesh sama dengan preset).
- Perbaikan: `shader_choice.apply_xiyag`: bila `cmb.apply` gagal dengan pesan itu (Inggris atau Cina), bridge sudah
  membatalkan sendiri (rollback di `core.apply_transfer`), lalu dicoba sekali lagi tanpa koreksi mesh dan tanpa
  Source UV; setelan bridge milik pengguna dikembalikan. Error bridge lain tetap gagal tanpa dicoba ulang. Tes
  `tests/kyoushvi/b38_xiyag_mesh_corrections_blender.py` (operator bridge tiruan; 3 cek merah sebelum, 6/6 sesudah).
- Status: **Diperbaiki, menunggu dicek Kyoushvi** (model yang gagal belum diterima; tes memakai bridge tiruan).

### B-39 — Kartu tetap "Shader switch failed" padahal Apply berhasil (laporan Kyoushvi)
- Bukti (4 Des 2026, screenshot kartu Yvonne: NoTables dipilih, baris error XIYAG `Face__面: mesh...`). Log Animate
  sesi 13:23 (kode `a7e6baa`): NoTables berhasil 13:24:56, XIYAG berhasil 13:25:51. Error itu dari sesi 12:44
  (sebelum fix B-38) dan ikut tersimpan di `testt.blend` (`scene.ky_shader_message`).
- Penyebab: hanya Set Up Character yang menulis `ky_shader_message`; tombol Apply Shader tidak, jadi pesan gagal lama
  tidak pernah terhapus.
- Perbaikan: `KYOUSHVI_OT_SwitchShader.execute` menulis hasilnya ke `ky_shader_message`: pesan sukses, atau
  "Shader switch failed: <error>". Tes `tests/kyoushvi/b39_shader_message_blender.py` (2 cek merah sebelum, 4/4
  sesudah).
### B-40 — Physics/Damped Tracking dengan Chest nyala: error "still busy" dan nilai lama (laporan Kyoushvi)
- Bukti (4 Des 2026): Yvonne, "setiap kali aku update motion selalu muncul warning error". Traceback:
  `animate_sections.py` `_run` -> `bpy.ops.kyoushvi.bake_spring("INVOKE_DEFAULT")` -> `RuntimeError: Operator
  bpy.ops.kyoushvi.bake_spring.poll() Animate is still busy with Chest: hair & cloth`. Status bar saat itu: job
  "Chest: hair & cloth" berjalan (Damped Tracking). Hair, Cloth dan Chest nyala.
- Penyebab: tombol Physics/Damped Tracking membuat Chest dulu (`bake_chest`), lalu rambut dan baju (`bake_spring`).
  Sejak Q-13 (7c2e409, 27 Nov 2026) Chest yang baru dibuat meng-update rambut dan baju yang sudah di-bake
  (`results.made` -> `secondary.refresh_after_motion`); di Blender berjendela itu job modal. Klik kedua dan
  seterusnya (rambut sudah tercatat): job itu masih berjalan saat tombol memanggil `bake_spring`, poll menolak, error.
  Job itu juga mem-bake rambut dengan nilai yang tercatat sebelumnya, jadi nilai baru di panel (misalnya Tracking
  Softness) tidak terpakai. Headless tidak terlihat: job jalan langsung (sinkron). Bukan dari W-09: tombol lama Make
  Hair & Cloth sama. Varian: tombol ini tidak punya poll, jadi klik saat bake lain masih berjalan juga berakhir dengan
  traceback dari operator yang dipanggilnya.
- Perbaikan: (1) tombol membungkus `bake_chest` dengan `results.chest_leaves_spring()` bila rambut atau baju akan
  di-bake setelahnya. Chest tidak memulai update sendiri, hanya menandai bagian yang dimatikan sebagai usang
  (`secondary.mark_switched_off`, sama seperti update biasa). Make Chest sendirian tetap meng-update rambut dan baju
  (Q-13). (2) Tombol Physics dan Damped Tracking memakai poll `character.RigOperator`: abu-abu dengan alasannya
  selama Animate masih bekerja. Tes `tests/kyoushvi/b40_hair_button_chest_blender.py`: job update Chest dibuat
  seperti di jendela (mulai lalu tetap berjalan); 6 dari 9 cek merah sebelum, 9/9 sesudah.
- Status: **Diperbaiki, menunggu dicek Kyoushvi**.

### B-41 — Empty `Light` tidak menggerakkan lampu XIYAG (laporan Kyoushvi)
- Bukti (4 Des 2026): "ini bone buat control light di shader XIYAG masih tidak berfungsi", lalu "bukan di shader
  XIYAG saja, NoTables juga" (screenshot `testt.blend`, Yvonne, empty `Light` terpilih, rot 180/180/0).
- Reproduksi headless `testt.blend` (tidak disimpan), empty `Light` diputar 120° di Z, selisih piksel rata-rata:
  AKE 0,048, NoTables 0,064, **XIYAG 0,000**. Lembar 3 shader × 3 putaran:
  `test-runs\ARKNIGHTS_ENDFIELD\renders\B-41_light_three_shaders.png`.
- Penyebab XIYAG: material XIYAG (Character Material Bridge, shader Ruri) tidak membaca `LightDirection`; bridge
  mengisi tabel lampu (`scene["cmb_light_table"]`) dari lampu **Sun** di scene (main sun bridge, atau Sun
  pertama yang terlihat). Scene AKE tidak punya Sun, jadi bridge memakai arah tetap.
- Perbaikan: `setup_wizard/kyoushvi/xiyag_light.py`. Saat XIYAG dipasang, Animate menambah satu Sun
  `Animate XIYAG Sun`: Copy Location ke `LC`, Damped Track −Z ke `LF` (arah sama dengan `LightDirection = LC − LF`),
  energi 1 (warna putih untuk bridge), dijadikan main sun bridge bila pengguna belum memilih Sun lain. Light dan
  shadow linking ke koleksi berisi satu empty di luar scene, jadi Sun itu tidak menerangi apa pun (EEVEE dan
  Cycles: piksel 0,0). Dihapus saat XIYAG dilepas dari karakter terakhir. Tes
  `tests/kyoushvi/b41_xiyag_light_blender.py` (merah: modul belum ada; 14/14 sesudah). Karakter yang sudah XIYAG sebelum fix ini mendapat Sun saat Apply ditekan lagi.
- NoTables: membaca `LightDirection` seperti AKE dan ikut berubah di render headless (juga setelah urutan XIYAG →
  NoTables). Tidak direproduksi. Dugaan: empty `Light` digeser (G), bukan diputar (R); arah lampu hanya dari
  putaran, posisi tidak berpengaruh di ketiga shader.
- NoTables terjawab (4 Des 2026, Kyoushvi "Ya, ikut berubah"): dengan slider **Turn / Height** (X-14) NoTables ikut
  berubah di Blender-nya. Shader NoTables tidak rusak; R di front view memutar `Light` mengelilingi arah cahayanya
  sendiri (sumbu Y), jadi arahnya tetap. Screenshot tidak diperlukan lagi.
- Status: **Selesai.** XIYAG dicek Kyoushvi di Blender-nya (4 Des 2026, "ya sudah"): arah terang ikut empty `Light`
  dan slider Turn / Height.

### B-42 — NoTables di Blender masih seperti AKE (laporan Kyoushvi, 4 Des 2026)
- Laporan: "di blender shader Notables malah seperti shader AKE"; "aku ingin shader sama persis" (pembanding: file
  `Tangtang TO DISTRIBUTE.blend` di Goo Engine 5.2.1, Full look).
- Penyebab: X-11 menulis hanya setelan yang beda dari material contoh AKE, jadi setelan lain tetap nilai setup FBX
  (body SmoothnessMax 2,0 vs file 0,2, SpecularColor 0 vs 4,2, hair HNormalStrength 1,5 vs 0,75); node warna AKE
  (RGB Curves, Hue/Saturation, Combine XYZ) tetap di depan shader; socket yang di file kosong tetap tersambung; satu
  template per jenis, padahal file punya material per nama; dirt mix face, parallax iris, color space `_E` dan render
  method tidak ikut. Isi grup shader file identik dengan `AKE.blend`.
- Perbaikan: salinan `NT` kini mencerminkan material file dengan nama sama (atau `_01` jenisnya): semua setelan,
  socket kosong, tekstur langsung, dirt mix, Vector, color space (lewat salinan gambar khusus NT), render method.
  Spec: `specs/B-42.md`. Tes `tests/kyoushvi/b_42_notables_exact_blender.py` (10 merah sebelum, 0 gagal sesudah).
- Ukuran dan gambar (`test-runs\ARKNIGHTS_ENDFIELD\renders\B-42_notables_exact.png`): material NT kini hampir sama
  dengan material file di Blender biasa (kulit 1–2, kain 6–8, semua 6–8 dengan arah cahaya file). Rambut lebih
  gelap, manik logam tidak lagi putih. Terhadap Goo belum sama persis (semua 21–26): node Goo (`Shader Info`,
  rim Curvature, bayangan rambut) tidak ada di Blender biasa. Tanpa bayangan Goo, kulit dan kain B-42 lebih terang
  daripada sebelumnya (nilai file dibuat untuk bayangan Goo).
- Status: **diperbaiki, menunggu Kyoushvi**: lihat `UNTUK-KYOUSHVI.md` (B-42).

### B-43 — Karakter XIYAG pucat di samping NoTables (laporan Kyoushvi, 5 Des 2026)
- Laporan (screenshot): "sekarang kalau pakai XIYAG dan ada 2 karakter jadi begini": karakter XIYAG hampir putih.
- Sebab: Character Material Bridge (XIYAG) memasukkan semua lampu yang terlihat ke tabel cahayanya
  (`lighting._visible_lights`), tanpa melihat light linking. Sun bayangan X-15 (kekuatan 10, hanya menerangi
  karakter NoTables) ikut terbaca, jadi karakter XIYAG mendapat cahaya 10 kali lipat.
- Perbaikan (`cast_shadow.hide_from_bridge`): daftar lampu bridge dibungkus sekali per bridge yang dimuat dan
  membuang Sun bayangan (tanda `ky_cast_sun`); Sun XIYAG (B-41) tetap. Dipasang saat register, saat Sun bayangan
  dibuat, dan saat membuka file yang punya Sun bayangan; unregister mengembalikan daftar asli. Bridge versi lain
  tanpa daftar itu: pesan di konsol.
- Tes `tests/kyoushvi/b_43_xiyag_shadow_sun_blender.py` (bridge terpasang dan bridge tiruan).
- Status: **diperbaiki, menunggu Kyoushvi**: lihat `UNTUK-KYOUSHVI.md` (B-43).

### B-44 — Node Goo hilang jenisnya setelah file disimpan di Blender 5.2 (temuan Claude, 5 Des 2026)
Blender 5.2 memuat node Goo Engine dari `AKE.blend` / file NoTables sebagai `NodeUndefined`. Saat file disimpan, jenis
aslinya tidak ikut tersimpan: dibuka di Goo Engine 5.2.1, 39 node di file Kay (NoTables) tetap `NodeUndefined`
(dicek dengan `bl_idname`). `goo_standins.sync()` di Goo melihatnya sebagai node tak dikenal, jadi stand-in tetap dipakai.
Akibat: file Animate yang dibuka di Goo tidak terlihat seperti Goo. Jalan keluar yang mungkin: `sync()` di Goo membuat
ulang node dari nama (`Shader Info*`, `Screenspace Info*`, `Curvature*`) seperti `goo_match/render.py`
`rebuild_goo_nodes()`. Prioritas rendah: tujuan Kyoushvi adalah tampilan di Blender 5.2.

### B-45 — Shell outline membayangi badannya sendiri (temuan Claude, 5 Des 2026)
- Temuan (harness X-16, Kay): render Blender punya pita bergaris di tengah perut dan pola di rambut yang tidak ada di
  Goo. Tanpa bayangan Sun, Goo dan Blender sama persis (0,00); dengan material outline `Dots Stroke` tidak melempar
  bayangan, pita hilang.
- Sebab: outline NoTables/AKE adalah salinan mesh yang dibalik (node `Outlines`), lebarnya mengikuti warna vertex, di
  beberapa tempat hampir menempel di kulit. Sisi shell yang menghadap Sun adalah sisi belakangnya, dan tetap melempar
  bayangan ke kulit di bawahnya. Di file sumber Goo, material outline tidak di grup lampu Sun, jadi tidak membayangi.
  X-15 melembutkan Sun (40°, filter 5) untuk menutupi kelebihan bayangan ini.
- Perbaikan (`cast_shadow.py`): material shell (input Material modifier geometry nodes, atau shell Solidify yang
  dibalik) memakai `use_backface_culling_shadow` selama ada Sun bayangan (tanda `ky_hull_no_shadow`, dikembalikan saat
  Sun terakhir dilepas; yang sudah diatur pengguna tidak disentuh). Sun memakai nilai Sun NoTables sendiri: 0,526°,
  filter 1.
- Diukur (Goo truth dengan Sun tajam, 6 karakter, selisih rata-rata karakter 0..255): sebelum 8,95, sesudah 5,10
  (Tangtang 4,1, Kay 8,6, Laevatain 2,5, Minimo 5,1, Yvonne 5,5, Zhuang Fangyi 4,9).
- Tes `tests/kyoushvi/b_45_hull_shadow_blender.py` (shell 12 cm: bias bayangan EEVEE di render 64 px menyembunyikan
  shell tipis).
- File lama: klik Apply NoTables lagi agar Sun dan material diperbarui.

### B-46 — Material asli hilang sesudah Apply shader lain + simpan (temuan Claude, 6 Des 2026)
- Temuan (X-20, salinan scene Tangtang Kyoushvi): sesudah Apply NoTables, material AKE asli `M_actor_tangtang_*` tidak
  dipakai slot mana pun (0 pengguna, tanpa fake user), jadi tidak ikut tersimpan. Saat file dibuka lagi dan shader
  dikembalikan ke AKE, `remove()` mencari nama di `ky_shader_slots` dan mendapat None: slot kosong, Apply NoTables
  berikutnya membuat 0 material.
- Sama untuk Jonn (WuWa, `_jonn_material`) dan kemungkinan XIYAG: cek semua jalur `shader_choice` yang mengganti slot.
- Usulan: beri material asli `use_fake_user` selama diganti (dicatat agar dilepas saat kembali), plus tes simpan-buka-kembali.
- Perbaikan (6 Des 2026, spec `specs/B-46.md`): `shader_choice.keep_original` memberi material asli fake user bertanda
  `ky_shader_kept` saat NoTables/Jonn mengganti slotnya; `release_originals` melepasnya sesudah remove bila tidak ada
  `ky_shader_slots` yang masih menyebutnya. Fake user milik pengguna tidak disentuh. XIYAG tidak kena (bridge membuat
  mesh baru, mesh asli tetap memakai materialnya). File yang disimpan sebelum perbaikan: `restore_slots` membiarkan
  salinan di slot (tidak dikosongkan) dan pesan Shader menyebut "N materials could not go back".

### B-47 — World asli Shot background / XIYAG hilang sesudah simpan (temuan Claude, 6 Des 2026)
- Temuan (review X-23): `shot_extras.set_background` mencatat world asli di `ky_original_world`, bridge XIYAG di
  `ky_shader_scene_look` (kunci `world`), keduanya hanya nama. Selama world Background atau XIYAG terpasang, world
  asli tanpa pengguna lain tidak ikut tersimpan. Sesudah buka lagi: Keep tidak menemukan world (Background tetap),
  keluar dari XIYAG memasang `None` (scene tanpa world).
- Usulan: beri world asli fake user bertanda (`ky_shader_kept`) saat dicatat, lepas saat dikembalikan, plus tes
  simpan-buka-kembali. X-23 sudah melakukannya untuk world sebelum NoTables.

### B-48 — Eyes Brightness menimpa node irisBase kedua (temuan Claude, 8 Des 2026)
- Temuan (X-26, Fluorite dengan file XIYAG): `sync_ake_shader_properties` menyimpan nilai dasar pengali Eyes Brightness
  per material (`ake_eye_base`, `ake_eye_hl_base`). Iris file XIYAG punya dua node irisBase (5,5 dan 1,5); node kedua
  mendapat 5,5 × pengali. Mata Fluorite vs Goo 20,2 (11,8 bila node kedua benar). Warna mode Default (`ake_def_<input>`)
  sama: node kedua dengan input yang sama mendapat warna node pertama.
- Perbaikan (8 Des 2026, spec `specs/X-26.md`): `kyoushvi/ake_bases.key_for` memberi node pertama kunci lama (pembaca
  slider dan file lama tetap jalan) dan node berikutnya `<kunci>:<crc32 nama node>` (nama utuh
  bisa melewati batas 63 byte nama properti Blender); `ake_bases.forget` (impor tekstur)
  menghapus keduanya. File yang disimpan dengan nilai yang sudah tertimpa: pilih AKE lalu XIYAG lagi (salinan baru dari file).

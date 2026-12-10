# Audit Gacha Setup (untuk fork Kyoushvi)

Repo: https://github.com/PaoloESAN/gacha-setup — commit `8a18b2c` (8 Nov 2026), versi add-on **3.8.5**, lisensi **GPL-3.0**.
Metode: analisis statis kode (belum dijalankan di Blender). Semua angka di bawah hasil `grep`/script, jadi perkiraan, bukan hitungan pasti.

## 1. Gambaran umum

| Hal | Temuan |
|---|---|
| Ukuran | ±116.000 baris Python di `setup_wizard/` |
| Pengembang | Mken, OctavoPE, Enthralpy, PaoloESAN (tim, bukan solo) |
| Aktivitas | Sangat aktif: commit fix/feat hampir tiap hari, ada CI beta-release otomatis |
| Tes | Folder `tests/` berisi ±60 file (sebagian besar tes yang dijalankan di dalam Blender) |
| Game yang didukung di kode | Genshin, HSR, ZZZ, WuWa, NTE, Arknights Endfield (`ake_*`), PGR, HI3, Honkai Nexus Anima |
| Silver Palace | **Belum ada kode sama sekali.** Hanya ikon + "COMING SOON" di halaman docs |
| Rig | Rigify via Expy-Kit, plus face rig kustom per game (`*_face_rig.py`, `wuwa_face_panel.py`) |
| Compat Blender 5.x | Sudah dijaga: banyak `hasattr()` / `bpy.app.version` guard (75 cek versi, 21 `temp_override`) |

Catatan: README GitHub sudah ketinggalan. NTE **sudah punya face rig** (`character_rig_setup/nte_face_rig.py`, 1.373 baris), dan Endfield **sudah didukung** dengan nama internal `ake`.

## 2. Masalah kualitas kode (target perombakan)

1. **Error ditelan diam-diam.** Ada ±1.300 blok `except ...: pass` dan 104 `except:` polos. Akibatnya, saat sesuatu gagal (misalnya nama bone beda di karakter baru), user tidak dapat pesan apa pun dan hasilnya setengah jadi. File terparah: `wuwa_rig_script.py` (71), `game_default_material_replacers.py` (56), `geometry_nodes_setups.py` (56), `nte_rig_script.py` (49).
   → **Peluang:** laporan setup yang jelas ("3 langkah gagal: …") dan mode debug.
2. **Duplikasi besar antar rig script.** `hsr_rig_script.py` vs `hna_rig_script.py` 96% identik, vs `pgr_rig_script.py` 92%, vs `hi3_rig_script.py` 80%. Tiap file 3.700–4.600 baris. Satu bug harus diperbaiki di 4–5 tempat.
   → **Peluang:** satu inti rig + profil per game (konsep Game Profile).
3. **Sangat bergantung pada `bpy.ops` dan `mode_set`.** Ada ±1.300 panggilan `bpy.ops` dan ±670 `mode_set`. Ini lambat dan rapuh terhadap konteks (error "context is incorrect", object aktif None). Sudah ada tambalan "Blender 5.0 compatibility: active_object can be None" di `zzz_rig_script.py`, tanda masalah ini nyata.
   → **Peluang:** ganti ke API data langsung (`edit_bones`, `pose.bones`) di jalur kritis, supaya setup lebih cepat dan stabil.
4. **Kode mati untuk Blender < 4.0.** ±200 baris memakai `bone.layers` (dihapus di 4.0). Kodenya dijaga `if not is_version_4`, jadi tidak crash, tapi tidak pernah jalan karena add-on minimal 4.1. Ada juga jalur fallback `ng.inputs.new()` untuk node group (pra-4.0).
   → **Peluang:** hapus, supaya kode lebih ringan dibaca.
5. **635 `print()` debug** tersebar. Log tidak terpusat.

## 3. Celah fitur (pembeda untuk versi Kyoushvi)

| Celah | Bukti di kode | Prioritas |
|---|---|---|
| **Silver Palace** | Tidak ada kode | Tinggi: aset SP CBT1/CBT2 sudah beredar di Omatsuri |
| **Animate Mode / mode ringan** hanya untuk Genshin & WuWa | `genshin_animate_mode.py`, `wuwa_operations.py` | Tinggi: NTE, Endfield, dan lainnya belum punya. Penting untuk RTX 3050 4GB |
| **Toolkit animasi** (kurva gaya AE, anti kaku, walk generator, ragdoll pasif) | Tidak ada. Yang terkait animasi hanya `vmd_motion.py` (import motion MMD) dan `facial_transfer.py` | Tinggi: pembeda utama |
| **Spring bone / light sway umum** | Physics hanya berupa toggle per game di UI | Sedang |
| **UX pemula** | UI per game terpisah (`*_ui_setup_wizard_menu.py`, 900–2.500 baris per file) | Sedang: satu alur terpadu dengan tooltip penjelas |

## 4. Risiko Blender 5.2 (perlu dites langsung)

Dari analisis statis, **tidak ditemukan pemakaian API yang pasti rusak di 5.2**. Kode lama sudah dijaga `hasattr`/cek versi. Yang tetap perlu dicek saat runtime:
- Properti EEVEE lama (`use_ssr`, `use_gtao`, `use_bloom`) dan `blend_method`/`shadow_method` (57 tempat). Sebagian dijaga `hasattr`, jadi kalau properti tidak ada, efeknya **dilewati diam-diam**: tidak crash, tapi tampilan bisa beda dari yang dimaksud.
- `utilites/facial_transfer.py:263` punya fallback `action.fcurves` (API Action lama). Di 5.x semua Action berlapis (layered), jadi jalur ini praktis tidak terpakai.

## 5. Rekomendasi langkah fork

1. **Jalankan apa adanya** di Blender 5.2 untuk WuWa, NTE, dan Endfield. Catat semua yang rusak, karena data runtime lebih berharga dari analisis statis ini.
2. **Jangan rewrite total.** 116 ribu baris yang aktif dikembangkan tim tidak realistis disaingi dengan menulis ulang. Bersaing di **celah** (bagian 3) dan **kualitas** (bagian 2).
3. Urutan kerja:
   1. Silver Palace (paling cepat terlihat, belum ada pesaing)
   2. Animate Mode / mode ringan untuk semua game
   3. Toolkit animasi (kurva AE → anti kaku → walk → ragdoll)
   4. Perombakan bertahap: laporan error, satukan rig script duplikat
4. **Kepatuhan GPL-3.0:** fork tetap GPL-3.0, kredit penulis asli dipertahankan, dan kode sumber tetap terbuka saat dirilis.
5. Supaya fork tetap bisa menarik update dari upstream, simpan fitur baru sebisa mungkin di **modul terpisah** (`setup_wizard/kyoushvi/`), jangan menyebar ke file inti.

## 6. Belum dicek

- Isu terbuka di GitHub
- Perilaku runtime di Blender 5.2 (selain smoke test aktivasi add-on, lihat KICKOFF.md)
- **Gacha Animation Kit Addon** (Yolo) di Discord Omatsuri, pesaing untuk toolkit animasi. Perlu dibedah sebelum PRD F2

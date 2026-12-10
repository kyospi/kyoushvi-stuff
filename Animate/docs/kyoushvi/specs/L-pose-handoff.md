# L-pose handoff (U-06: posing di tab)

Lane `L-pose`, branch `ky/L-pose` (dari `ky/fase5-b5` @ `b2c94e9`). Agent: Claude Code (Opus) lewat API.
Spec: `docs/kyoushvi/specs/U-06.md`. Belum di-merge ke `kyoushvi/main`.

## 1. Selesai

| Commit | Isi |
|---|---|
| `2eea898` | spec U-06 + tes merah `tests/kyoushvi/u_06_posing_blender.py` (1 PASS, 1 FAIL: modul belum ada) |
| `cd3f8e7` | `setup_wizard/kyoushvi/posing.py` (baru) + 1 baris panggil di `animate_ui.py` (dan `posing` di daftar import) |
| `32183b6` | catatan tes di `docs/kyoushvi/GOTCHAS.md`, 4 label baru di `docs/kyoushvi/GLOSSARY.md` |
| (commit ini) | angka terukur di spec, handoff ini |

`posing.py`: `kyoushvi.switch_ik_fk` (limb `ARM_L/ARM_R/LEG_L/LEG_R`, `ARM`/`LEG` = sisi tulang aktif, `ALL`),
`kyoushvi.snap_ik_fk`, `kyoushvi.show_face_keys` (semua `activity.Operator`, `REGISTER, UNDO`), pie
`KYOUSHVI_MT_pose_pie` (Shift+Q di keymap add-on "Pose"), menu `KYOUSHVI_MT_animate` di header 3D View (Object/Pose
Mode), `draw_bar(layout, context)` (baris Pose, hanya tab Body, kosong bila part tidak terdaftar).

## 2. Angka (rig Rigify sintetis, `u_06_posing_blender.py`)

| Ukuran | Target | Sebelum | Sesudah |
|---|---|---|---|
| IK->FK, seluruh limb (4 limb, 24/30/60 fps) | <= 1 mm, <= 1 deg | tidak ada tombol | 0,0002 mm, 0,056 deg |
| FK->IK, tangan/kaki | <= 1 mm | - | 0,11 mm |
| FK->IK, tiap tulang | <= 1 deg | - | 0,30 deg |
| FK->IK, lutut/siku | <= 1 mm | - | **2,54 mm** (stretch IK Rigify, lihat 5) |
| Snap tanpa switch | <= 1 mm / 1 deg | - | 0,0000 mm / 0,056 deg |
| Undo | 1 Ctrl+Z = 1 klik | - | ya (switch, snap, key kembali) |
| Auto-key mati / nyala | 0 key / switch CONSTANT | - | 0 F-curve baru / (19,0) (20,1) CONSTANT |
| Tab Body kontrol default terbuka | <= 12 | 5 | 12 (baris Pose 7 + Motion 5) |
| Tes | | 1 PASS 1 FAIL | 20 PASS 0 FAIL |

Dengan `posing` didaftarkan sementara (lokal, tidak di-commit): `u_06, u_02_ia, f1_4_animate_ui, r2_ux,
x_03_drawcost, x_03_sidebar_cache, e_03_registry, u_09_style, s1_95_guards, p0_13_diagnostics` 10/10 GREEN;
`u_04_names_blender` GREEN dengan kolom `Shown by` terisi. Ruff bersih. Fast tier penuh di branch: lihat bagian 4.

## 3. Wiring untuk integrator (baris persis)

`setup_wizard/kyoushvi/__init__.py`:
```python
# _REGISTER, sesudah ("pose_library", "register"),
    ("posing", "register"),        # IK/FK switch + snap, Show face keys, Pose pie, Animate menu (U-06)
# _UNREGISTER: "posing" sebelum "pose_library" (baris "animate_sections", "animate_ui", ... menjadi)
    "animate_sections", "animate_ui", "secondary", "motion_import", "copy_motion", "posing", "pose_library",
    "ragdoll",
# TITLES
    "posing": "Posing (IK/FK, pie)",
```
`docs/kyoushvi/GLOSSARY.md` (bersamaan dengan registrasi; tanpa registrasi U04-2b merah): isi kolom `Shown by`
baris `Switch IK/FK` = `kyoushvi.switch_ik_fk`, `Snap IK/FK` = `kyoushvi.snap_ik_fk`, `Show Face Keys` =
`kyoushvi.show_face_keys`.

`animate_ui.py` sudah berisi di branch ini (1 baris di akhir `KYOUSHVI_PT_Animate.draw`, + `posing` di import):
```python
        posing.draw_bar(layout, context)   # U-06: the Pose row, first in the Body tab (Body only)
```
Opsional (pemilik U-02): `Pose Character` kini juga di baris Pose; boleh dihapus dari `draw_library` (baris
`top.operator("kyoushvi.pose_character", ...)`) bersama cek f1_4 "with a character Poses & library offers Pose
Character". Tidak saya ubah (tes fitur lain).

`docs/kyoushvi/STATUS.md`: baris U-06 `built` (lane L-pose, `u_06_posing_blender.py` 20/20). UNTUK-KYOUSHVI: lihat 6.

## 4. Tes

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_06_posing_blender.py
python tools\kyoushvi\run_all.py --tier fast --only "u_06*" --only "u_02_ia*" --only "f1_4*" --only "r2_ux*" --only "u_04*" --jobs 1
```
Tidak memakai harness (U-06 hanya butuh rig sintetis). Fast tier penuh di branch (`--skip-harness --jobs 1`, `32183b6`): 159 passed, 1 failed, 2654 s. Yang merah:
`p0_08_bench_blender.py` (cek waktu: "sleep-walk:50 adds >= 45 ms", base 0,553 s vs fault 0,526 s, laptop sibuk);
dijalankan ulang sendiri: GREEN (2 passed). Tidak terkait U-06 (posing tidak terdaftar di branch).

## 5. Merah yang diketahui / batas

- Tidak ada cek merah, tidak ada entri `expected_red.json`, tidak ada tes lama yang diubah.
- Lutut/siku setelah FK->IK 2,54 mm (target 1 mm). Penyebab: rantai IK Rigify punya `ik_stretch` 0,1 tetap, jadi
  solver memanjangkan paha 0,46 mm dan betis 1,2 mm saat menekuk; ini sifat rig, juga terjadi pada tombol IK->FK
  Rigify sendiri dan `Back to IK`. Tiga cara dicoba (spec bagian 3). U06-2 arah FK->IK memeriksa tangan/kaki dan
  sudut tiap tulang; angka lutut dicetak.
- Snap saat limb FK tidak memperbaiki apa-apa di rantai IK tersembunyi (sama seperti tombol Rigify).
- Belum diukur di karakter harness (Changli dkk.); rig mereka dari setup Animate, bukan metarig Rigify standar.

## 6. Untuk Kyoushvi (coba di Blender)

1. Tab `Body`: baris paling atas `Pose Character` + `Face Keys`, lalu `Arm L | Arm R | Leg L | Leg R` + ikon snap.
2. Klik `Pose Character`, geser `hand_ik.L`, lalu klik `Arm L`: tombol tertekan (FK), lengan tidak bergeser. Putar
   lengan atas, klik `Arm L` lagi: kembali IK, tangan tetap di tempat. Ctrl+Z sekali membatalkan satu klik.
3. Nyalakan Auto-key (tombol rekam Timeline) lalu ulangi: switch dikunci di frame ini, frame sebelumnya tetap.
4. `Face Keys`: key wajah muncul di Dope Sheet bersama tulang yang sedang dipilih; klik lagi untuk menyembunyikan.
5. Di Pose Mode tekan Shift+Q: pie 6 aksi. F3, ketik `Dance`: muncul `Animate > Make Dance`.

Pertanyaan: (a) hotkey pie Shift+Q oke? (b) lutut/siku bisa bergeser sekitar 2,5 mm saat kembali ke IK (karena
stretch IK Rigify); cukup, atau mau saya cari jalan lain (misalnya mematikan stretch IK sementara saat snap)?

## 7. Sisa

- Bagian PANDUAN (tab Body > baris Pose, pie, menu Animate) setelah registrasi: `e_04_docs_test` mengecek label.
- Ukur di karakter harness setelah merge.

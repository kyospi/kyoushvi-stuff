# L-auto handoff (U-05, U-07)

Branch `ky/L-auto` (dari `ky/fase4-b2` @ 4305a68), worktree `E:\Keshii\Dev\wt\L-auto`. Tidak di-merge, tidak di-push.

## 1. Yang selesai dan yang sebagian

| Baris | Status | Commit |
|---|---|---|
| U-05 satu cara key (UX-09) | selesai (`built`) | 073bd15 (kode + tes), 52c4ae9 (tes r4 diubah), 20104e4 (spec) |
| U-07 pekerjaan setup otomatis (UX-10) | sebagian: kode + tes selesai; panel butuh wiring integrator (2 cek merah sampai itu) | e670f21 (kode + tes), 93a7a18 (spec) |

File: baru `setup_wizard/kyoushvi/autokey.py`, `setup_wizard/kyoushvi/setup_chores.py`,
`tests/kyoushvi/u_05_keying_blender.py`, `tests/kyoushvi/u_07_setup_chores_blender.py`,
`docs/kyoushvi/specs/U-05.md`, `U-07.md`, file ini. Diubah: `face_sliders.py` (Neutral ikut Auto-key, `entries`),
`hand_sliders.py` (Relax/Mirror ikut Auto-key, `entries`, mendaftarkan `setup_chores`), `mouth_shapes.py` (toggle =
Auto-key Blender), `hooks.py` (satu langkah di `after_append`), `texture_fix.py` (`draw` hanya bila > 0,
`broken_count`), `face_semantic.py` (di luar daftar file: 3 baris, lihat bagian 4).

## 2. Metrik sebelum → sesudah (target)

| Metrik | Sebelum (main) | Sesudah | Target | Perintah |
|---|---|---|---|---|
| u_05_keying: cek lulus/gagal | 6 / 8 | 14 / 0 | semua lulus | `U05_ROOT=<main>` lalu tanpa env, `tests\kyoushvi\u_05_keying_blender.py` |
| Auto-key on, nilai hilang setelah frame 10 -> 15 -> 10 | Neutral 1/1, Relax 8/8, Mirror 3/3, ekspresi 1/1 | 0 di 5 tombol | 0 (UX-09 verify) | idem |
| Auto-key off, key baru | mulut O: 5 | 0 di 5 tombol | 0 (ROADMAP U-05) | idem |
| u_07_setup_chores: cek lulus/gagal | 3 / 11 | 12 / 2 (2 = panel, wiring) | semua lulus setelah wiring | `U07_ROOT=<main>` lalu tanpa env, `tests\kyoushvi\u_07_setup_chores_blender.py` |
| Slider setelah setup (sintetis Twin) | 0 | 8 wajah + tangan, 1,44 dtk | ada tanpa klik | idem, cek A |
| Slider setelah setup (Changli, salinan harness) | 0 | 108 wajah + tangan, 10,2 dtk | ada tanpa klik (UX-10 verify) | idem, cek D |
| Tombol merah Update di file era R2 (`draw_upgrade`) | 2 | 0, 1 `Upgrade this file` | 0 | idem, cek C |
| Fix Textures pada jumlah 0 / -1 tanpa rusak | tampil / tampil | tidak / tidak (tampil di 3) | hanya > 0 | idem, cek B |

## 3. Tes yang dijalankan dan hasilnya

- `u_05_keying_blender.py` 14/0; `u_07_setup_chores_blender.py` 12/2 (lihat Masalah terbuka).
- `run_all.py --skip-harness --jobs 1 --only ...` untuk f2_10, q24_look, q_17_hands, q_20_look, r1_revision, r2_ux,
  s1_10, s1_11, s1_71, u_01, u_02, u_03, x_07: 14 item hijau (180 dtk). r4_mouth 44/44, q16_face_semantic,
  u_04_names, e_03_registry hijau.
- Invariants `p0_invariants_blender.py -- --fps N --features hands,face,lipsync --no-variants`: 24 fps 94/0,
  30 fps 109/0, 60 fps 94/0.
- Fast tier penuh (`run_all.py --tier fast --skip-harness --jobs 1`): di 93a7a18: 2996 dtk, 150 lulus, 2 merah, 10 skip, 39 cek expected-red (sama dengan
  daftar). Merah: `u_07_setup_chores_blender.py` (2 cek panel, wiring) dan `f2_5_ragdoll_blender.py` (`K3 nothing
  sinks through the floor`, ORG-hand.R -0,057 di frame 23): jalan ulang sendirian di branch ini hijau (exit 0), dan
  hijau di main; lane ini tidak menyentuh ragdoll. Dugaan: sensitif beban (Blender lain jalan bersamaan). Integrator:
  jalankan ulang sendirian di gate.
- Ruff: bersih.

Tes lama yang diubah (DECISIONS D-run-1), commit sendiri 52c4ae9:

| File | Cek | Dulu | Sekarang | Alasan |
|---|---|---|---|---|
| `tests/kyoushvi/r4_mouth_blender.py` | `R4 settings: Amount 0..1 (default 1), Key ...` | `ky_mouth_key` default `True` | menyalakan Key mulut menyalakan `tool_settings.use_keyframe_insert_auto` (dibaca balik) | U-05: toggle mulut sendiri diganti Auto-key Blender |
| `tests/kyoushvi/r4_mouth_blender.py` | `R4 panel: Amount and ... Auto-key ...` | panel menggambar `ky_mouth_key` | panel menggambar `use_keyframe_insert_auto` | sama |

Tidak ada entri `expected_red.json` yang dihapus atau ditambah.

## 4. Wiring UI

`setup_wizard/kyoushvi/animate_sections.py` (milik integrator; L-ui2 sedang mengubahnya, jadi cari teksnya):
1. Import: `from setup_wizard.kyoushvi import autokey, setup_chores`.
2. `draw_face`, blok `if needs_update:` (3 baris, tombol merah `Update Face Sliders`) diganti:
   `setup_chores.draw_upgrade(layout, context)`.
3. `draw_face`, kotak ekspresi di More: `toggle.prop(scene, "ky_face_key", toggle=True, icon=...)` diganti
   `autokey.draw(toggle, context)`.
4. `draw_hands`, blok `if _hand_needs_update(rig, sig=sig):` (3 baris, `Update Hand Sliders`) dan baris
   `hand_sliders.draw_fit_offer(layout, rig)` diganti satu baris: `setup_chores.draw_upgrade(layout, context)`.
5. `draw_hands`, setelah `layout.operator("kyoushvi.hands_relax", ...)`: `autokey.draw(layout, context)`.
6. Opsional `setup_wizard/kyoushvi/__init__.py`: `("setup_chores", "register")` di daftar part (sekarang
   didaftarkan dari `hand_sliders.register()`); `"autokey"`, `"setup_chores"` di daftar modul reload bila ada.
Setelah 2 dan 4, dua cek merah `U-07 C panel ...` di `u_07_setup_chores_blender.py` jadi hijau.

File di luar daftar lane yang disentuh: `face_semantic.py` (import `autokey`; `Scene.ky_face_key = autokey.mirror()`;
tombol ekspresi memakai `autokey.is_on(context)`), karena toggle `Key` ekspresi wajah ada di sana dan U-05 meminta
tidak ada toggle Key per fitur.

## 5. Catatan untuk Kyoushvi

- **Auto-key (U-05).** Tab `Face`, kotak Mouth: tombol `Auto-key` = tombol record merah di Timeline (satu saklar).
  Nyalakan, frame 10, klik `O` atau `Neutral` atau (tab Hands) `Relax Hands`; geser timeline lalu kembali: tetap.
  Matikan: klik hanya menampilkan, tidak ada key. Penting: tombol mulut dulu selalu key; sekarang hanya bila
  Auto-key on.
- **Setup (U-07).** `Set Up Character` Changli: slider wajah langsung ada; slider tangan dibuat beberapa detik
  sesudahnya (status bar "Fitting the fist to the hand", Esc membatalkan).
- **File lama.** Buka salinan file lama: satu tombol `Upgrade this file` (setelah wiring panel), klik, tunggu job
  tangan; slider tetap dengan nilai dan key-nya.
- **Fix Textures** hanya muncul bila ada tekstur rusak.

## 6. Masalah terbuka

- 2 cek merah di `u_07_setup_chores_blender.py` (`U-07 C panel ... no red Update button`, `U-07 C panel: one
  'Upgrade this file' button`): panel `animate_sections.py` masih menggambar tombol merah lama; lane ini tidak boleh
  mengubahnya. Hijau setelah wiring bagian 4.
- Drag slider dengan Auto-key adalah auto-key UI Blender sendiri (hanya properti yang sudah punya key); tidak bisa
  dites headless, jadi cek lokal.
- Pose library (`ky_library_key`, `pose_library.py`) belum ikut Auto-key (bukan file lane ini; UX-09 menyebutnya).
- Harness setup headless sekarang +~10 dtk per karakter (job tangan berjalan sinkron tanpa jendela).
- Default shader WuWa (bagian lain UX-10 fix) bukan scope U-07.

## 7. Cek lokal yang perlu

- Changli harness (sudah jalan di sini, salinan read-only):
  `& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\u_07_setup_chores_blender.py`
- Berjendela: setup Changli di Blender biasa, lihat job tangan sesudah setup; Esc di tengahnya.
- Berjendela: Hands, `Key Hands` di frame 1, Auto-key on, frame 10, geser Fist L ke 1, scrub: tetap 1. Auto-key
  off: kembali (oranye).
- Setelah wiring: file era R2 asli (salinan), tab Face/Hands: tidak ada tombol merah, hanya `Upgrade this file`.

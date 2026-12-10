# Handoff lane L-registry (E-03, ENG-15)

Branch `ky/L-registry` (dari `ky/fase4-b1` @ cb48875). Worktree `E:\Keshii\Dev\wt\L-registry`. Belum di-merge. Fast tier hijau di 9be69a0 (148/148).
Spec: `docs/kyoushvi/specs/E-03.md`.

## 1. Yang selesai dan yang sebagian

Selesai: E-03.
- `setup_wizard/kyoushvi/registry.py` (baru): tabel `FEATURES` (fitur, part/modul, tombol Make, tombol Clear, kait
  setelah Make, kait setelah Clear) untuk walk, dance, idle, ragdoll, magic, lipsync, spring, chest, dan copy (Copy
  Motion tanpa kait: tidak mencatat, tidak bake ulang). Dekorator `@registry.after_make(...)` /
  `@registry.after_clear(...)` ada di atas `@character.transaction` pada 16 `execute()` tombol Make/Clear
  (walk_generator, bounce, anti_stiff, ragdoll, magic, sway_spring, chest_bounce, lipsync). Isinya sama dengan
  pembungkus lama `results._wrap`: `rig_settings.sync`, jalankan tombol, lalu `results.made` / `results.cleared`
  (yang memanggil `secondary.refresh_after_motion` / `refresh_after_clear`) kalau FINISHED dan tidak gagal.
- `activity.py`: kelas dasar `activity.Operator` (report ke Activity lewat `__getattribute__` yang *didefinisikan*
  di badan kelas, seperti `bpy.types.Operator` milik Blender sendiri; pembungkus `execute` untuk hint Ctrl+Z dan
  baris ERROR dipasang lewat `__init_subclass__` saat kelas dibuat). `capture_reports` / `release_reports` dihapus.
  Semua modul operator sekarang `from setup_wizard.kyoushvi.activity import Operator` (35 file, satu baris import;
  plus `jobs.py`, `slider_home.py`, `game_detect.py`).
- `results.py`: `MAKERS`/`CLEARERS` dibaca dari tabel; `track`, `untrack`, `_wrap`, `_wrapped` dihapus;
  `is_tracked(cls)` membaca tanda dekorator. Konstanta `WALK` dst. sekarang berasal dari `registry` (nama sama).
- `kyoushvi/__init__.py`: kait "activity reports" dan "results" hilang dari `_HOOKS`, `_UNREGISTER`, `TITLES`.
  `_REGISTER` tidak diubah. Kait "rig settings" (S1-05) tetap; itu bukan bagian E-03.
- Commit: 2a05ef0 (tes + spec, merah), ecf5538 (feat), fd48c8b (satu baris import di animate_sections.py),
  9be69a0 (s1_04 T8), lalu commit docs handoff.

Bagian lain dari ENG-15 ("register tiap fitur dalam try/except, baris merah di Activity") sudah dikerjakan S1-04
dan tetap jalan (tidak diubah).

## 2. Metrik sebelum → sesudah (target)

| Metrik | Sebelum (cb48875) | Sesudah | Target (sumber) |
|---|---|---|---|
| Penugasan `__getattribute__` di setup_wizard/kyoushvi (A1) | 1 (activity.py:337) | 0 | 0 (ENG-15 verify) |
| Tabel registry menamai 16 tombol + Copy Motion (A2) | tidak ada | ada | ada (ROADMAP E-03) |
| Tombol Make/Clear yang kaitnya tetap ada saat add-on mati (A3) | 0/16 | 16/16 | 16/16 |
| Operator yang report-nya ke Activity tanpa tambalan saat register (A4) | 0 | semua | semua |
| Urutan re-bake + catatan hasil, 11 kasus x Make/Clear (B2) | acuan direkam | 22/22 sama | sama |
| e_03_registry_blender.py | 24 lulus, 4 gagal | 50 lulus, 0 gagal | 0 gagal |

Perintah: `& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup
--python-exit-code 1 --python tests\kyoushvi\e_03_registry_blender.py` (sebelum: di commit 2a05ef0, kodenya =
cb48875). Kasus B: Walk, Dance, Idle, Ragdoll, Magic, Spring, Chest, Lipsync (Make + Clear), Copy Motion (Make),
Walk dan Dance setelah Make Spring (re-bake benar-benar jalan dan mencatat spring).

## 3. Tes yang dijalankan dan hasilnya

- `e_03_registry_blender.py`: 50 lulus, 0 gagal.
- `s1_04_character_blender.py`: hijau (T0 16 tombol tetap punya transaksi; T8 disesuaikan, lihat di bawah).
- Fast tier: `python tools\kyoushvi\run_all.py --tier fast --skip-harness --jobs 1` di 9be69a0: **GREEN**,
  148 lulus, 0 gagal, 0 timeout, 10 dilewati, 2977 s; expected red 39 cek di 5 temuan (sama dengan main: ENG-01,
  MOTION-04, PERF-12, RELIABILITY-08, SECONDARY-04), 0 XPASS. Ruff termasuk (hijau).
- Ruff: bersih.

Tes lama yang diubah (D-run-1, fitur sendiri): `tests/kyoushvi/s1_04_character_blender.py` T8 memakai
`results._wrap` (API privat pembungkus yang dihapus E-03). Sekarang T8 mendekorasi `execute` palsu dengan
`@registry.after_make(registry.WALK)` dan memeriksa hal yang sama (FINISHED yang ditandai gagal tidak dicatat),
ditambah kontrol positif (yang tidak gagal dicatat). Commit 9be69a0. Tidak ada entri expected_red yang diubah.

## 4. Wiring UI

Tidak ada wiring UI. File di luar daftar lane yang tersentuh, dengan alasan:
- `setup_wizard/kyoushvi/animate_sections.py` (milik integrator): **satu baris import** (commit fd48c8b terpisah):
  `from bpy.types import Operator, Panel` menjadi
  `from bpy.types import Panel` + `from setup_wizard.kyoushvi.activity import Operator`. Tanpa ini Make Hair & Cloth
  tidak lagi mengirim report ke Activity (r2_ux A1 dan e_03 A4 merah). Kalau integrator lebih suka menerapkannya
  sendiri: revert fd48c8b lalu pasang dua baris itu.
- Modul lain (termasuk `animate_ui.py`, `face_*.py`, `sway_spring.py` yang sedang dikerjakan L-names): hanya baris
  import `Operator` di kepala file, plus satu baris dekorator dan import `registry` di sway_spring. Label dan kode
  gambar tidak disentuh. Konflik merge yang mungkin: baris import di kepala file; selesaikan dengan memakai keduanya.
- **Penting setelah merge lane lain:** operator baru dari lane lain yang masih `from bpy.types import Operator` atau
  `(bpy.types.Operator)` tidak lagi otomatis masuk Activity. Cek:
  `rg -n "from bpy.types import .*\bOperator\b|bpy\.types\.Operator\)" setup_wizard/kyoushvi` harus kosong
  (kecuali baris di `activity.py`); r2_ux A1 dan e_03 A4 juga menangkapnya.
- Saran baris CLAUDE.md/AGENTS.md (Code rules) untuk integrator: "Operators in `setup_wizard/kyoushvi/` subclass
  `activity.Operator` (`from setup_wizard.kyoushvi.activity import Operator`), not `bpy.types.Operator`. A new
  Make/Clear button: a row in `registry.FEATURES` and `@registry.after_make(...)` / `@registry.after_clear(...)` above
  `@character.transaction` on its execute()."
- Baris STATUS.md (integrator): E-03 `built`, tes `e_03_registry_blender.py` 50/0.

## 5. Catatan untuk Kyoushvi

Untuk kamu tidak ada yang berubah di layar; ini perapian dalam kode supaya tombol tidak diam-diam "ditambal" saat
add-on menyala. Yang bisa dicoba setelah merge (restart Blender dulu):
1. Pilih karakter, di Hair & cloth klik *Make Spring*. Lalu di Motion klik *Make Walk*. Di Activity harus muncul
   "Walk written ..." lalu "Hair & cloth updated for the new walk". Header Motion menulis walk-nya.
2. Klik *Clear Walk*: Activity menulis "Walk cleared ..." lalu "Hair & cloth updated now the walk is cleared".
3. Ulangi dengan Dance dan Idle. Ctrl+Z tetap membatalkan seperti biasa. Kalau ada yang beda dari sebelumnya, kirim
   Copy Debug Info (About).

## 6. Masalah terbuka

- Urutan pembungkus berubah sedikit: dulu pencatat hasil di luar pembungkus Activity, sekarang Activity paling luar.
  Urutan re-bake dan catatan tidak berubah (B2); satu-satunya efek: baris sukses yang ditulis lewat `self.report`
  saat mencatat hasil kini ikut dapat hint "· Ctrl+Z". Tidak ada tombol yang melakukan itu sekarang.
- Rekaman urutan B hanya di 30 fps dan rig sintetis "Hero" (urutan panggilan tidak bergantung fps).

## 7. Cek lokal yang perlu

- Harness karakter asli (tidak dijalankan di lane ini, `--skip-harness`): `python tools\kyoushvi\run_all.py --tier
  fast --jobs 1` di checkout hasil merge; lihat r2_ux, s1_21, p0_invariants.
- Blender berjendela: langkah 1-3 di bagian 5; tombol Magic dengan jendela memakai job (modal) dan mencatat lewat
  `magic_job` commit seperti sebelumnya, tidak lewat dekorator. Perlu dicoba sekali: *Make Magic*, tunggu selesai,
  header Make it alive harus menulis Magic.

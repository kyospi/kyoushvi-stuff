# Handoff lane `walk-arm-clear` (W-01, W-02, W-06)

Branch: `ky/walk-arm-clear` di worktree `E:\Keshii\Dev\wt\walk-arm-clear`. Tidak di-merge ke `kyoushvi/main`, tidak
di-push.

## 1. Yang selesai dan yang sebagian

Semua baris scope selesai (`built`, tes hijau, ruff 0):

- **W-01 — Tangan Walk tidak menabrak pinggul** (`b6fee4f` WIP supervisor + `5cb2250` selesai):
  - `setup_wizard/kyoushvi/arm_clearance.py`: filter grup vertex ke tulang deformasi (`bone.use_deform`, mengabaikan
    `mmd_edge_scale` di PMX), telusuri rantai induk tulang agar lengan baju/twist/pelvis/ikat pinggang ikut terukur,
    simulasi tekuk siku saat ayun depan/belakang, margin adaptif terhadap `hip_sway`, cache `KDTree` per rig.
  - `setup_wizard/kyoushvi/walk_generator.py`: `arm_spread` ditambahkan **setelah** hitungan otomatis `extra_out`
    supaya slider Arm Spread selalu menggeser di atas jarak aman; oper `forearm`, `elbow_base`, `elbow_swing`, `sway`.
  - `setup_wizard/kyoushvi/animate_sections.py`, `rig_settings.py`, `results.py` (sudah dari `b6fee4f`, tidak diubah).
  - `tests/kyoushvi/w_01_arm_clearance_blender.py`: 15 cek (5 sintetis Hero + 10 karakter asli Kay, Yvonne, Xiaoke,
    Mint, Changli).
  - `docs/kyoushvi/specs/W-01.md`: dilengkapi tabel angka terukur dan desain.
- **W-02 — Telapak kaki menapak lebih halus** (`3426b4c`):
  - `setup_wizard/kyoushvi/walk_generator.py` (khusus bagian foot roll): `_ROCKER_SHARE=0.19`, `_ROCKER_MIN=0.18`
    (dibatasi agar `heel_rise` gaya cepat tidak terjepit), `_ROCKER_PRE=0.055` dtk agar ujung kaki mengalir mulus C2
    quintic melewati heel strike (~93 % terangkat saat kontak) menuju rata ease-out tanpa jeda beku pra-kontak; seed
    frame rocker di `_event_frames()`.
  - `tools/kyoushvi/qa/w_02_foot_landing.py`: pengukur kehalusan pendaratan sudut `DEF-foot` (invarian toe-in yaw).
  - `tests/kyoushvi/w_02_foot_landing_blender.py`: 51 cek (Hero 24/30/60 fps, 4 gaya x Female/Male, Kay & Yvonne).
  - `docs/kyoushvi/specs/W-02.md`: dilengkapi analisis penyebab, tabel angka sebelum/sesudah, dan desain.
- **W-06 — Ganti nama "Laptop Safe (4 GB)" menjadi Memory Saver** (`5ca75ac`):
  - `setup_wizard/kyoushvi/animate_ui.py` (baris 971-978): tombol Render menjadi `"Memory Saver"` / `"Memory Saver: On"`.
  - `setup_wizard/kyoushvi/vram.py`: `bl_label = "Memory Saver Render"`, tooltip universal tanpa sebut laptop/4 GB,
    pesan INFO, log error, `draw_laptop_safe` button text, docstring. Identifier internal (`kyoushvi.toggle_laptop_safe`,
    `ky_laptop_safe_saved`) tetap sama agar file `.blend` lama tetap terbaca.
  - `docs/kyoushvi/GLOSSARY.md` (baris baru `Memory Saver`, pensiunkan `Laptop Safe`), `docs/kyoushvi/PANDUAN.md`,
    `docs/kyoushvi/specs/W-06.md`.
  - `tests/kyoushvi/x_04_vram_blender.py` (+cek W-06 `X04-15`, `X04-16`), `x_04_vram_cache_blender.py`.

Yang sebagian: tidak ada (penilaian mata Kyoushvi di Blender berjendela dan konfirmasi nama "Memory Saver" vs "Low
VRAM Mode" masuk bagian 5 & 7).

## 2. Metrik sebelum -> sesudah (target)

### W-01 (`tests/kyoushvi/w_01_arm_clearance_blender.py`)
Perintah:
`& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_01_arm_clearance_blender.py`

| Ukuran | Target | Sebelum (opsi mati / WIP lama) | Sesudah |
|---|---|---|---|
| Kay jarak tangan-pinggul | >= 1,0 cm (mati < 1,0 cm) | 0,04 cm (WIP lama: `inf`) | **1,29 cm** (L 1,31 / R 1,29 cm); Spread 10: **7,23 cm** |
| Yvonne jarak tangan-pinggul | >= 1,0 cm | 0,02 cm (WIP lama Spread 10 tertelan) | **1,17 cm** (L 1,68 / R 1,17 cm); Spread 10: **5,84 cm** |
| Xiaoke jarak tangan-pinggul | >= 1,0 cm | 0,03 cm (WIP lama: `inf`) | **1,14 cm** (L 1,14 / R 2,94 cm); Spread 10: **6,39 cm** |
| Hero pinggul lebar | mati < 1 cm, nyala >= 1 cm | 0,47 cm | **1,01 cm**; Spread 10: **9,79 cm** |
| Karakter sudah bebas (Mint / Changli / Hero ramping) | <= 6 deg | – | **5/5 deg**, **5/5 deg**, **0/0 deg** |
| Tambahan waktu Make Walk di Kay | < 1,0 dtk | 0,79 dtk | dingin **+0,58 dtk**, hangat **0,43 dtk** |

### W-02 (`tests/kyoushvi/w_02_foot_landing_blender.py`)
Perintah:
`& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_02_foot_landing_blender.py`

| Kasus | Puncak percepatan 1f (deg/s^2) | Sub-frame (deg/s^2) | Beku pra-kontak (dtk) | Ease-out (`end_share`) | Skate / Jump |
|---|---|---|---|---|---|
| Kay 60 fps (Casual Female) | 3102,3 -> **963,9** (-69 %, target >= 40 %) | 4077,3 -> **1167,5** (-71 %) | 0,113 -> **0,029** | 0,13 (<= 0,30) | 0,73 mm / 0,065 |
| Yvonne 60 fps (Casual Female) | 3061,9 -> **952,7** (-69 %) | 3630,8 -> **1100,0** (-70 %) | 0,113 -> **0,029** | 0,13 | 1,61 mm / 0,052 |
| Hero Casual Female 24/30/60 | 2318/2639/3070 -> **831/868/960** (-64..-69 %) | 3411/3494/4984 -> **940/1015/1387** | 0,115 -> **0,025..0,031** | 0,08..0,10 | 0,37..0,68 mm / 0,070..0,312 |
| Hero Happy Female 30/60 | 3140/3669 -> **1481/1683** (-53..-54 %) | 4589/6158 -> **1635/2160** | 0,108 -> **0,017** | 0,08..0,09 | 0,71..0,79 mm / 0,084..0,269 |
| Hero Tired Female 30/60 | 1785/1875 -> **369/467** (-75..-79 %) | 2285/3415 -> **473/777** | 0,133 -> **0,042..0,050** | 0,15..0,16 | 1,52..1,58 mm / 0,073..0,192 |
| Hero Cute Female 30/60 | 3682/4076 -> **1170/1361** (-67..-68 %) | 4757/6137 -> **1389/1850** | 0,108..0,113 -> **0,017** | 0,10..0,11 | 0,76..0,84 mm / 0,092..0,306 |

### W-06 (`tests/kyoushvi/x_04_vram_blender.py` + `u_04_names_blender.py`)
- String terlihat `"Laptop Safe"` di `setup_wizard/kyoushvi`: 6 -> **0** (`X04-16` PASS).
- `KYOUSHVI_OT_ToggleLaptopSafe.bl_label`: `"Laptop Safe Render"` -> **`"Memory Saver Render"`**; tombol:
  **`"Memory Saver"`** / **`"Memory Saver: On"`**.

## 3. Tes yang dijalankan dan hasilnya

Semua dijalankan headless di worktree `E:\Keshii\Dev\wt\walk-arm-clear`:

| Tes | Hasil | Catatan |
|---|---|---|
| `tests/kyoushvi/w_01_arm_clearance_blender.py` (penuh + harness) | **15/15 PASS** | Kay, Yvonne, Xiaoke, Mint, Changli + Hero |
| `tests/kyoushvi/w_02_foot_landing_blender.py` (penuh + harness) | **51/51 PASS** | Merah 28 failed sebelum fix; Hero + Kay + Yvonne |
| `tests/kyoushvi/q_01_walk_key_poses_blender.py` (penuh + harness) | **144/144 PASS** | Termasuk Changli & Yvonne 24/60 fps |
| `tests/kyoushvi/s1_30_walk_idle_blender.py` | **48/48 PASS** | |
| `tests/kyoushvi/s1_40_magic_safe_blender.py` | **47/47 PASS** | |
| `tests/kyoushvi/p0_08_bench_blender.py` | **6/6 PASS** | |
| `tests/kyoushvi/p0_invariants_blender.py -- --features walk` | **137/137 PASS** | 24/30/60 fps, 0 foreign hash diff |
| `tests/kyoushvi/x_04_vram_blender.py` | **17/17 PASS** | Termasuk cek baru W-06 X04-15, X04-16 |
| `tests/kyoushvi/x_04_vram_cache_blender.py` | **13/13 PASS** | |
| `tests/kyoushvi/u_04_names_blender.py` (`R16_SKIP_HARNESS=1`) | **21/21 PASS** | Memverifikasi Memory Saver di GLOSSARY & Laptop Safe pensiun |
| `tests/kyoushvi/u_02_ia_blender.py` | **23/23 PASS** | |
| `tests/kyoushvi/f0_6_branding_blender.py` | **18/18 PASS** | |
| `python -m unittest tests/kyoushvi/e_04_docs_test.py` | **PASS** | `PANDUAN.md` **Memory Saver** cocok dengan AST UI |
| `python -m unittest tests/kyoushvi/test_p0_metrics.py p0_12_status_test.py` | **45/45 OK** | 0 constant-lint baru |
| `ruff check setup_wizard/kyoushvi tests/kyoushvi tools/kyoushvi` | **0 temuan** | |
| `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only ...` (19 tes terkait: `w_*`, `q_01*`, `f2_4*`, `f1_4*`, `s1_04*`, `s1_30*`, `x_03*`, `x_04*`, `u_02*`, `u_04*`, `f0_6*`, `e_04*`, `fix_magic*`) | **19/19 GREEN** (255 dtk, 0 failed, 0 errors) | Suite penuh 184 item (~69 mnt) diserahkan ke gate merge integrator |

## 4. Wiring UI & catatan integrator

### Wiring UI
- **W-01 (`setup_wizard/kyoushvi/animate_sections.py`)**: sudah masuk di commit `b6fee4f` (tidak ditambah lagi di lane
  ini). Pastikan saat merge tidak hilang:
  - `_settings_token` (baris ~356): `values.ky_walk_arm_spread, bool(values.ky_walk_arm_clear)`
  - `draw_motion` (baris ~1062-1064): `"ky_walk_arm_spread"` di daftar slider dan `column.prop(scene, "ky_walk_arm_clear")`
- **W-06 (`setup_wizard/kyoushvi/animate_ui.py`)**: sudah diubah di commit `5ca75ac` sesuai `docs/kyoushvi/specs/W-06.md`
  (baris 975: `text="Memory Saver: On" if active else "Memory Saver"`).

### Baris dokumen shared (untuk integrator saat merge)
- `docs/kyoushvi/STATUS.md`: ubah status baris `W-01`, `W-02`, `W-06` menjadi `built` beserta ringkasan angka dari
  bagian 2 dan tambah 1 baris Riwayat merge.
- `docs/kyoushvi/GOTCHAS.md`: tambah 3 baris singkat:
  - `- W-01 (arm clearance): setup_wizard/kyoushvi/arm_clearance.py, tests/kyoushvi/w_01_arm_clearance_blender.py (15 cek: Hero + Kay/Yvonne/Xiaoke/Mint/Changli); hanya grup tulang deformasi yang bersaing (abaikan mmd_edge_scale PMX), Arm Spread ditambahkan setelah auto-clearance.`
  - `- W-02 (foot landing): kurva rocker C2 quintic tanpa jeda pra-kontak (_ROCKER_SHARE=0.19, _ROCKER_PRE=0.055), alat ukur tools/kyoushvi/qa/w_02_foot_landing.py, tes tests/kyoushvi/w_02_foot_landing_blender.py (51 cek).`
  - `- W-06 (Memory Saver): semua label terlihat 'Laptop Safe (4 GB)' diganti 'Memory Saver' / 'Memory Saver Render'; identifier internal kyoushvi.toggle_laptop_safe tetap untuk file lama; dicek X04-15/X04-16 dan u_04_names.`
- `docs/kyoushvi/UNTUK-KYOUSHVI.md`: ganti sebutan "Laptop Safe" pada baris uji X-04 ke "Memory Saver" dan arahkan
  Kyoushvi mencoba checklist bagian 5 di bawah.

### Perubahan tes lama (sesuai D-run-1)
| File | Nama cek | Sebelum | Sesudah | Alasan |
|---|---|---|---|---|
| `tests/kyoushvi/x_04_vram_blender.py` | `X04-13` (label) + tambahan `X04-15`, `X04-16` | Label cek menyebut "Laptop Safe"; tidak ada cek larangan string lama | Cek label `Memory Saver Render` / `Memory Saver` / `Memory Saver: On` + AST scan 0 string terlihat "Laptop Safe" | W-06 mengganti nama terlihat "Laptop Safe (4 GB)" -> "Memory Saver" |
| `tests/kyoushvi/x_04_vram_cache_blender.py` | `X04C-8` (label teks saja) | Label cek menyebut "Laptop Safe toggle" | Label cek menyebut "Memory Saver toggle" (assertion logika identik) | W-06 mengganti nama terlihat |

## 5. Catatan untuk Kyoushvi (coba di Blender setelah merge)

1. **W-01 (Tangan Walk & Arm Spread):**
   - Buka Kay (`Kay_result.blend` atau scene kamu), pilih tab **Body > Motion**, pilih **Walk**, **Casual**, **Female**,
     klik **Make Walk**. Putar animasi: tangan dan lengan baju sekarang otomatis menjauh dari pinggul/ikat pinggang.
   - Buka lipatan **More**: lihat centang **Keep Hands off Hips** (aktif bawaan) dan slider **Arm Spread** (bawaan 0).
     Coba ubah **Arm Spread** ke `10` lalu klik **Update Walk** (ayunan makin lebar), atau `-5` untuk sedikit lebih
     rapat.
2. **W-02 (Telapak kaki menapak halus):**
   - Di Walk Casual Female 60 fps yang sama pada Kay, zoom ke telapak kaki dan putar pelan (atau geser frame satu per
     satu saat tumit menyentuh lantai): jari kaki tidak lagi diam kaku lalu jatuh tiba-tiba, melainkan berguling rata
     dengan lembut dan melambat halus saat menyentuh lantai.
3. **W-06 (Nama Memory Saver):**
   - Buka tab **Shot > Render** (dan juga ikon roda gigi **Fast Preview** di bar atas): tombol kini bernama
     **Memory Saver** (ketika dinyalakan menjadi **Memory Saver: On**). Klik sekali untuk menyalakan, klik lagi untuk
     mengembalikan setelan render semula.
   - **Pertanyaan untuk Kyoushvi:** apakah nama **Memory Saver** sudah pas, atau lebih suka **Low VRAM Mode**?

## 6. Masalah terbuka

- Tidak ada kegagalan atau blocker teknis.
- Konfirmasi selera Kyoushvi untuk W-06: **Memory Saver** (dipakai sekarang) vs **Low VRAM Mode**.

## 7. Cek lokal yang perlu (Windows)

```powershell
# 1. Uji penuh W-01 dan W-02 pada karakter asli (Kay, Yvonne, Xiaoke, Mint, Changli)
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_01_arm_clearance_blender.py
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\w_02_foot_landing_blender.py

# 2. Cek mata di Blender berjendela: Kay Walk Casual Female 60 fps (tangan/lengan baju + pendaratan telapak kaki)
# 3. Gate penuh integrator sebelum merge:
python tools\kyoushvi\run_all.py --tier fast --jobs 1
```

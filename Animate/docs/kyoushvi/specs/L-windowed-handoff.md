# Handoff lane L-windowed — P0-06 (Windowed tier: ENG-V2, UX-15)

Branch: `ky/L-windowed` (worktree `E:\Keshii\Dev\wt\L-windowed`, dari `kyoushvi/main` @ `7a46aa9`).
Langkah 2 dari rantai `P0-04 (selesai) -> P0-06 -> P0-08 benchmarks -> X-02 Full look`.

## 1. Yang selesai dan yang sebagian

### Selesai (siap di-commit & di-merge)
- **P0-06 Windowed tier (`tools/kyoushvi/windowed/**`)**:
  - `tools/kyoushvi/windowed/__init__.py`: ekspor publik paket.
  - `tools/kyoushvi/windowed/lock.py`: `GpuLock` atomik (`os.mkdir`/`os.rmdir` pada `E:\Keshii\Dev\wt\.gpu.lock`), reklamasi lock basi > 45 menit, heartbeat `os.utime` tiap 120 dtk, pelepasan aman di `finally`.
  - `tools/kyoushvi/windowed/common.py`: memakai ulang `tools/kyoushvi/harness/common.py` (P0-04) untuk `isolated_blender_env`, cap git/Blender, validasi `addon_origin`, daftar kasus `CASES`/`ALL_CASES`; pencari folder hasil harness P0-04 (`find_harness_dir`, `resolve_character_blends`); peta tab & section kanonik (`EXPECTED_TABS`, `EXPECTED_SECTIONS`, `expected_panels_for_tab` yang peka `SHADER_PANEL_GAMES` agar NTE tidak mengharapkan panel Shader); parser `--fault`; penemu tes `tests/kyoushvi/*_windowed.py` yang sudah ada.
  - `tools/kyoushvi/windowed/_boot.py`: bootstrap tipis di dalam Blender berjendela yang memaksa `sys.path[0]` ke checkout ini, mematikan `preferences.system.use_region_overlap = False` di memori (tanpa menyimpan `userpref.blend`), dan mencetak `RUN_ALL origin:` / `HARNESS_ORIGIN:` / `HARNESS_BLENDER:` segera saat `setup_wizard` diimpor (aman terhadap `os._exit`).
  - `tools/kyoushvi/windowed/probe_ui.py`: state machine berbasis `bpy.app.timers` yang membuka karakter harness P0-04 (read-only) atau rig sintetis (`--synthetic`), mengatur lebar sidebar ke **280 px** dan mengklik tab kategori `"Animate"` lewat `window.event_simulate`, membuka keempat tab (`CHARACTER`, `ANIMATE`, `SHOT`, `RENDER`), memverifikasi semua section tergambar nyata lewat `SectionMonitor`, menyimpan potongan PNG sidebar **280 px** bersih (tanpa overlap viewport), menghitung vertex mesh yang dievaluasi (`evaluated_get(depsgraph).to_mesh()` + `depsgraph.object_instances` untuk instance Geometry Nodes WuWa), mengklik tombol **Make Walk** lewat `window.event_simulate`, membuka dan memverifikasi gambar kartu kurva Easing (`curve_editor.draw_card`) lalu menutup dengan `ESC`, menjalankan `kyoushvi.measure_playback_fps` pada Full look dan Fast preview, memastikan `userpref.blend` tidak pernah ditulis, dan menulis `windowed_report.json` bercap commit + versi Blender.
  - `tools/kyoushvi/windowed/runner.py`: CLI host yang membungkus baik suite P0-06 maupun skrip `*_windowed.py` / `q_06_redraw_windowed.py` yang sudah ada di bawah `GpuLock` + `BLENDER_USER_CONFIG` sementara.
- **Registrasi tier di `tools/kyoushvi/run_all.py`** (1 perubahan kecil, +30/-6 baris):
  - Mendaftarkan `"windowed"` di `TIERS` dan `TIMEOUTS` (`1800.0`).
  - `--tier fast` dan `--tier full` **tidak berubah** dan tidak pernah menjalankan item windowed.
  - `--tier windowed` menjalankan `p0_06_windowed` + seluruh `tests/kyoushvi/*_windowed.py` secara serial lewat `tools/kyoushvi/windowed/runner.py` (otomatis memakai GPU lock + config sementara).
- **Tes & spec**:
  - `docs/kyoushvi/specs/P0-06.md`: mini-spec lengkap dengan angka sebelum/sesudah terukur.
  - `tests/kyoushvi/p0_06_windowed_test.py`: 6 unit test (tanpa membuka jendela).
  - `tests/kyoushvi/p0_06_windowed_blender.py`: 7 cek Blender headless (sintetis, jalan di `--tier fast`).

### Commit yang perlu dibuat supervisor (sandbox menolak `.git/worktrees/L-windowed/index.lock`)
Sandbox menolak `git commit` dengan `Permission denied` pada `E:/Keshii/Dev/gacha-setup-kyoushvi/.git/worktrees/L-windowed/index.lock` (tidak dicoba ulang sesuai aturan). File yang siap di-commit di `ky/L-windowed`:
- `docs/kyoushvi/specs/P0-06.md`
- `docs/kyoushvi/specs/L-windowed-handoff.md`
- `tools/kyoushvi/windowed/__init__.py`
- `tools/kyoushvi/windowed/lock.py`
- `tools/kyoushvi/windowed/common.py`
- `tools/kyoushvi/windowed/_boot.py`
- `tools/kyoushvi/windowed/probe_ui.py`
- `tools/kyoushvi/windowed/runner.py`
- `tools/kyoushvi/run_all.py`
- `tests/kyoushvi/p0_06_windowed_test.py`
- `tests/kyoushvi/p0_06_windowed_blender.py`

Saran pesan commit (conventional):
```text
feat(windowed): add P0-06 windowed test tier, GPU lock, UI probe, and run_all registration

Implements ROADMAP-10 P0-06 (ENG-V2, UX-15) under tools/kyoushvi/windowed/, reusing
tools/kyoushvi/harness/common.py (P0-04) and registering --tier windowed in run_all.py
(never included in --tier fast or --tier full).

Measured (Blender 5.2.3 LTS, RTX 3050, E:/Keshii/Dev/test-runs/harness/e03e97b):
- run_all --tier windowed --only p0_06* --only s1_03*: 2/2 PASS (51 + 6 checks, 106 s)
- WuWa Changli evaluated verts: 117,870 (GN instances; raw 69,618; direct to_mesh 0)
- Yvonne evaluated verts: 105,544; Nanally evaluated verts: 84,070
- Sidebar snapshots: 12 PNGs (4 tabs x 3 chars) at 280x735 px, region overlap off
- Make Walk via event_simulate: Changli 6,722 keys, Yvonne 6,131 keys, Nanally 3,963 keys
- Playback FPS (Full / Fast): Changli 2.67 / 33.73; Yvonne 4.15 / 33.04; Nanally 4.53 / 14.13
- Seeded faults: hide-section:KYOUSHVI_PT_AnimateHands -> exit 1 (FAIL); break-curve-card -> exit 1 (FAIL)
- Unit & headless: p0_06_windowed_test 6/6, p0_06_windowed_blender 7/7, p0_03_run_all_test 11/11, ruff 0 findings

Assisted-by: Gemini 4 Neon (Antigravity)
```

## 2. Metrik sebelum → sesudah (target)

| Metrik | Target (sumber) | Sebelum | Sesudah | Perintah |
|---|---|---|---|---|
| WuWa Changli evaluated verts | > 0 vertex (P0-06, ENG-V2) | Headless `to_mesh()`: 0 (raw 69.618) | **117.870** (`direct=0, inst=117.870`, raw 69.618) | `python tools/kyoushvi/run_all.py --tier windowed --jobs 1 --only "p0_06*"` |
| Endfield Yvonne evaluated verts | > 0 vertex (P0-06) | Tidak diukur berjendela | **105.544** (`direct=96.164, inst=9.380`, raw 48.082) | idem |
| NTE Nanally evaluated verts | > 0 vertex (P0-06) | Tidak diukur berjendela | **84.070** (`direct=48.694, inst=35.376`, raw 48.694) | idem |
| Snapshot sidebar 280 px | 4 tab × 3 karakter di 280 px, overlap off (UX-15) | Manual di Properties editor | **12 PNG 280×735 px** bersih, `use_region_overlap=False` | idem |
| Klik Make via `event_simulate` | Key walk terbuat dari klik (P0-06, ENG-V2) | Tidak ada | Changli **6.722** / Yvonne **6.131** / Nanally **3.963** key (`click=(896, 504)`) | idem |
| Easing curve card draw | Tergambar tanpa error di 3D View (ENG-V2) | Tidak diuji | Changli 1 / Yvonne 4 / Nanally 3 draw calls, **0 error** | idem |
| Playback FPS (Full / Fast) | Terbaca > 0 per commit (P0-06, ENG-V2) | Tidak tercatat | Changli **2,67 / 33,73**; Yvonne **4,15 / 33,04**; Nanally **4,53 / 14,13 fps** | idem |
| Fault `hide-section` | Gagal (exit code != 0) (P0-06, ENG-V2) | Tidak terdeteksi | **Exit 1** (`FAIL Changli tab ANIMATE ... KYOUSHVI_PT_AnimateHands`) | `python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES --skip-fps --fault hide-section:KYOUSHVI_PT_AnimateHands` |
| Fault `break-curve-card` | Gagal (exit code != 0) (ENG-V2) | Tidak terdeteksi | **Exit 1** (`FAIL Changli Easing curve card ... seeded fault`) | `python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES --skip-fps --fault break-curve-card` |

## 3. Tes yang dijalankan dan hasilnya

| Perintah | Hasil |
|---|---|
| `python -m unittest -v tests/kyoushvi/p0_06_windowed_test.py` | **6/6 PASS** (9,6 dtk) |
| `blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_06_windowed_blender.py` | **7/7 PASS** |
| `python -m unittest -v tests/kyoushvi/p0_03_run_all_test.py` (luar sandbox agar `taskkill` timeout tes jalan normal) | **11/11 PASS** (22,0 dtk) |
| `python -m unittest -v tests/kyoushvi/p0_04_harness_test.py` | **7/7 PASS** |
| `ruff check --no-cache --output-format concise tools/kyoushvi/windowed tests/kyoushvi/p0_06_windowed_test.py tests/kyoushvi/p0_06_windowed_blender.py tools/kyoushvi/run_all.py` | **0 temuan** (`All checks passed!`) |
| `python tools/kyoushvi/run_all.py --tier windowed --jobs 1 --only "p0_06*" --only "s1_03*" --out E:\Keshii\Dev\test-runs\windowed\L-windowed-green` | **GREEN**: `p0_06_windowed` **51/51 PASS** (89,3 dtk), `s1_03_jobs_windowed.py` **6/6 PASS** (16,6 dtk); total 106 dtk, `.gpu.lock` dilepas |
| `python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES --skip-fps --fault hide-section:KYOUSHVI_PT_AnimateHands` | **Exit 1 (merah sesuai harapan)**: 16 PASS, 1 FAIL (`KYOUSHVI_PT_AnimateHands`) |
| `python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES --skip-fps --fault break-curve-card` | **Exit 1 (merah sesuai harapan)**: 16 PASS, 1 FAIL (`broken curve_editor.draw_card`) |
| `python tools/kyoushvi/run_all.py --tier windowed --skip-harness --jobs 1 --only "p0_06*"` | **GREEN**: `p0_06_windowed` **19/19 PASS** (43,3 dtk, rig sintetis `Hero`) |
| `python tools/kyoushvi/run_all.py --tier fast --skip-harness --jobs 1 --only "p0_0*" --only "p0_1*" --only "ruff"` | **11/12 PASS** (105 dtk): seluruh 11 tes Phase 0 hijau (`p0_01`, `p0_03`, `p0_04`, `p0_06`, `p0_09`, `p0_12`, `p0_13`); 1 red hanya `ruff` E501 pra-ada di `rig_settings.py:195` pada main. (Full 122-item fast tier ±69 menit dijalankan saat gate merge karena tidak ada file `setup_wizard/**` yang disentuh.) |

## 4. Wiring UI & catatan untuk integrator

Tidak ada perubahan UI add-on (`animate_ui.py` dan `animate_sections.py` tidak disentuh).
File bersama yang disentuh di lane ini (diizinkan oleh scope P0-06):
- `tools/kyoushvi/run_all.py` (+30/-6 baris): hanya registrasi tier `"windowed"` (`TIERS`, `TIMEOUTS`, `discover`, `verdict`, `Runner.run_test`, `Runner.run`, `needs_blender`). Tidak memengaruhi `--tier fast` maupun `--tier full`.

Baris yang perlu ditambahkan integrator saat merge ke `kyoushvi/main`:
- **`docs/kyoushvi/STATUS.md`**: ubah baris `P0-06` menjadi `built` (28 Nov 2026) + tambah baris Riwayat merge `L-windowed`.
- **`CLAUDE.md`** (bagian `## Tes`):
  ```markdown
  - P0-06 (tier berjendela, ENG-V2 / UX-15): `python -m unittest tests/kyoushvi/p0_06_windowed_test.py` dan `tests\kyoushvi\p0_06_windowed_blender.py` (keduanya di `--tier fast`, tanpa jendela); run berjendela nyata hanya saat diminta lewat `python tools/kyoushvi/run_all.py --tier windowed --jobs 1` (atau `python tools/kyoushvi/windowed/runner.py`). Memakai `tools/kyoushvi/windowed/` (`GpuLock` pada `E:\Keshii\Dev\wt\.gpu.lock`, `BLENDER_USER_CONFIG` sementara tanpa `userpref.blend`, `use_region_overlap=False`, `--enable-event-simulate`), membuka 4 tab di sidebar 280 px, memverifikasi setiap section tergambar, menyimpan snapshot sidebar ke `E:\Keshii\Dev\test-runs\windowed\<commit>\`, mengukur mesh WuWa lewat `depsgraph.object_instances` (> 0 vertex), mengklik Make Walk via `event_simulate`, menguji gambar kartu kurva Easing, membaca `Measure Playback FPS` Full/Fast, dan membungkus tes `tests/kyoushvi/*_windowed.py` lama; fault injection `--fault hide-section:<panel>` dan `--fault break-curve-card` wajib gagal.
  ```
- **`docs/kyoushvi/UNTUK-KYOUSHVI.md`**: tambahkan entri P0-06 dari bagian 5 di bawah.

## 5. Catatan untuk Kyoushvi (bahasa Indonesia)

P0-06 ini adalah alat tes otomatis berjendela (di belakang layar pengembangan, tidak mengubah tampilan tombol di Blender). Yang bisa Kyoushvi lihat/coba:
1. Buka folder `E:\Keshii\Dev\test-runs\windowed\L-windowed-green\runs\20261128-110716\windowed\p0_06_windowed\snapshots\Changli\` — di sana ada 4 gambar sidebar **280 px** asli (`sidebar_character.png`, `sidebar_animate.png`, `sidebar_shot.png`, `sidebar_render.png`) tanpa bocoran viewport.
2. Perhatikan di `sidebar_animate.png`: label `Chest B...` terlihat terpotong di lebar 280 px (temuan UX-15 nyata yang kini langsung terlihat otomatis dari snapshot 280 px; nanti dirapikan di fase UX U-02).
3. Kalau ingin menjalankan sendiri (tutup atau biarkan Blender milikmu tetap aman — tes membuka jendela sendiri dan tidak menyentuh jendela atau preferensi milikmu):
   `python tools/kyoushvi/run_all.py --tier windowed --jobs 1 --only "p0_06*"`

## 6. Masalah terbuka & temuan penting

- **Temuan teknis WuWa evaluated mesh (`CLAUDE.md:69` / `ENG-V2`)**: Pada Changli (WuWa), modifier Geometry Nodes (`Light Vectors` + `WW - Outlines`) menghasilkan **GN instances**, bukan mesh ter-realisasi langsung di objek utama. Jadi `eval_obj.to_mesh()` mengembalikan **0 vertex** bahkan di Blender berjendela, sedangkan membaca `depsgraph.object_instances` mengembalikan **117.870 vertex** nyata (69.618 body + 48.252 outline). `probe_ui.py` mencatat keduanya (`direct_eval_verts` dan `instance_eval_verts`) secara jujur.
- **Temuan UX-15 pada snapshot 280 px**: Di `sidebar_animate.png`, tombol `Chest Bounce` terpotong menjadi `Chest B...` pada sidebar 280 px (terlihat langsung pada snapshot; perbaikannya masuk Phase 4 `U-02`).
- **Known red pada main (bukan dari lane ini)**: `ruff` E501 di `setup_wizard/kyoushvi/rig_settings.py:195` (sudah tercatat di `HANDOFF-ANTIGRAVITY.md` §3a.2). File lane ini 100 % bersih ruff (0 temuan).
- **Tidak ada pertanyaan yang menghambat untuk Kyoushvi.**

## 7. Cek lokal yang perlu (untuk gate merge)

1. Gate standar merge (dengan harness, `--jobs 1`):
   ```powershell
   python tools/kyoushvi/run_all.py --tier fast --jobs 1
   ```
2. Tier berjendela penuh (P0-06 + semua `*_windowed.py` lama; perlu `.gpu.lock` bebas):
   ```powershell
   python tools/kyoushvi/run_all.py --tier windowed --jobs 1
   ```
3. Uji cepat suntikan kesalahan (harus keluar kode 1):
   ```powershell
   python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES --skip-fps --fault hide-section:KYOUSHVI_PT_AnimateHands
   ```

# Handoff: lane `ref-proxy` (B-34)

Branch: `ky/ref-proxy` (worktree `E:\Keshii\Dev\wt\ref-proxy`, base `kyoushvi/main` @ `2bb6f03`).
Spec: `docs/kyoushvi/specs/B-34.md`.

## 1. Yang selesai dan yang sebagian

### Selesai
- **B-34 (Reference video hanya suara, gambar tidak muncul)**: selesai dibangun dan lulus tes headless.
  - Akar penyebab yang ditemukan dan dibuktikan di Blender 5.2.3:
    1. `bpy.data.movieclips.load(path)` membiarkan decoder internal Blender `clip->anim == NULL` (membaca `clip.size` dan `clip.frame_duration` hanya membaca cache). Di Blender 5.2, memanggil `bpy.ops.clip.rebuild_proxy()` saat `clip->anim == NULL` **tidak menulis apa pun** (folder `BL_proxy` tidak pernah dibuat), namun tetap mengembalikan `{'FINISHED'}` tanpa pesan error. Di `KYOUSHVI_OT_AddReference.execute()`, `build_proxy()` dipanggil dua kali sebelum `fps_mismatch()` membaca `clip.fps` (yang membuka `clip->anim`).
    2. Pemanggilan ganda `build_proxy()` di `_setup_clip_area()` lalu langsung di `AddReference.execute()` dapat menimpa job latar belakang pertama.
    3. `apply_proxy_size()` selalu menyetel `PROXY_50` meski `BL_proxy` belum ada, sehingga Movie Clip Editor merender kosong (hanya suara di VSE yang terdengar).
    4. `proxy_ready()` sebelumnya mencocokkan `startswith("proxy_50")`, sehingga file sementara `proxy_50_part.avi` (48 byte saat build masih berjalan) ikut dianggap siap.
    5. Kegagalan/pembatalan `rebuild_proxy` (`CANCELLED`, `RuntimeError`, file sumber hilang, atau build berhenti diam-diam) tidak pernah dilaporkan ke Activity.
  - Perbaikan di `setup_wizard/kyoushvi/reference.py`:
    - `_prime_movie(clip)` membaca `clip.fps` di `configure_proxy()` dan `build_proxy()` agar `clip->anim` selalu terbuka sebelum `clip.rebuild_proxy()`.
    - `proxy_ready(clip)` menolak file `*_part*` dan file 0 byte; hanya mengembalikan `True` bila file proxy 50 % final (`proxy_50.avi` atau gambar di `proxy_50/`) sudah selesai di disk. Juga mendukung custom proxy directory bila diaktifkan.
    - `apply_proxy_size(clip_user, clip)` menyetel `PROXY_50` hanya jika `clip.source == "MOVIE"` dan `proxy_ready(clip)` bernilai `True`; selain itu `"FULL"`.
    - `sync_proxy_size(context, clip)` menyelaraskan semua Movie Clip Editor dan Camera Background sekaligus menandai area untuk redraw.
    - Timer ringan yang berhenti sendiri (`_watch_proxy`, `poll_proxies`, interval `1.0` detik, return `None` saat antrean kosong; bukan busy loop) memantau build latar belakang, otomatis berpindah `FULL -> PROXY_50` saat siap, mencatat ke Activity, dan memperingatkan di Activity jika build batal (`proxy_50_part.*` hilang tanpa `proxy_50.*`) atau tidak kunjung mulai (`15.0` detik).
    - Penjagaan duplikat (`clip.name in _watching`) mencegah pemanggilan ganda menimpa job yang sedang berjalan.
    - Kegagalan (file sumber hilang, `poll()` False, `CANCELLED`, `RuntimeError`) tercatat sebagai `WARNING` di Activity (beserta traceback via `activity.log_exception`) dan mengembalikan `"FAILED"` sambil mempertahankan `"FULL"`.
    - Handler `load_post` (`_on_load_post`) membersihkan timer lama dan memperbaiki file `.blend` yang tersimpan di `PROXY_50` tanpa `BL_proxy` kembali ke `"FULL"` saat dibuka.
- File diubah / ditambah:
  - `setup_wizard/kyoushvi/reference.py`
  - `tests/kyoushvi/b_34_reference_proxy_blender.py` (baru, 14 cek TDD, video sintetis `ffmpeg` di folder temp berspasi)
  - `tests/kyoushvi/x_06_reference_proxy_blender.py` (2 cek lama diperbarui sesuai D-run-1 + 1 cek `X06-7b`)
  - `docs/kyoushvi/specs/B-34.md` (baru)
  - `docs/kyoushvi/specs/ref-proxy-handoff.md` (baru)
- Commit di `ky/ref-proxy`:
  - `cdb727d` `docs(spec): B-34 reference video proxy spec`
  - `f96efb4` `fix(reference): show FULL until 50% proxy exists and prime movie before rebuild (B-34)`
  - `96c16cc` `test(x-06): update X06-2 and X06-4 for FULL-before-proxy behavior (B-34, D-run-1)`
  - `38fc559` `docs(handoff): B-34 measured spec numbers and ref-proxy handoff`
  - `3c530db` `fix(reference): unregister proxy watch timer immediately when empty and sync open_window`
  - *(ditambah commit docs akhir yang memperbarui angka tes di dokumen ini)*

### Sebagian / belum dijalankan
- Pengujian visual di Blender berjendela (melihat gambar video langsung muncul, perpindahan otomatis `Full -> Proxy 50%`, dan pengukuran Fast preview FPS dengan GPU RTX 3050): lihat §7 Cek lokal.

## 2. Metrik sebelum -> sesudah (target)

| Metrik | Target (sumber) | Sebelum (`2bb6f03`) | Sesudah (`3c530db`) | Perintah |
|---|---|---|---|---|
| `proxy_render_size` saat `BL_proxy` belum ada | `'FULL'` di Clip Editor & Camera (B-34) | `'PROXY_50'` (blank; `B34-1..3 FAIL`) | `'FULL'` (`B34-1..3 PASS`) | `blender --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\b_34_reference_proxy_blender.py` |
| `proxy_ready` untuk file sementara `proxy_50_part.avi` (48 B) | `False`, tetap `'FULL'` (B-34) | `True`, `'PROXY_50'` (`B34-4 FAIL`) | `False`, `'FULL'` (`B34-4 PASS`) | `tests\kyoushvi\b_34_reference_proxy_blender.py` |
| Pindah otomatis saat `proxy_50.avi` selesai | Clip Editor & Camera `'FULL' -> 'PROXY_50'`, timer berhenti (`None`) (B-34, X-06) | Tidak ada (`B34-6 FAIL`) | Berpindah ke `'PROXY_50'`, log Activity, timer return `None` (`B34-6 PASS`) | `tests\kyoushvi\b_34_reference_proxy_blender.py` |
| Laporan kegagalan (`CANCELLED`, `RuntimeError`, timeout, abort, file hilang) | `WARNING` di Activity, `'FAILED'`, tetap `'FULL'` (B-34) | Gagal diam-diam / uncaught (`B34-7..10 FAIL`) | Semua melapor `WARNING` di Activity, tetap `'FULL'` (`B34-7..10 PASS`) | `tests\kyoushvi\b_34_reference_proxy_blender.py` |
| Pemulihan `.blend` lama di `load_post` | `PROXY_50` tanpa `BL_proxy` -> `'FULL'`; dengan proxy -> `'PROXY_50'` (B-34) | Tidak ada (`B34-11 FAIL`) | Dipulihkan ke `'FULL'` / `'PROXY_50'` (`B34-11 PASS`) | `tests\kyoushvi\b_34_reference_proxy_blender.py` |
| Real `clip.rebuild_proxy` pada path berspasi (`jalan jalan.mp4`) | Menulis `BL_proxy/jalan jalan.mp4/proxy_50.avi` (> 0 B, `proxy_ready=True`) (B-34) | `0 B` (`BL_proxy` tidak ada; `B34-13 FAIL`) | `3521 B` (12-frame 128x224, `B34-13 PASS`); uji 60-frame 576x1024 -> `28689 B` (288x512 H.264) | `tests\kyoushvi\b_34_reference_proxy_blender.py` |
| Fast preview fps dengan referensi 50 % proxy | Dalam 5 % dari tanpa referensi (X-06, PERF-15) | *(cek lokal berjendela)* | *(cek lokal berjendela)* | Lihat §7 Cek lokal |

## 3. Tes yang dijalankan dan hasilnya

Semua dijalankan di `E:\Keshii\Dev\wt\ref-proxy` dengan `--jobs 1` (lint bersih, 0 FAIL, 0 XPASS):

- `b_34_reference_proxy_blender.py`: sebelum `2/14 PASS (12 FAIL)` -> sesudah **`14/14 PASS (0 FAIL)`** (`7,8 s`, real `proxy_50.avi` `3521 B` di path berspasi).
- `x_06_reference_proxy_blender.py`: **`14/14 PASS (0 FAIL)`** (`4,2 s`).
- `f3_4_reference_blender.py`: **`25/25 PASS (0 FAIL)`** (`4,6 s`).
- `run_all.py --tier fast --skip-harness --jobs 1 --only "ruff" --only "*_test.py" --only "test_*.py"` (`3c530db`): **`40/40 GREEN`** dalam `94 s` (`ruff` 0 temuan + semua 39 unittest Python termasuk `test_p0_metrics.py` 35/35, `e_04_docs_test.py` 10/10, `p0_12_status_test.py` 10/10; 20 expected red ENG-01 lama, 0 XPASS).
- `run_all.py --tier fast --skip-harness --jobs 1` batch referensi/UI/audio/guard (`38fc559` + `3c530db`, total 23 suite Blender): **`23/23 GREEN, 0 FAIL`** (`b_34` 14, `x_06` 14, `f3_4` 25, `s1_95_guards` 93, `s1_95_preview_clear` 26, `e_03_registry` 50, `f0_1_fork_safety` 17, `f0_5_silent_steps` 10, `f1_4_animate_ui` 28, `fix_ui` 7, `p0_13_diagnostics` 29, `q_02_dance` 39, `r2_ux` 162, `s1_04_character` 86, `s1_80_song_panel` 25, `s1_80_song_range` 26, `s1_80_song_sound` 50, `u_02_ia` 23, `u_03_next_step` 20, `u_04_names` 21, `x_03_drawcost` 11, `x_03_sidebar_cache` 19, `x_03b_shader_cache` 12).
- Probe roundtrip `.blend` nyata (`save_as_mainfile` + `open_mainfile` dengan `PROXY_50` tanpa `BL_proxy`): **PASS** (Clip Editor dan Camera Background pulih ke `FULL` saat dibuka).
- Probe video 60-frame 576x1024 25 fps ber-audio (`jalan jalan.mp4` di folder berspasi): menulis `BL_proxy\jalan jalan.mp4\proxy_50.avi` (`28689 B`, diverifikasi `ffprobe`: H.264 288x512, 60 frame).
- Catatan fast tier penuh (175 item, ~70-90 menit): 63 item (ruff + semua 39 unittest + 23 suite Blender yang menyentuh reference/UI/audio/activity/guards/dance) sudah dijalankan dan 100 % hijau; seluruh 175 item + harness dijalankan pada merge gate integrator.

### Tabel perubahan tes lama (D-run-1)

| File | Nama cek | Sebelumnya | Sesudahnya | Alasan |
|---|---|---|---|---|
| `tests/kyoushvi/x_06_reference_proxy_blender.py` | `X06-2` | Meminta `bg_size == "PROXY_50"` langsung setelah `load()` tanpa `BL_proxy` | Meminta `bg_size == "FULL"` saat `BL_proxy` belum ada (ditambah `X06-7b` yang meminta `PROXY_50` setelah proxy ada) | B-34 mengganti perilaku lama yang menyetel `PROXY_50` sebelum file proxy ada di disk |
| `tests/kyoushvi/x_06_reference_proxy_blender.py` | `X06-4` | Meminta `_setup_clip_area` menyetel `"PROXY_50"` saat `BL_proxy` belum ada | Meminta `_setup_clip_area` menyetel `"FULL"` saat `BL_proxy` belum ada (ditambah `X06-7b` yang meminta `"PROXY_50"` setelah proxy ada) | B-34 mengganti perilaku lama yang menyetel `PROXY_50` sebelum file proxy ada di disk |

Tidak ada perubahan pada `tools/kyoushvi/qa/expected_red.json` maupun tes keamanan data (`p0_invariants_blender.py`).

## 4. Wiring UI & catatan untuk integrator

- **Tidak ada perubahan yang diperlukan** pada `setup_wizard/kyoushvi/animate_sections.py` maupun `setup_wizard/kyoushvi/__init__.py` (`reference.register()` sudah terdaftar di `__init__.py:37`, tombol `kyoushvi.rebuild_reference_proxy` sudah terpasang di `animate_sections.py:956`).
- File dokumen milik integrator yang perlu diperbarui saat merge ke `kyoushvi/main`:
  1. `docs/kyoushvi/BUGS.md` (entri `### B-34`): ubah status dari `**Terbuka**` menjadi `**Diperbaiki, menunggu dicek Kyoushvi**` dan tambahkan ringkasan akar masalah (`clip->anim` NULL sebelum `clip.fps` dibaca, `apply_proxy_size` ke `FULL` sampai `proxy_ready`, abaikan `proxy_50_part.avi`, timer pantau ringan + `load_post`, tes `tests/kyoushvi/b_34_reference_proxy_blender.py` 14/14).
  2. `docs/kyoushvi/STATUS.md`: tambahkan/perbarui baris B-34 ke `fixed, awaiting re-check` beserta baris Riwayat merge dan angka gate.
  3. `docs/kyoushvi/GOTCHAS.md` (di bagian F3.4 / X-06): tambahkan catatan:
     `- B-34 (reference proxy): bpy.data.movieclips.load() membiarkan clip->anim NULL (size/frame_duration membaca cache); clip.rebuild_proxy() diam-diam tidak menulis apa pun sambil mengembalikan FINISHED bila clip.fps belum dibaca. reference._prime_movie(clip) membaca clip.fps sebelum rebuild. proxy_ready() mengabaikan proxy_50_part.* (48 B). apply_proxy_size() memakai FULL sampai proxy_ready True, lalu timer ringan (poll_proxies, 1 dtk, berhenti sendiri) memindahkannya ke PROXY_50; load_post memperbaiki file lama yang tersangkut PROXY_50. Tes: tests/kyoushvi/b_34_reference_proxy_blender.py (14 cek).`
  4. `docs/kyoushvi/UNTUK-KYOUSHVI.md`: tambahkan langkah coba dari §5 di bawah.

## 5. Catatan untuk Kyoushvi (apa yang dicoba di Blender)

1. Buka Blender 5.2, lalu seret video referensi (coba langsung `jalan jalan.mp4` yang dulu blank; hapus dulu folder `BL_proxy` di sebelah videonya jika ada).
2. **Yang dilihat langsung:** gambar video langsung tampil di panel kiri bersama suaranya (tidak lagi hitam/kosong). Di panel **Activity** muncul pesan `"Building 50% proxy for jalan jalan.mp4 in the background; showing full video until ready"`.
3. Tunggu beberapa detik sampai build selesai -> di samping file video muncul folder `BL_proxy\jalan jalan.mp4\proxy_50.avi`, di **Activity** muncul `"50% proxy ready for jalan jalan.mp4; switched preview to 50%"`, dan pemutaran **Fast preview** berjalan mulus memakai proxy 50 %.
4. Cek pemulihan file lama: jika sebelumnya ada `.blend` yang panel referensinya sempat blank di `50%`, cukup buka lagi `.blend` itu -> gambar otomatis kembali tampil.

## 6. Masalah terbuka

- Tidak ada masalah terbuka atau pertanyaan yang menghambat. Default yang diambil: interval cek timer ringan `1.0` detik (berhenti sendiri saat selesai), peringatan Activity jika file proxy tidak kunjung muncul setelah `15` detik atau jika `proxy_50_part.*` hilang tanpa menghasilkan `proxy_50.*`.

## 7. Cek lokal yang perlu (Windows, Blender berjendela & harness)

1. Tes headless B-34 + X-06 + F3.4 (sudah hijau di worktree):
   ```powershell
   & "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\b_34_reference_proxy_blender.py
   & "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\x_06_reference_proxy_blender.py
   & "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --background --factory-startup --python-exit-code 1 --python tests\kyoushvi\f3_4_reference_blender.py
   ```
2. Gate penuh dengan harness sebelum merge ke `kyoushvi/main`:
   ```powershell
   python tools\kyoushvi\run_all.py --tier fast --jobs 1
   ```
3. Cek berjendela (GPU RTX 3050, tidak bisa headless):
   - Seret `jalan jalan.mp4` (tanpa `BL_proxy`) ke 3D viewport: pastikan gambar tampil seketika (FULL), `BL_proxy\jalan jalan.mp4\proxy_50.avi` terbuat dalam beberapa detik, lalu panel otomatis beralih ke `Proxy 50%` dan Fast preview FPS tetap dalam 5 % dari tanpa referensi (X-06).
